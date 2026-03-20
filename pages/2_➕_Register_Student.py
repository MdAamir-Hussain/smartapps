import io
import os
import re

import numpy as np
import streamlit as st
from PIL import Image

from database import add_student, get_student_by_name
from face_recognizer import FaceRecognizer
from utils import get_recognizer, require_db, check_login, add_logout_button, require_admin

st.set_page_config(page_title="Register Student", page_icon="➕", layout="centered")
st.title("➕ Register Student")

check_login()
add_logout_button()
require_admin()
require_db()

STUDENTS_FOLDER = "students"
os.makedirs(STUDENTS_FOLDER, exist_ok=True)

name = st.text_input("Full Name", placeholder="e.g. John Doe").strip()

if name and not re.match(r"^[A-Za-z0-9 '\-\.]{2,80}$", name):
    st.warning("Name must be 2–80 characters and contain only letters, numbers, spaces, apostrophes, hyphens, or dots.")
    name = ""

st.caption("Adding more photos (different angles, lighting) improves recognition accuracy.")

tab_upload, tab_cam = st.tabs(["📁 Upload Photos", "📷 Take Photo"])
with tab_upload:
    uploaded_files = st.file_uploader(
        "Upload 1–5 clear, front-facing photos",
        type=["jpg", "jpeg", "png"],
        accept_multiple_files=True,
    )
    if uploaded_files and len(uploaded_files) > 5:
        st.warning("Maximum 5 photos allowed. Only the first 5 will be used.")
        uploaded_files = uploaded_files[:5]
with tab_cam:
    captured = st.camera_input("Take a registration photo", key="reg_cam")

# Combine: camera photo first, then uploads
photo_sources = []
if captured:
    photo_sources.append(captured)
if uploaded_files:
    photo_sources.extend(uploaded_files)

# Deduplicate if same file added via both tabs (unlikely but safe)
photo_sources = photo_sources[:5]

if photo_sources:
    st.caption(f"{len(photo_sources)} photo(s) selected.")

if st.button("Register Student", type="primary", disabled=not (name and photo_sources)):
    if get_student_by_name(name):
        st.error(f"**'{name}'** is already registered.")
        st.stop()

    save_paths = []
    for i, src in enumerate(photo_sources):
        pil_img = Image.open(io.BytesIO(src.getvalue())).convert("RGB")
        arr = np.array(pil_img)

        face_count = FaceRecognizer.count_faces(arr)
        if face_count == 0:
            st.warning(f"Photo {i + 1}: no face detected — skipped.")
            continue
        if face_count > 1:
            st.warning(f"Photo {i + 1}: {face_count} faces detected — skipped (use single-face photos).")
            continue

        # Primary photo: Name.jpg — additional: Name__2.jpg, Name__3.jpg, …
        suffix = "" if i == 0 else f"__{i + 1}"
        save_path = os.path.join(STUDENTS_FOLDER, f"{name}{suffix}.jpg")
        pil_img.save(save_path, "JPEG", quality=92)
        save_paths.append(save_path)

    if not save_paths:
        st.error("No usable photos — all were skipped. Please try again with clear, single-face photos.")
        st.stop()

    student_id = add_student(name, save_paths[0])
    recognizer = get_recognizer()
    ok = recognizer.add(name, save_paths)
    if not ok:
        st.warning("Student saved to DB but face encoding failed. Try re-registering with a clearer photo.")
    else:
        st.success(f"✅ **{name}** registered with {len(save_paths)} photo(s)! (ID: {student_id})")
        cols = st.columns(len(save_paths))
        for col, path in zip(cols, save_paths):
            col.image(path, width='stretch')
