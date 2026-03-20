import hashlib
import logging
import os
import secrets
import time
from contextlib import contextmanager

import psycopg2
from psycopg2 import pool
from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger(__name__)

_pool: psycopg2.pool.ThreadedConnectionPool | None = None

_DB_KWARGS = dict(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    dbname=os.getenv("DB_NAME", "asystem"),
    user=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD", "postgres"),
)


def _get_pool() -> psycopg2.pool.ThreadedConnectionPool:
    global _pool
    if _pool is None:
        _pool = psycopg2.pool.ThreadedConnectionPool(minconn=1, maxconn=10, **_DB_KWARGS)
    return _pool


def _get_pool_with_retry(retries: int = 5, delay: float = 2.0) -> psycopg2.pool.ThreadedConnectionPool:
    """Build connection pool, retrying on failure (useful at container start)."""
    global _pool
    if _pool is not None:
        return _pool
    last_exc: Exception = RuntimeError("unreachable")
    for attempt in range(1, retries + 1):
        try:
            _pool = psycopg2.pool.ThreadedConnectionPool(minconn=1, maxconn=10, **_DB_KWARGS)
            log.info("Database pool created on attempt %d", attempt)
            return _pool
        except psycopg2.OperationalError as exc:
            last_exc = exc
            log.warning("DB connection attempt %d/%d failed: %s", attempt, retries, exc)
            if attempt < retries:
                time.sleep(delay * attempt)  # exponential back-off
    raise last_exc


@contextmanager
def get_conn():
    p = _get_pool_with_retry()
    conn = p.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        p.putconn(conn)


def _hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    if salt is None:
        salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return h, salt


def setup_db():
    """Create tables and indexes if they don't exist. Safe to call repeatedly."""
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id          SERIAL PRIMARY KEY,
                name        VARCHAR(120) NOT NULL UNIQUE,
                image_path  TEXT NOT NULL,
                created_at  TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        # 👇 ADD THIS BELOW
        cur.execute("""
            ALTER TABLE students 
            ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW();
        """)
        
        cur.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id          SERIAL PRIMARY KEY,
                student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                date        DATE NOT NULL DEFAULT CURRENT_DATE,
                time        TIME NOT NULL DEFAULT CURRENT_TIME,
                status      VARCHAR(20) NOT NULL DEFAULT 'Present',
                CONSTRAINT uq_student_date UNIQUE (student_id, date)
            )
        """)
        
        # ✅ force CASCADE on old DB
        cur.execute("""
            ALTER TABLE attendance
            DROP CONSTRAINT IF EXISTS attendance_student_id_fkey;
        """)

        cur.execute("""
            ALTER TABLE attendance
            ADD CONSTRAINT attendance_student_id_fkey
            FOREIGN KEY (student_id)
            REFERENCES students(id)
            ON DELETE CASCADE;
        """)
        
        cur.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key   VARCHAR(50) PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id            SERIAL PRIMARY KEY,
                username      VARCHAR(50) NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                salt          TEXT NOT NULL,
                role          VARCHAR(10) NOT NULL DEFAULT 'viewer'
                              CHECK (role IN ('admin', 'viewer')),
                created_at    TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_att_date    ON attendance(date)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_att_student ON attendance(student_id)")

        # Seed default admin from env if no users exist yet
        admin_pw = os.getenv("ADMIN_PASSWORD", "")
        if admin_pw:
            cur.execute("SELECT COUNT(*) FROM users")
            if cur.fetchone()[0] == 0:
                admin_username = os.getenv("ADMIN_USERNAME", "admin")
                pw_hash, salt = _hash_password(admin_pw)
                cur.execute(
                    "INSERT INTO users (username, password_hash, salt, role) VALUES (%s, %s, %s, 'admin') ON CONFLICT DO NOTHING",
                    (admin_username, pw_hash, salt),
                )


# ── Settings ──────────────────────────────────────────────────────────────

def get_setting(key: str, default: str = "") -> str:
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT value FROM settings WHERE key = %s", (key,))
            row = cur.fetchone()
            return row[0] if row else default
    except Exception:
        return default


def set_setting(key: str, value: str):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO settings (key, value) VALUES (%s, %s)
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
        """, (key, value))


# ── Students ──────────────────────────────────────────────────────────────

def add_student(name: str, image_path: str) -> int:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO students (name, image_path) VALUES (%s, %s) RETURNING id",
            (name, image_path),
        )
        return cur.fetchone()[0]


def get_students() -> list:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, name, image_path, created_at FROM students ORDER BY name"
        )
        return cur.fetchall()


def get_student_by_name(name: str):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, name, image_path FROM students WHERE name = %s", (name,))
        return cur.fetchone()


