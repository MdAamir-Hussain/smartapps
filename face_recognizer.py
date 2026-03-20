"""
Face recognition using OpenCV LBPH + Haar cascade.
No dlib / face_recognition required — works on any Python version.

Encodings are stored as a trained LBPH model file (lbph_model.yml)
alongside a name-index map (encodings.pkl).
"""

import os
import pickle

import cv2
import numpy as np

ENCODINGS_FILE = "encodings.pkl"
MODEL_FILE = "lbph_model.yml"
STUDENTS_FOLDER = "students"
CASCADE_PATH = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"

_detector = cv2.CascadeClassifier(CASCADE_PATH)


def _augment(roi: np.ndarray) -> list[np.ndarray]:
    """Return brightness/flip variants of a face ROI for better LBPH accuracy."""
    variants = [roi]
    variants.append(cv2.flip(roi, 1))  # horizontal flip
    variants.append(np.clip(roi.astype(np.int16) + 30, 0, 255).astype(np.uint8))  # brighter
    variants.append(np.clip(roi.astype(np.int16) - 30, 0, 255).astype(np.uint8))  # darker
    return variants


def _detect_face(gray: np.ndarray):
    """Return the largest face ROI (gray crop) or None."""
    faces = _detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
    if len(faces) == 0:
        return None, None
    # Pick the largest face
    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
    roi = gray[y:y + h, x:x + w]
    roi = cv2.resize(roi, (200, 200))
    return roi, (x, y, w, h)


class FaceRecognizer:
    def __init__(self, tolerance: float | None = None):
        # confidence threshold: LBPH distance; lower = stricter match
        # 70 is a reasonable default (0 = perfect match)
        self.threshold = float(os.getenv("FACE_THRESHOLD", "70"))
        self.name_map: dict[int, str] = {}   # label_id → name
        self._recognizer = cv2.face.LBPHFaceRecognizer_create()
        self._trained = False
        self._load()

    # ── persistence ──────────────────────────────────────────────────────

    def _load(self):
        if os.path.exists(ENCODINGS_FILE) and os.path.exists(MODEL_FILE):
            with open(ENCODINGS_FILE, "rb") as f:
                self.name_map = pickle.load(f)
            self._recognizer.read(MODEL_FILE)
            self._trained = bool(self.name_map)
        else:
            self.rebuild()

    def _save(self):
        with open(ENCODINGS_FILE, "wb") as f:
            pickle.dump(self.name_map, f)
        if self._trained:
            self._recognizer.write(MODEL_FILE)

    def rebuild(self):
        """Re-train from all images in the students folder.

        Supports multiple photos per student: primary saved as ``Name.jpg``,
        additional photos as ``Name__2.jpg``, ``Name__3.jpg``, etc.
        All photos for the same student share one LBPH label.
        """
        os.makedirs(STUDENTS_FOLDER, exist_ok=True)
        images, labels = [], []
        self.name_map = {}
        name_to_label: dict[str, int] = {}
        next_label = 0

        for filename in sorted(os.listdir(STUDENTS_FOLDER)):
            if not filename.lower().endswith((".jpg", ".jpeg", ".png")):
                continue
            stem = os.path.splitext(filename)[0]
            # Strip "__N" suffix to get the student name
            student_name = stem.split("__")[0]

            if student_name not in name_to_label:
                name_to_label[student_name] = next_label
                self.name_map[next_label] = student_name
                next_label += 1
            label = name_to_label[student_name]

            path = os.path.join(STUDENTS_FOLDER, filename)
            img = cv2.imread(path)
            if img is None:
                continue
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            roi, _ = _detect_face(gray)
            if roi is not None:
                for aug in _augment(roi):
                    images.append(aug)
                    labels.append(label)

        if images:
            self._recognizer.train(images, np.array(labels))
            self._trained = True
        self._save()

    # ── incremental updates ───────────────────────────────────────────────

    def add(self, name: str, image_paths: list[str] | str) -> bool:
        """Add a student with one or more photos. Returns False if no face detected in any.

        Accepts either a single path (str) or a list of paths for multiple photos.
        """
        if isinstance(image_paths, str):
            image_paths = [image_paths]

        rois: list[np.ndarray] = []
        for image_path in image_paths:
            img = cv2.imread(image_path)
            if img is None:
                continue
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            roi, _ = _detect_face(gray)
            if roi is not None:
                rois.extend(_augment(roi))

        if not rois:
            return False

        new_label = max(self.name_map.keys(), default=-1) + 1
        self.name_map[new_label] = name
        label_arr = np.array([new_label] * len(rois))
        if self._trained:
            self._recognizer.update(rois, label_arr)
        else:
            self._recognizer.train(rois, label_arr)
            self._trained = True
        self._save()
        return True

    def remove(self, name: str):
        """Remove a student by name and fully retrain (LBPH can't partial-remove)."""
        self.name_map = {k: v for k, v in self.name_map.items() if v != name}
        # Retrain from disk without the deleted student's file
        self._retrain_from_map()
        self._save()

    def _retrain_from_map(self):
        name_to_label = {v: k for k, v in self.name_map.items()}
        images, labels = [], []
        for filename in sorted(os.listdir(STUDENTS_FOLDER)):
            if not filename.lower().endswith((".jpg", ".jpeg", ".png")):
                continue
            stem = os.path.splitext(filename)[0]
            sname = stem.split("__")[0]  # strip __N suffix
            if sname not in name_to_label:
                continue
            path = os.path.join(STUDENTS_FOLDER, filename)
            img = cv2.imread(path)
            if img is None:
                continue
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            roi, _ = _detect_face(gray)
            if roi is not None:
                for aug in _augment(roi):
                    images.append(aug)
                    labels.append(name_to_label[sname])
        if images:
            self._recognizer = cv2.face.LBPHFaceRecognizer_create()
            self._recognizer.train(images, np.array(labels))
            self._trained = True
        else:
            self._trained = False

    # ── recognition ──────────────────────────────────────────────────────

    def recognize(self, rgb_image: np.ndarray) -> list[tuple]:
        """
        Detect and identify all faces in an RGB image.
        Returns list of (name, confidence_pct, top, right, bottom, left).
        confidence_pct ∈ [0, 100]; name is 'Unknown' if below threshold.
        """
        gray = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2GRAY)
        faces = _detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
        results = []
        for (x, y, w, h) in faces:
            roi = cv2.resize(gray[y:y + h, x:x + w], (200, 200))
            if self._trained:
                label, dist = self._recognizer.predict(roi)
                # Convert LBPH distance to 0-100 confidence (lower dist = higher conf)
                conf = max(0.0, round((1.0 - dist / 100.0) * 100, 1))
                name = self.name_map.get(label, "Unknown") if dist <= self.threshold else "Unknown"
            else:
                name, conf = "Unknown", 0.0
            results.append((name, conf, y, x + w, y + h, x))  # top,right,bottom,left
        return results

    # ── validation ───────────────────────────────────────────────────────

    @staticmethod
    def count_faces(rgb_image: np.ndarray) -> int:
        gray = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2GRAY)
        faces = _detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
        return len(faces)

    # ── properties ───────────────────────────────────────────────────────

    @property
    def known_names(self) -> list[str]:
        return list(self.name_map.values())

    @staticmethod
    def is_available() -> bool:
        return True   # always available — uses only opencv
