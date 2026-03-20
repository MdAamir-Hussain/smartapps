# 🚀 Smart Attendance System

A simple **Face Recognition Attendance System** built with **Streamlit + PostgreSQL + Docker**.

---

## 📌 Features

* 👥 Student Management
* 📸 Face/Image-based Attendance
* 📊 Attendance Tracking & Reports
* 🔐 User Authentication (Admin/Viewer)
* 🐳 Dockerized Database

---

## 🛠️ Tech Stack

* **Frontend:** Streamlit
* **Backend:** Python
* **Database:** PostgreSQL (Docker)
* **ORM/Driver:** psycopg2

---

## ⚙️ Setup Instructions

## 🐳 1. Start PostgreSQL (Docker)

```bash
docker run -d --name attendance_db_dev ^
  -p 5432:5432 ^
  -e POSTGRES_PASSWORD=pgaamir ^
  -e POSTGRES_DB=asystem ^
  -e POSTGRES_USER=postgres ^
  postgres:17-alpine
```

---

## 📦 2. Setup Python Environment

```bash
cd folder/
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

---

## 🗄️ 3. Load Database Schema

```bash
# Windows
docker exec -i attendance_db_dev psql -U postgres -d asystem < schema.sql
```

---

## ▶️ 4. Run the Application

```bash
# Windows
.venv\Scripts\python.exe -m streamlit run app.py
```

---

## 🔁 Next Time (Quick Start)

## Start Database

```bash
docker start attendance_db_dev
```

## Run App

```bash
python -m streamlit run app.py
```

---

## 🌐 Access the App

Open your browser:

👉 <http://localhost:8501>

---

## 🔐 Environment Variables

Create a `.env` file:

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=asystem
DB_USER=postgres
DB_PASSWORD=pgaamir

ADMIN_USERNAME=admin
ADMIN_PASSWORD=admin123
```

---

## 📁 Project Structure

```text
smart-attendance/
│── app.py
│── database.py
│── requirements.txt
│── schema.sql
│── .env
│── pages/
│── uploads/
```

---

## ⚠️ Important Notes

* Ensure **Docker is running**
* Port **5432** should be free
* Do not commit `.env` file
* Ignore uploaded images (`uploads/`)

---

## 🚀 Future Improvements

* ✅ Face Recognition (OpenCV / Deep Learning)
* 📊 Advanced Analytics Dashboard
* 🔔 Notifications System
* ☁️ Cloud Deployment (AWS / GCP)

---

## 🤝 Contributing

Pull requests are welcome. For major changes, please open an issue first.

---

## 📄 License

This project is for educational purposes.

---

## ⭐ Support

If you like this project, give it a ⭐ on GitHub!