def delete_student(student_id: int) -> str | None:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT image_path FROM students WHERE id = %s", (student_id,))
        row = cur.fetchone()
        cur.execute("DELETE FROM students WHERE id = %s", (student_id,))
    return row[0] if row else None


def get_student_attendance_stats(days: int = 30) -> list:
    """Returns (name, present_count, rate_pct) for each student ordered by rate desc."""
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT
                s.name,
                COUNT(a.id)::int                            AS present_count,
                ROUND(COUNT(a.id) * 100.0 / %s, 1)::float  AS rate
            FROM students s
            LEFT JOIN attendance a
                ON  a.student_id = s.id
                AND a.date >= CURRENT_DATE - (%s - 1) * INTERVAL '1 day'
            GROUP BY s.id, s.name
            ORDER BY rate DESC, s.name
        """, (days, days))
        return cur.fetchall()


# ── Attendance ────────────────────────────────────────────────────────────

def mark_attendance(student_id: int, status: str = "Present") -> bool:
    """Insert attendance only if not already marked today. Returns True if newly inserted."""
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO attendance (student_id, date, time, status)
            SELECT %s, CURRENT_DATE, CURRENT_TIME, %s
            WHERE NOT EXISTS (
                SELECT 1 FROM attendance
                WHERE student_id = %s AND date = CURRENT_DATE
            )
            RETURNING id
        """, (student_id, status, student_id))
        return cur.fetchone() is not None


def get_today_attendance() -> list:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT s.name, a.time::text, a.status
            FROM attendance a
            JOIN students s ON a.student_id = s.id
            WHERE a.date = CURRENT_DATE
            ORDER BY a.time DESC
        """)
        return cur.fetchall()


def get_absent_today() -> list[str]:
    """Return names of students not yet marked today."""
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT s.name FROM students s
            WHERE s.id NOT IN (
                SELECT student_id FROM attendance WHERE date = CURRENT_DATE
            )
            ORDER BY s.name
        """)
        return [row[0] for row in cur.fetchall()]


def get_stats() -> dict:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT
                (SELECT COUNT(*) FROM students)                                  AS total_students,
                (SELECT COUNT(*) FROM attendance WHERE date = CURRENT_DATE)      AS today_present,
                (SELECT COUNT(*) FROM attendance WHERE date = CURRENT_DATE - 1)  AS yesterday_present
        """)
        row = cur.fetchone()
        return {
            "total_students": row[0],
            "today_present": row[1],
            "yesterday_present": row[2],
        }


def get_daily_trend(days: int = 14) -> list:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT a.date::text, COUNT(*) AS count
            FROM attendance a
            WHERE a.date >= CURRENT_DATE - (%s - 1) * INTERVAL '1 day'
            GROUP BY a.date
            ORDER BY a.date
        """, (days,))
        return cur.fetchall()


def get_attendance_report(date_from=None, date_to=None, student_id=None) -> list:
    """Returns (id, name, date, time, status) rows."""
    with get_conn() as conn:
        cur = conn.cursor()
        q = """
            SELECT a.id, s.name, a.date::text, a.time::text, a.status
            FROM attendance a
            JOIN students s ON a.student_id = s.id
            WHERE 1=1
        """
        params: list = []
        if date_from:
            q += " AND a.date >= %s"
            params.append(date_from)
        if date_to:
            q += " AND a.date <= %s"
            params.append(date_to)
        if student_id:
            q += " AND a.student_id = %s"
            params.append(student_id)
        q += " ORDER BY a.date DESC, a.time DESC"
        cur.execute(q, params)
        return cur.fetchall()


def delete_attendance_record(attendance_id: int):
    """Delete a specific attendance record by ID."""
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM attendance WHERE id = %s", (attendance_id,))


# ── Users ──────────────────────────────────────────────────────────────────

def get_user(username: str):
    """Returns (id, username, password_hash, salt, role) or None."""
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, username, password_hash, salt, role FROM users WHERE username = %s",
            (username,),
        )
        return cur.fetchone()


def list_users() -> list:
    """Returns [(id, username, role, created_at), ...]"""
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, username, role, created_at FROM users ORDER BY username")
        return cur.fetchall()


def create_user(username: str, password: str, role: str) -> bool:
    """Create a new user. Returns False if username already exists."""
    pw_hash, salt = _hash_password(password)
    try:
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO users (username, password_hash, salt, role) VALUES (%s, %s, %s, %s)",
                (username, pw_hash, salt, role),
            )
        return True
    except Exception:
        return False


def delete_user(user_id: int):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM users WHERE id = %s", (user_id,))


def update_password(user_id: int, new_password: str):
    pw_hash, salt = _hash_password(new_password)
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "UPDATE users SET password_hash = %s, salt = %s WHERE id = %s",
            (pw_hash, salt, user_id),
        )


def count_admins() -> int:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
        return cur.fetchone()[0]
