import os
import sys
import json
import sqlite3
import time
from datetime import datetime
from typing import Optional

DB_URL = os.getenv("DATABASE_URL", "")


def base_dir():
    """Resolve the app's home folder: the exe's folder when frozen (PyInstaller),
    otherwise this script's folder. Keeps the database next to the app so the
    data survives restarts and USB portability is preserved."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))
USE_POSTGRES = "postgresql" in DB_URL

if USE_POSTGRES:
    try:
        import psycopg2
        import psycopg2.extras
    except ImportError:
        USE_POSTGRES = False


class DBConnection:
    def __init__(self):
        if USE_POSTGRES:
            for attempt in range(30):
                try:
                    self._pg = psycopg2.connect(DB_URL, connect_timeout=2)
                    self._pg.autocommit = True
                    self._sqlite = None
                    return
                except Exception:
                    if attempt == 29:
                        raise
                    time.sleep(1)
        else:
            _db_dir = os.path.join(base_dir(), "data")
            os.makedirs(_db_dir, exist_ok=True)
            self._sqlite = sqlite3.connect(os.path.join(_db_dir, "eye_clinic.db"))
            self._sqlite.row_factory = sqlite3.Row
            self._sqlite.isolation_level = None
            self._sqlite.execute("PRAGMA journal_mode=WAL")
            self._sqlite.execute("PRAGMA foreign_keys = ON")
            self._pg = None

    def execute(self, sql, params=None):
        if self._pg:
            cur = self._pg.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            cur.execute(sql, params or ())
            return cur
        return self._sqlite.execute(sql, params or ())

    def close(self):
        if self._pg:
            self._pg.close()
        elif self._sqlite:
            self._sqlite.close()


def get_conn():
    return DBConnection()


def _val(cur):
    row = cur.fetchone()
    if not row:
        return None
    if isinstance(row, dict):
        vals = list(row.values())
        return vals[0] if vals else None
    return row[0]


def _migrate_sqlite(conn):
    """Add new columns to existing tables for SQLite."""
    migrations = [
        ("patients", [
            ("phone", "TEXT"),
            ("email", "TEXT"),
            ("date_of_birth", "TEXT"),
            ("address", "TEXT"),
            ("emergency_contact_name", "TEXT"),
            ("emergency_contact_phone", "TEXT"),
            ("blood_type", "TEXT"),
            ("photo_path", "TEXT"),
            ("facility_code", "TEXT DEFAULT 'DEFAULT'"),
        ]),
        ("users", [
            ("approved", "INT DEFAULT 0"),
            ("facility_code", "TEXT DEFAULT 'DEFAULT'"),
        ]),
        ("investigations", [
            ("file_path", "TEXT"),
        ]),
    ]
    for table, columns in migrations:
        for col_name, col_type in columns:
            try:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")
            except sqlite3.OperationalError:
                pass


def init_db():
    conn = get_conn()
    if USE_POSTGRES:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS patients (
                patient_id VARCHAR(50) PRIMARY KEY,
                name VARCHAR(200),
                age INT,
                date_of_birth VARCHAR(20),
                gender VARCHAR(10),
                phone VARCHAR(20),
                email VARCHAR(200),
                address TEXT,
                emergency_contact_name VARCHAR(200),
                emergency_contact_phone VARCHAR(20),
                blood_type VARCHAR(5),
                photo_path TEXT,
                occupation VARCHAR(200),
                medical_history_json JSONB,
                allergy_json JSONB,
                family_history_json JSONB,
                smoking_status VARCHAR(20) DEFAULT 'never',
                chief_complaint TEXT,
                facility_code VARCHAR(50) DEFAULT 'DEFAULT',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username VARCHAR(100) UNIQUE NOT NULL,
                hashed_password VARCHAR(200) NOT NULL,
                role VARCHAR(20) DEFAULT 'clinician',
                approved BOOLEAN DEFAULT FALSE,
                facility_code VARCHAR(50) DEFAULT 'DEFAULT',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS facilities (
                code VARCHAR(50) PRIMARY KEY,
                name VARCHAR(200) NOT NULL,
                type VARCHAR(20) DEFAULT 'clinic',
                address TEXT,
                phone VARCHAR(20),
                governorate VARCHAR(100),
                is_active INT DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        for col in ['branding_name', 'support_phone', 'branding_logo_path']:
            try:
                conn.execute(f"ALTER TABLE facilities ADD COLUMN {col} TEXT")
            except Exception:
                pass
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admissions (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50) REFERENCES patients(patient_id),
                ward_type VARCHAR(30) DEFAULT 'day_case',
                bed_number VARCHAR(20),
                admission_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                admission_reason TEXT,
                admitted_by VARCHAR(100),
                status VARCHAR(20) DEFAULT 'active',
                discharge_date TIMESTAMP,
                discharge_summary TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS investigations (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50) REFERENCES patients(patient_id),
                test_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                test_type VARCHAR(100),
                result TEXT,
                normal_range VARCHAR(100),
                notes TEXT,
                file_path TEXT,
                facility_code VARCHAR(50) DEFAULT 'DEFAULT'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50) REFERENCES patients(patient_id),
                from_facility VARCHAR(50) NOT NULL,
                to_facility VARCHAR(50) NOT NULL,
                referral_reason TEXT,
                referral_notes TEXT,
                urgency VARCHAR(20) DEFAULT 'routine',
                status VARCHAR(20) DEFAULT 'pending',
                accepted_by VARCHAR(100),
                outcome TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS icd10_codes (
                code VARCHAR(20) PRIMARY KEY,
                title_ar TEXT,
                title_en TEXT,
                category VARCHAR(50)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shift_handovers (
                id SERIAL PRIMARY KEY,
                facility_code VARCHAR(50) REFERENCES facilities(code),
                shift_date DATE NOT NULL,
                shift_type VARCHAR(20) NOT NULL,
                handed_over_by VARCHAR(100) NOT NULL,
                received_by VARCHAR(100),
                active_patients INT DEFAULT 0,
                high_risk_patients INT DEFAULT 0,
                surgeries_count INT DEFAULT 0,
                notes TEXT,
                status VARCHAR(20) DEFAULT 'active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS medical_images (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50) REFERENCES patients(patient_id),
                image_type VARCHAR(50),
                file_path TEXT,
                description TEXT,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS follow_ups (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50) REFERENCES patients(patient_id),
                follow_up_date DATE NOT NULL,
                type VARCHAR(50) DEFAULT 'routine',
                status VARCHAR(20) DEFAULT 'pending',
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS eye_exams (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50) REFERENCES patients(patient_id),
                exam_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                exam_type VARCHAR(30) DEFAULT 'comprehensive',
                visual_acuity_od VARCHAR(20),
                visual_acuity_os VARCHAR(20),
                refraction_sphere_od DECIMAL(5,2),
                refraction_sphere_os DECIMAL(5,2),
                refraction_cylinder_od DECIMAL(5,2),
                refraction_cylinder_os DECIMAL(5,2),
                refraction_axis_od INT,
                refraction_axis_os INT,
                intraocular_pressure_od DECIMAL(5,2),
                intraocular_pressure_os DECIMAL(5,2),
                corneal_thickness_od INT,
                corneal_thickness_os INT,
                axial_length_od DECIMAL(5,2),
                axial_length_os DECIMAL(5,2),
                keratometry_k1_od DECIMAL(5,2),
                keratometry_k1_os DECIMAL(5,2),
                keratometry_k2_od DECIMAL(5,2),
                keratometry_k2_os DECIMAL(5,2),
                lens_status VARCHAR(20) DEFAULT 'clear',
                optic_nerve_cup_disc_ratio_od DECIMAL(3,2),
                optic_nerve_cup_disc_ratio_os DECIMAL(3,2),
                vitreous_status VARCHAR(30) DEFAULT 'normal',
                macula_status VARCHAR(30) DEFAULT 'normal',
                cornea_status VARCHAR(30) DEFAULT 'normal',
                conjunctiva_status VARCHAR(30) DEFAULT 'normal',
                notes TEXT,
                physician VARCHAR(100),
                facility_code VARCHAR(50) DEFAULT 'DEFAULT'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS surgeries (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50) REFERENCES patients(patient_id),
                surgery_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                surgery_type VARCHAR(50) NOT NULL,
                eye VARCHAR(5) NOT NULL,
                surgeon VARCHAR(100),
                preoperative_va_od VARCHAR(20),
                preoperative_va_os VARCHAR(20),
                postoperative_va_od VARCHAR(20),
                postoperative_va_os VARCHAR(20),
                complications TEXT,
                implant_details TEXT,
                anesthesia_type VARCHAR(50),
                status VARCHAR(20) DEFAULT 'scheduled',
                notes TEXT,
                facility_code VARCHAR(50) DEFAULT 'DEFAULT'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS visual_fields (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50) REFERENCES patients(patient_id),
                test_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                eye VARCHAR(5) NOT NULL,
                mean_deviation DECIMAL(5,2),
                pattern_std_deviation DECIMAL(5,2),
                foveal_threshold DECIMAL(5,2),
                test_duration_minutes INT,
                reliability_indices TEXT,
                defects TEXT,
                facility_code VARCHAR(50) DEFAULT 'DEFAULT'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS oct_scans (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50) REFERENCES patients(patient_id),
                scan_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                eye VARCHAR(5) NOT NULL,
                scan_type VARCHAR(30) DEFAULT 'macula',
                central_retinal_thickness_microns INT,
                rnfl_thickness_microns INT,
                ganglion_cell_complex_microns INT,
                cup_volume DECIMAL(6,4),
                rim_area DECIMAL(6,4),
                disc_area DECIMAL(6,4),
                findings TEXT,
                facility_code VARCHAR(50) DEFAULT 'DEFAULT'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS prescriptions (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50) REFERENCES patients(patient_id),
                prescription_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                eye VARCHAR(5) DEFAULT 'OU',
                sphere DECIMAL(5,2),
                cylinder DECIMAL(5,2),
                axis INT,
                addition DECIMAL(4,2),
                prism DECIMAL(4,2),
                prescription_type VARCHAR(30) DEFAULT 'distance',
                notes TEXT,
                facility_code VARCHAR(50) DEFAULT 'DEFAULT'
            )
        """)
    else:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS patients (
                patient_id TEXT PRIMARY KEY,
                name TEXT,
                age INT,
                date_of_birth TEXT,
                gender TEXT,
                phone TEXT,
                email TEXT,
                address TEXT,
                emergency_contact_name TEXT,
                emergency_contact_phone TEXT,
                blood_type TEXT,
                photo_path TEXT,
                occupation TEXT,
                medical_history_json TEXT,
                allergy_json TEXT,
                family_history_json TEXT,
                smoking_status TEXT DEFAULT 'never',
                chief_complaint TEXT,
                facility_code TEXT DEFAULT 'DEFAULT',
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                hashed_password TEXT NOT NULL,
                role TEXT DEFAULT 'clinician',
                approved INT DEFAULT 0,
                facility_code TEXT DEFAULT 'DEFAULT',
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS facilities (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                type TEXT DEFAULT 'clinic',
                address TEXT,
                phone TEXT,
                governorate TEXT,
                is_active INT DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS admissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT REFERENCES patients(patient_id),
                ward_type TEXT DEFAULT 'day_case',
                bed_number TEXT,
                admission_date TEXT DEFAULT (datetime('now')),
                admission_reason TEXT,
                admitted_by TEXT,
                status TEXT DEFAULT 'active',
                discharge_date TEXT,
                discharge_summary TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS investigations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT REFERENCES patients(patient_id),
                test_date TEXT DEFAULT (datetime('now')),
                test_type TEXT,
                result TEXT,
                normal_range TEXT,
                notes TEXT,
                file_path TEXT,
                facility_code TEXT DEFAULT 'DEFAULT'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT REFERENCES patients(patient_id),
                from_facility TEXT NOT NULL,
                to_facility TEXT NOT NULL,
                referral_reason TEXT,
                referral_notes TEXT,
                urgency TEXT DEFAULT 'routine',
                status TEXT DEFAULT 'pending',
                accepted_by TEXT,
                outcome TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS icd10_codes (
                code TEXT PRIMARY KEY,
                title_ar TEXT,
                title_en TEXT,
                category TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shift_handovers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                facility_code TEXT REFERENCES facilities(code),
                shift_date TEXT NOT NULL,
                shift_type TEXT NOT NULL,
                handed_over_by TEXT NOT NULL,
                received_by TEXT,
                active_patients INT DEFAULT 0,
                high_risk_patients INT DEFAULT 0,
                surgeries_count INT DEFAULT 0,
                notes TEXT,
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS medical_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT REFERENCES patients(patient_id),
                image_type TEXT,
                file_path TEXT,
                description TEXT,
                notes TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS follow_ups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT REFERENCES patients(patient_id),
                follow_up_date TEXT NOT NULL,
                type TEXT DEFAULT 'routine',
                status TEXT DEFAULT 'pending',
                notes TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS eye_exams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT REFERENCES patients(patient_id),
                exam_date TEXT DEFAULT (datetime('now')),
                exam_type TEXT DEFAULT 'comprehensive',
                visual_acuity_od TEXT,
                visual_acuity_os TEXT,
                refraction_sphere_od REAL,
                refraction_sphere_os REAL,
                refraction_cylinder_od REAL,
                refraction_cylinder_os REAL,
                refraction_axis_od INT,
                refraction_axis_os INT,
                intraocular_pressure_od REAL,
                intraocular_pressure_os REAL,
                corneal_thickness_od INT,
                corneal_thickness_os INT,
                axial_length_od REAL,
                axial_length_os REAL,
                keratometry_k1_od REAL,
                keratometry_k1_os REAL,
                keratometry_k2_od REAL,
                keratometry_k2_os REAL,
                lens_status TEXT DEFAULT 'clear',
                optic_nerve_cup_disc_ratio_od REAL,
                optic_nerve_cup_disc_ratio_os REAL,
                vitreous_status TEXT DEFAULT 'normal',
                macula_status TEXT DEFAULT 'normal',
                cornea_status TEXT DEFAULT 'normal',
                conjunctiva_status TEXT DEFAULT 'normal',
                notes TEXT,
                physician TEXT,
                facility_code TEXT DEFAULT 'DEFAULT'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS surgeries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT REFERENCES patients(patient_id),
                surgery_date TEXT DEFAULT (datetime('now')),
                surgery_type TEXT NOT NULL,
                eye TEXT NOT NULL,
                surgeon TEXT,
                preoperative_va_od TEXT,
                preoperative_va_os TEXT,
                postoperative_va_od TEXT,
                postoperative_va_os TEXT,
                complications TEXT,
                implant_details TEXT,
                anesthesia_type TEXT,
                status TEXT DEFAULT 'scheduled',
                notes TEXT,
                facility_code TEXT DEFAULT 'DEFAULT'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS visual_fields (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT REFERENCES patients(patient_id),
                test_date TEXT DEFAULT (datetime('now')),
                eye TEXT NOT NULL,
                mean_deviation REAL,
                pattern_std_deviation REAL,
                foveal_threshold REAL,
                test_duration_minutes INT,
                reliability_indices TEXT,
                defects TEXT,
                facility_code TEXT DEFAULT 'DEFAULT'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS oct_scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT REFERENCES patients(patient_id),
                scan_date TEXT DEFAULT (datetime('now')),
                eye TEXT NOT NULL,
                scan_type TEXT DEFAULT 'macula',
                central_retinal_thickness_microns INT,
                rnfl_thickness_microns INT,
                ganglion_cell_complex_microns INT,
                cup_volume REAL,
                rim_area REAL,
                disc_area REAL,
                findings TEXT,
                facility_code TEXT DEFAULT 'DEFAULT'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS prescriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT REFERENCES patients(patient_id),
                prescription_date TEXT DEFAULT (datetime('now')),
                eye TEXT DEFAULT 'OU',
                sphere REAL,
                cylinder REAL,
                axis INT,
                addition REAL,
                prism REAL,
                prescription_type TEXT DEFAULT 'distance',
                notes TEXT,
                facility_code TEXT DEFAULT 'DEFAULT'
            )
        """)
        _migrate_sqlite(conn)
    conn.close()


# ── Patient Functions ──

def add_patient(patient_id, name, age=None, date_of_birth=None, gender=None,
                phone=None, email=None, address=None,
                emergency_contact_name=None, emergency_contact_phone=None,
                blood_type=None, photo_path=None, occupation=None,
                medical_history_json=None, allergy_json=None,
                family_history_json=None, smoking_status='never',
                chief_complaint=None, facility_code='DEFAULT'):
    conn = get_conn()
    med = json.dumps(medical_history_json, default=str) if medical_history_json else None
    allg = json.dumps(allergy_json, default=str) if allergy_json else None
    fam = json.dumps(family_history_json, default=str) if family_history_json else None
    if USE_POSTGRES:
        conn.execute(
            "INSERT INTO patients (patient_id, name, age, date_of_birth, gender, phone, email, address, "
            "emergency_contact_name, emergency_contact_phone, blood_type, photo_path, occupation, "
            "medical_history_json, allergy_json, family_history_json, smoking_status, chief_complaint, facility_code) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (patient_id) DO NOTHING",
            (patient_id, name, age, date_of_birth, gender, phone, email, address,
             emergency_contact_name, emergency_contact_phone, blood_type, photo_path, occupation,
             med, allg, fam, smoking_status, chief_complaint, facility_code)
        )
    else:
        conn.execute(
            "INSERT OR IGNORE INTO patients (patient_id, name, age, date_of_birth, gender, phone, email, address, "
            "emergency_contact_name, emergency_contact_phone, blood_type, photo_path, occupation, "
            "medical_history_json, allergy_json, family_history_json, smoking_status, chief_complaint, facility_code) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (patient_id, name, age, date_of_birth, gender, phone, email, address,
             emergency_contact_name, emergency_contact_phone, blood_type, photo_path, occupation,
             med, allg, fam, smoking_status, chief_complaint, facility_code)
        )
    conn.close()


def update_patient(patient_id, **kwargs):
    conn = get_conn()
    allowed = {"name", "age", "date_of_birth", "gender", "phone", "email", "address",
               "emergency_contact_name", "emergency_contact_phone", "blood_type", "photo_path",
               "occupation", "medical_history_json", "allergy_json", "family_history_json",
               "smoking_status", "chief_complaint"}
    updates = []
    params = []
    for k, v in kwargs.items():
        if k not in allowed or v is None:
            continue
        if k in ("medical_history_json", "allergy_json", "family_history_json") and isinstance(v, (dict, list)):
            v = json.dumps(v, default=str)
        updates.append(f"{k} = {'%s' if USE_POSTGRES else '?'}")
        params.append(v)
    if not updates:
        conn.close()
        return False
    params.append(patient_id)
    sql = f"UPDATE patients SET {', '.join(updates)} WHERE patient_id = {'%s' if USE_POSTGRES else '?'}"
    conn.execute(sql, params)
    conn.close()
    return True


def delete_patient(patient_id):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    tables = ["referrals", "follow_ups", "medical_images", "admissions", "investigations",
              "eye_exams", "surgeries", "visual_fields", "oct_scans", "prescriptions", "patients"]
    for table in tables:
        conn.execute(f"DELETE FROM {table} WHERE patient_id = {ph}", (patient_id,))
    conn.close()


def get_patient(patient_id):
    conn = get_conn()
    cur = conn.execute("SELECT * FROM patients WHERE patient_id = ?" if not USE_POSTGRES else
                       "SELECT * FROM patients WHERE patient_id = %s", (patient_id,))
    row = cur.fetchone()
    conn.close()
    if row:
        d = dict(row)
        for jf in ("medical_history_json", "allergy_json", "family_history_json"):
            if d.get(jf) and isinstance(d[jf], str):
                try:
                    d[jf] = json.loads(d[jf])
                except (json.JSONDecodeError, TypeError):
                    pass
        return d
    return None


def get_all_patients(page=1, per_page=20, facility_code=None):
    conn = get_conn()
    offset = (page - 1) * per_page
    if facility_code:
        ph = "?" if not USE_POSTGRES else "%s"
        if USE_POSTGRES:
            cur = conn.execute(f"SELECT * FROM patients WHERE facility_code = {ph} ORDER BY created_at DESC LIMIT %s OFFSET %s", (facility_code, per_page, offset))
            total = _val(conn.execute(f"SELECT COUNT(*) FROM patients WHERE facility_code = {ph}", (facility_code,)))
        else:
            cur = conn.execute(f"SELECT * FROM patients WHERE facility_code = ? ORDER BY created_at DESC LIMIT ? OFFSET ?", (facility_code, per_page, offset))
            total = _val(conn.execute(f"SELECT COUNT(*) FROM patients WHERE facility_code = ?", (facility_code,)))
    else:
        if USE_POSTGRES:
            cur = conn.execute("SELECT * FROM patients ORDER BY created_at DESC LIMIT %s OFFSET %s", (per_page, offset))
            total = _val(conn.execute("SELECT COUNT(*) FROM patients"))
        else:
            cur = conn.execute("SELECT * FROM patients ORDER BY created_at DESC LIMIT ? OFFSET ?", (per_page, offset))
            total = _val(conn.execute("SELECT COUNT(*) FROM patients"))
    rows = cur.fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        for jf in ("medical_history_json", "allergy_json", "family_history_json"):
            if d.get(jf) and isinstance(d[jf], str):
                try:
                    d[jf] = json.loads(d[jf])
                except (json.JSONDecodeError, TypeError):
                    pass
        result.append(d)
    return result, total


# ── User Functions ──

def create_user(username, hashed_password, role="clinician"):
    conn = get_conn()
    existing_count = _val(conn.execute("SELECT COUNT(*) FROM users"))
    approved = 1 if existing_count == 0 else 0
    admin_role = "admin" if existing_count == 0 else role
    if USE_POSTGRES:
        conn.execute(
            "INSERT INTO users (username, hashed_password, role, approved) VALUES (%s, %s, %s, %s) ON CONFLICT (username) DO NOTHING",
            (username, hashed_password, admin_role, approved)
        )
    else:
        conn.execute(
            "INSERT OR IGNORE INTO users (username, hashed_password, role, approved) VALUES (?, ?, ?, ?)",
            (username, hashed_password, admin_role, approved)
        )
    conn.close()


def get_user(username):
    conn = get_conn()
    if USE_POSTGRES:
        cur = conn.execute("SELECT * FROM users WHERE username = %s", (username,))
    else:
        cur = conn.execute("SELECT * FROM users WHERE username = ?", (username,))
    row = cur.fetchone()
    conn.close()
    if row:
        return dict(row)
    return None


def approve_user(username):
    conn = get_conn()
    conn.execute("UPDATE users SET approved = 1 WHERE username = ?" if not USE_POSTGRES else
                 "UPDATE users SET approved = TRUE WHERE username = %s", (username,))
    conn.close()


def reject_user(username):
    conn = get_conn()
    conn.execute("DELETE FROM users WHERE username = ?" if not USE_POSTGRES else
                 "DELETE FROM users WHERE username = %s", (username,))
    conn.close()


def get_pending_users():
    conn = get_conn()
    cur = conn.execute("SELECT id, username, role, created_at FROM users WHERE approved = 0" if not USE_POSTGRES else
                       "SELECT id, username, role, created_at FROM users WHERE approved = FALSE")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Eye Exam Functions ──

def add_eye_exam(patient_id, data):
    if not data:
        return None
    conn = get_conn()
    cols = ", ".join(data.keys())
    vals = ", ".join([("%s" if USE_POSTGRES else "?") for _ in data])
    if USE_POSTGRES:
        cur = conn.execute(f"INSERT INTO eye_exams (patient_id, {cols}) VALUES (%s, {vals}) RETURNING id", (patient_id, *data.values()))
        exam_id = cur.fetchone()[0]
    else:
        cur = conn.execute(f"INSERT INTO eye_exams (patient_id, {cols}) VALUES (?, {vals})", (patient_id, *data.values()))
        exam_id = cur.lastrowid
    conn.close()
    return exam_id


def update_eye_exam(exam_id, data):
    if not data:
        return
    conn = get_conn()
    updates = []
    params = []
    for k, v in data.items():
        updates.append(f"{k} = {'%s' if USE_POSTGRES else '?'}")
        params.append(v)
    params.append(exam_id)
    sql = f"UPDATE eye_exams SET {', '.join(updates)} WHERE id = {'%s' if USE_POSTGRES else '?'}"
    conn.execute(sql, params)
    conn.close()


def delete_eye_exam(exam_id):
    conn = get_conn()
    conn.execute("DELETE FROM eye_exams WHERE id = ?" if not USE_POSTGRES else
                 "DELETE FROM eye_exams WHERE id = %s", (exam_id,))
    conn.close()


def get_eye_exams(patient_id):
    conn = get_conn()
    if USE_POSTGRES:
        cur = conn.execute("SELECT * FROM eye_exams WHERE patient_id = %s ORDER BY exam_date DESC", (patient_id,))
    else:
        cur = conn.execute("SELECT * FROM eye_exams WHERE patient_id = ? ORDER BY exam_date DESC", (patient_id,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_eye_exam(exam_id):
    conn = get_conn()
    if USE_POSTGRES:
        cur = conn.execute("SELECT * FROM eye_exams WHERE id = %s", (exam_id,))
    else:
        cur = conn.execute("SELECT * FROM eye_exams WHERE id = ?", (exam_id,))
    row = cur.fetchone()
    conn.close()
    if row:
        return dict(row)
    return None


# ── Surgery Functions ──

def add_surgery(patient_id, data):
    if not data:
        return None
    conn = get_conn()
    cols = ", ".join(data.keys())
    vals = ", ".join([("%s" if USE_POSTGRES else "?") for _ in data])
    if USE_POSTGRES:
        cur = conn.execute(f"INSERT INTO surgeries (patient_id, {cols}) VALUES (%s, {vals}) RETURNING id", (patient_id, *data.values()))
        surgery_id = cur.fetchone()[0]
    else:
        cur = conn.execute(f"INSERT INTO surgeries (patient_id, {cols}) VALUES (?, {vals})", (patient_id, *data.values()))
        surgery_id = cur.lastrowid
    conn.close()
    return surgery_id


def update_surgery(surgery_id, data):
    if not data:
        return
    conn = get_conn()
    updates = []
    params = []
    for k, v in data.items():
        updates.append(f"{k} = {'%s' if USE_POSTGRES else '?'}")
        params.append(v)
    params.append(surgery_id)
    sql = f"UPDATE surgeries SET {', '.join(updates)} WHERE id = {'%s' if USE_POSTGRES else '?'}"
    conn.execute(sql, params)
    conn.close()


def delete_surgery(surgery_id):
    conn = get_conn()
    conn.execute("DELETE FROM surgeries WHERE id = ?" if not USE_POSTGRES else
                 "DELETE FROM surgeries WHERE id = %s", (surgery_id,))
    conn.close()


def get_surgeries(patient_id):
    conn = get_conn()
    if USE_POSTGRES:
        cur = conn.execute("SELECT * FROM surgeries WHERE patient_id = %s ORDER BY surgery_date DESC", (patient_id,))
    else:
        cur = conn.execute("SELECT * FROM surgeries WHERE patient_id = ? ORDER BY surgery_date DESC", (patient_id,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Visual Field Functions ──

def add_visual_field(patient_id, data):
    if not data:
        return None
    conn = get_conn()
    cols = ", ".join(data.keys())
    vals = ", ".join([("%s" if USE_POSTGRES else "?") for _ in data])
    if USE_POSTGRES:
        cur = conn.execute(f"INSERT INTO visual_fields (patient_id, {cols}) VALUES (%s, {vals}) RETURNING id", (patient_id, *data.values()))
        vf_id = cur.fetchone()[0]
    else:
        cur = conn.execute(f"INSERT INTO visual_fields (patient_id, {cols}) VALUES (?, {vals})", (patient_id, *data.values()))
        vf_id = cur.lastrowid
    conn.close()
    return vf_id


def get_visual_fields(patient_id):
    conn = get_conn()
    if USE_POSTGRES:
        cur = conn.execute("SELECT * FROM visual_fields WHERE patient_id = %s ORDER BY test_date DESC", (patient_id,))
    else:
        cur = conn.execute("SELECT * FROM visual_fields WHERE patient_id = ? ORDER BY test_date DESC", (patient_id,))
    rows = cur.fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        if isinstance(d.get("defects"), str):
            try:
                d["defects"] = json.loads(d["defects"])
            except (json.JSONDecodeError, TypeError):
                pass
        result.append(d)
    return result


# ── OCT Scan Functions ──

def add_oct_scan(patient_id, data):
    if not data:
        return None
    conn = get_conn()
    cols = ", ".join(data.keys())
    vals = ", ".join([("%s" if USE_POSTGRES else "?") for _ in data])
    if USE_POSTGRES:
        cur = conn.execute(f"INSERT INTO oct_scans (patient_id, {cols}) VALUES (%s, {vals}) RETURNING id", (patient_id, *data.values()))
        oct_id = cur.fetchone()[0]
    else:
        cur = conn.execute(f"INSERT INTO oct_scans (patient_id, {cols}) VALUES (?, {vals})", (patient_id, *data.values()))
        oct_id = cur.lastrowid
    conn.close()
    return oct_id


def get_oct_scans(patient_id):
    conn = get_conn()
    if USE_POSTGRES:
        cur = conn.execute("SELECT * FROM oct_scans WHERE patient_id = %s ORDER BY scan_date DESC", (patient_id,))
    else:
        cur = conn.execute("SELECT * FROM oct_scans WHERE patient_id = ? ORDER BY scan_date DESC", (patient_id,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Prescription Functions ──

def add_prescription(patient_id, data):
    if not data:
        return None
    conn = get_conn()
    cols = ", ".join(data.keys())
    vals = ", ".join([("%s" if USE_POSTGRES else "?") for _ in data])
    if USE_POSTGRES:
        cur = conn.execute(f"INSERT INTO prescriptions (patient_id, {cols}) VALUES (%s, {vals}) RETURNING id", (patient_id, *data.values()))
        rx_id = cur.fetchone()[0]
    else:
        cur = conn.execute(f"INSERT INTO prescriptions (patient_id, {cols}) VALUES (?, {vals})", (patient_id, *data.values()))
        rx_id = cur.lastrowid
    conn.close()
    return rx_id


def get_prescriptions(patient_id):
    conn = get_conn()
    if USE_POSTGRES:
        cur = conn.execute("SELECT * FROM prescriptions WHERE patient_id = %s ORDER BY prescription_date DESC", (patient_id,))
    else:
        cur = conn.execute("SELECT * FROM prescriptions WHERE patient_id = ? ORDER BY prescription_date DESC", (patient_id,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Admission Functions ──

def add_admission(patient_id, ward_type='day_case', bed_number=None, admission_reason=None, admitted_by=None):
    conn = get_conn()
    if USE_POSTGRES:
        cur = conn.execute(
            "INSERT INTO admissions (patient_id, ward_type, bed_number, admission_reason, admitted_by) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (patient_id, ward_type, bed_number, admission_reason, admitted_by)
        )
        admission_id = cur.fetchone()["id"]
    else:
        conn.execute(
            "INSERT INTO admissions (patient_id, ward_type, bed_number, admission_reason, admitted_by) "
            "VALUES (?,?,?,?,?)",
            (patient_id, ward_type, bed_number, admission_reason, admitted_by)
        )
        admission_id = conn._sqlite.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.close()
    return admission_id


def discharge_patient(admission_id, discharge_summary=None):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    timestamp = "CURRENT_TIMESTAMP" if USE_POSTGRES else "datetime('now')"
    conn.execute(
        f"UPDATE admissions SET status = 'discharged', discharge_date = {timestamp}, discharge_summary = {ph} WHERE id = {ph}",
        (discharge_summary, admission_id)
    )
    conn.close()


def get_admissions(patient_id=None, status=None):
    conn = get_conn()
    sql = "SELECT a.*, p.name as patient_name FROM admissions a JOIN patients p ON a.patient_id = p.patient_id"
    params = []
    clauses = []
    if patient_id:
        clauses.append(f"a.patient_id = {'%s' if USE_POSTGRES else '?'}")
        params.append(patient_id)
    if status:
        clauses.append(f"a.status = {'%s' if USE_POSTGRES else '?'}")
        params.append(status)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY a.admission_date DESC"
    cur = conn.execute(sql, params)
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_ward_stats():
    conn = get_conn()
    cur = conn.execute("SELECT ward_type, COUNT(*) as count FROM admissions WHERE status = 'active' GROUP BY ward_type")
    by_ward = {r["ward_type"]: r["count"] for r in cur.fetchall()} if not USE_POSTGRES else {}
    total = _val(conn.execute("SELECT COUNT(*) FROM admissions WHERE status = 'active'"))
    surgeries_today = _val(conn.execute(
        "SELECT COUNT(*) FROM surgeries WHERE DATE(surgery_date) = DATE('now') AND status = 'completed'" if not USE_POSTGRES else
        "SELECT COUNT(*) FROM surgeries WHERE surgery_date::date = CURRENT_DATE AND status = 'completed'"
    ))
    conn.close()
    return {
        "total_active": total or 0,
        "by_ward": by_ward,
        "surgeries_today": surgeries_today or 0,
    }


# ── Investigation Functions ──

def add_investigation(patient_id, data):
    if not data:
        return None
    conn = get_conn()
    cols = ", ".join(data.keys())
    vals = ", ".join([("%s" if USE_POSTGRES else "?") for _ in data])
    if USE_POSTGRES:
        cur = conn.execute(f"INSERT INTO investigations (patient_id, {cols}) VALUES (%s, {vals}) RETURNING id", (patient_id, *data.values()))
        inv_id = cur.fetchone()[0]
    else:
        cur = conn.execute(f"INSERT INTO investigations (patient_id, {cols}) VALUES (?, {vals})", (patient_id, *data.values()))
        inv_id = cur.lastrowid
    conn.close()
    return inv_id


def update_investigation(inv_id, data):
    if not data:
        return
    conn = get_conn()
    set_clause = ", ".join([f"{k} = ?" for k in data])
    conn.execute(f"UPDATE investigations SET {set_clause} WHERE id = ?", (*data.values(), inv_id))
    conn.close()


def get_investigations(patient_id):
    conn = get_conn()
    cur = conn.execute("SELECT * FROM investigations WHERE patient_id = ? ORDER BY test_date DESC" if not USE_POSTGRES else
                       "SELECT * FROM investigations WHERE patient_id = %s ORDER BY test_date DESC", (patient_id,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Medical Image Functions ──

def add_medical_image(patient_id, image_type, file_path, description=None, notes=None):
    conn = get_conn()
    if USE_POSTGRES:
        conn.execute(
            "INSERT INTO medical_images (patient_id, image_type, file_path, description, notes) VALUES (%s,%s,%s,%s,%s)",
            (patient_id, image_type, file_path, description, notes)
        )
    else:
        conn.execute(
            "INSERT INTO medical_images (patient_id, image_type, file_path, description, notes) VALUES (?,?,?,?,?)",
            (patient_id, image_type, file_path, description, notes)
        )
    conn.close()


def get_medical_images(patient_id):
    conn = get_conn()
    cur = conn.execute("SELECT * FROM medical_images WHERE patient_id = ? ORDER BY created_at DESC" if not USE_POSTGRES else
                       "SELECT * FROM medical_images WHERE patient_id = %s ORDER BY created_at DESC", (patient_id,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_medical_image(image_id):
    conn = get_conn()
    cur = conn.execute("SELECT file_path FROM medical_images WHERE id = ?" if not USE_POSTGRES else
                       "SELECT file_path FROM medical_images WHERE id = %s", (image_id,))
    row = cur.fetchone()
    if row:
        path = row["file_path"]
        if path and os.path.exists(path):
            os.remove(path)
    conn.execute("DELETE FROM medical_images WHERE id = ?" if not USE_POSTGRES else
                 "DELETE FROM medical_images WHERE id = %s", (image_id,))
    conn.close()


# ── Facility Management ──

def add_facility(code, name, type_='clinic', address=None, phone=None, governorate=None):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    try:
        conn.execute(f"INSERT INTO facilities (code, name, type, address, phone, governorate) VALUES ({ph},{ph},{ph},{ph},{ph},{ph})",
                     (code, name, type_, address, phone, governorate))
        conn.close()
        return True
    except Exception:
        conn.close()
        return False


def get_facility(code):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    cur = conn.execute(f"SELECT * FROM facilities WHERE code = {ph}", (code,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_facilities():
    conn = get_conn()
    cur = conn.execute("SELECT * FROM facilities ORDER BY name")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_facility(code, data):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    updates = [f"{k} = {ph}" for k in data]
    params = list(data.values()) + [code]
    conn.execute(f"UPDATE facilities SET {', '.join(updates)} WHERE code = {ph}", params)
    conn.close()


# ── Referral Functions ──

def add_referral(patient_id, from_facility, to_facility, reason=None, notes=None, urgency='routine'):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    conn.execute(f"INSERT INTO referrals (patient_id, from_facility, to_facility, referral_reason, referral_notes, urgency) VALUES ({ph},{ph},{ph},{ph},{ph},{ph})",
                 (patient_id, from_facility, to_facility, reason, notes, urgency))
    conn.close()


def get_referrals(patient_id=None, facility_code=None):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    sql = "SELECT r.*, p.name as patient_name FROM referrals r LEFT JOIN patients p ON r.patient_id = p.patient_id WHERE 1=1"
    args = []
    if patient_id:
        sql += f" AND r.patient_id = {ph}"
        args.append(patient_id)
    if facility_code:
        sql += f" AND (r.from_facility = {ph} OR r.to_facility = {ph})"
        args.append(facility_code)
    sql += " ORDER BY r.created_at DESC"
    cur = conn.execute(sql, args)
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_referral(ref_id, data):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    updates = [f"{k} = {ph}" for k in data]
    params = list(data.values()) + [ref_id]
    conn.execute(f"UPDATE referrals SET {', '.join(updates)} WHERE id = {ph}", params)
    conn.close()


# ── Shift Handover Functions ──

def create_handover(facility_code, shift_date, shift_type, handed_over_by, active_patients=0, high_risk_patients=0, surgeries_count=0, notes=None):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    conn.execute(f"INSERT INTO shift_handovers (facility_code, shift_date, shift_type, handed_over_by, active_patients, high_risk_patients, surgeries_count, notes) VALUES ({ph},{ph},{ph},{ph},{ph},{ph},{ph},{ph})",
                 (facility_code, shift_date, shift_type, handed_over_by, active_patients, high_risk_patients, surgeries_count, notes))
    conn.close()


def get_handovers(facility_code, limit=20):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    lim_ph = "?" if not USE_POSTGRES else "%s"
    cur = conn.execute(f"SELECT * FROM shift_handovers WHERE facility_code = {ph} ORDER BY created_at DESC LIMIT {lim_ph}", (facility_code, limit))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── ICD-10 Functions ──

def seed_icd10_codes():
    """Seed common ophthalmic ICD-10 codes."""
    codes = [
        # Cataract (H25-H28)
        ('H25', 'إعتام عدسة الشيخوخي', 'Senile cataract', 'cataract'),
        ('H25.0', 'إعتام عدسة الشيخوخي الأولي', 'Senile incipient cataract', 'cataract'),
        ('H25.1', 'إعتام عدسة الشيخوخي النووي', 'Senile nuclear cataract', 'cataract'),
        ('H25.2', 'إعتام عدسة الشيخوخي القشري', 'Senile cataract, morgagnian type', 'cataract'),
        ('H26', 'إعتام عدسة آخر', 'Other cataract', 'cataract'),
        ('H26.0', 'إعتام عدسة الطفولة', 'Infantile and juvenile cataract', 'cataract'),
        ('H26.1', 'إعتام عدسة ثانوي', 'Traumatic cataract', 'cataract'),
        ('H26.2', 'إعتام عدسة معقد', 'Complicated cataract', 'cataract'),
        ('H27', 'اضطرابات العدسة الأخرى', 'Other disorders of lens', 'cataract'),
        ('H28', 'إعتام عدسة في أمراض مصنفة في مكان آخر', 'Cataract in diseases classified elsewhere', 'cataract'),
        # Glaucoma (H40-H42)
        ('H40', 'الجلوكوما', 'Glaucoma', 'glaucoma'),
        ('H40.0', 'الجلوكوما المشتبه بها', 'Glaucoma suspect', 'glaucoma'),
        ('H40.1', 'جلوكوما الزاوية المفتوحة الأولية', 'Primary open-angle glaucoma', 'glaucoma'),
        ('H40.2', 'جلوكوما الزاوية المغلقة الأولية', 'Primary angle-closure glaucoma', 'glaucoma'),
        ('H40.3', 'جلوكوما ثانوية', 'Glaucoma secondary to trauma', 'glaucoma'),
        ('H40.4', 'جلوكوما ثانوية بسبب التهاب', 'Glaucoma secondary to eye inflammation', 'glaucoma'),
        ('H40.5', 'جلوكوما ثانوية بسبب أدوية', 'Glaucoma secondary to drugs', 'glaucoma'),
        ('H40.6', 'جلوكوما ثانوية', 'Glaucoma secondary to other eye disorders', 'glaucoma'),
        ('H40.8', 'جلوكوما أخرى', 'Other glaucoma', 'glaucoma'),
        ('H40.9', 'جلوكوما غير محددة', 'Glaucoma, unspecified', 'glaucoma'),
        ('H42', 'الجلوكوما في أمراض مصنفة في مكان آخر', 'Glaucoma in diseases classified elsewhere', 'glaucoma'),
        # Disorders of vitreous and globe (H43-H45)
        ('H43', 'اضطرابات الجسم الزجاجي', 'Disorders of vitreous body', 'vitreous'),
        ('H43.0', 'انفصال الجسم الزجاجي', 'Vitreous detachment', 'vitreous'),
        ('H43.1', 'نزيف الجسم الزجاجي', 'Vitreous hemorrhage', 'vitreous'),
        ('H44', 'اضطرابات المقلة', 'Disorders of globe', 'globe'),
        ('H44.0', 'التهاب باطن المقلة', 'Endophthalmitis', 'globe'),
        ('H44.1', 'التهاب العين الشامل', 'Panophthalmitis', 'globe'),
        ('H44.2', 'قصر النظر التنكسي', 'Degenerative myopia', 'globe'),
        # Disorders of retina (H30-H36)
        ('H30', 'التهاب المشيمية والشبكية', 'Chorioretinal inflammation', 'retina'),
        ('H33', 'انفصال الشبكية وتمزقاتها', 'Retinal detachments and breaks', 'retina'),
        ('H33.0', 'انفصال الشبكية بالتمزق', 'Retinal detachment with retinal break', 'retina'),
        ('H33.1', 'انفصال الشبكية', 'Retinoschisis', 'retina'),
        ('H34', 'انسداد الأوعية الدموية الشبكية', 'Retinal vascular occlusions', 'retina'),
        ('H34.0', 'انسداد الشريان الشبكي العابر', 'Transient retinal artery occlusion', 'retina'),
        ('H34.1', 'انسداد الشريان الشبكي المركزي', 'Central retinal artery occlusion', 'retina'),
        ('H34.8', 'انسداد الوريد الشبكي', 'Retinal vein occlusion', 'retina'),
        ('H35', 'اضطرابات الشبكية الأخرى', 'Other retinal disorders', 'retina'),
        ('H35.0', 'اعتلال الشبكية الخلفي', 'Background retinopathy', 'retina'),
        ('H35.1', 'اعتلال الشبكية الخداجي', 'Retinopathy of prematurity', 'retina'),
        ('H35.3', 'التنكس البقعي', 'Macular degeneration', 'retina'),
        ('H35.8', 'الوذمة البقعية', 'Macular edema', 'retina'),
        ('H36', 'اضطرابات الشبكية في أمراض مصنفة في مكان آخر', 'Retinal disorders in diseases classified elsewhere', 'retina'),
        ('H36.0', 'اعتلال الشبكية السكري', 'Diabetic retinopathy', 'retina'),
        # Glaucoma suspect / Ocular hypertension
        ('H40.0', 'ارتفاع ضغط العين', 'Ocular hypertension', 'glaucoma'),
        # Disorders of cornea (H17-H19)
        ('H17', 'ندبات وعتامات القرنية', 'Corneal scars and opacities', 'cornea'),
        ('H17.0', 'عتامة القرنية', 'Corneal opacity', 'cornea'),
        ('H18', 'اضطرابات القرنية الأخرى', 'Other disorders of cornea', 'cornea'),
        ('H18.0', 'تصبغ القرنية', 'Corneal pigmentations', 'cornea'),
        ('H18.2', 'وذمة القرنية', 'Corneal edema', 'cornea'),
        ('H18.5', 'حثل القرنية', 'Corneal dystrophy', 'cornea'),
        ('H18.6', 'قرنية مخروطية', 'Keratoconus', 'cornea'),
        ('H19', 'اضطرابات القرنية في أمراض مصنفة في مكان آخر', 'Corneal disorders in diseases classified elsewhere', 'cornea'),
        # Disorders of conjunctiva (H10-H13)
        ('H10', 'التهاب الملتحمة', 'Conjunctivitis', 'conjunctiva'),
        ('H10.0', 'التهاب الملتحمة المخاطي القيحي', 'Mucopurulent conjunctivitis', 'conjunctiva'),
        ('H10.1', 'التهاب الملتحمة التأتبي', 'Atopic conjunctivitis', 'conjunctiva'),
        ('H10.5', 'التهاب الملتحمة التحسسي', 'Allergic conjunctivitis', 'conjunctiva'),
        ('H11', 'اضطرابات الملتحمة الأخرى', 'Other disorders of conjunctiva', 'conjunctiva'),
        ('H11.0', 'ظفرة', 'Pterygium', 'conjunctiva'),
        # Disorders of optic nerve (H46-H48)
        ('H46', 'التهاب العصب البصري', 'Optic neuritis', 'optic_nerve'),
        ('H47', 'اضطرابات العصب البصري الأخرى', 'Other disorders of optic nerve', 'optic_nerve'),
        ('H47.0', 'اضطرابات العصب البصري', 'Optic nerve disorders', 'optic_nerve'),
        ('H47.1', 'وذمة حليمة العصب البصري', 'Papilledema', 'optic_nerve'),
        ('H47.2', 'ضمور العصب البصري', 'Optic atrophy', 'optic_nerve'),
        # Strabismus and accommodation (H49-H52)
        ('H49', 'الحول الشللي', 'Paralytic strabismus', 'strabismus'),
        ('H50', 'الحول الآخر', 'Other strabismus', 'strabismus'),
        ('H52', 'اضطرابات الانكسار والتكيف', 'Disorders of refraction and accommodation', 'refraction'),
        ('H52.0', 'قصر النظر', 'Myopia', 'refraction'),
        ('H52.1', 'طول النظر', 'Hypermetropia', 'refraction'),
        ('H52.2', 'اللابؤرية', 'Astigmatism', 'refraction'),
        ('H52.3', 'تفاوت الانكسار', 'Anisometropia', 'refraction'),
        ('H52.4', 'قصور التكيف', 'Presbyopia', 'refraction'),
        # Blindness and low vision (H54)
        ('H54', 'العمى وضعف البصر', 'Blindness and low vision', 'vision'),
        ('H54.0', 'العمى الثنائي', 'Blindness, both eyes', 'vision'),
        ('H54.1', 'عمى عين واحدة وضعف الأخرى', 'Blindness one eye, low vision other', 'vision'),
        ('H54.4', 'ضعف البصر الثنائي', 'Low vision, both eyes', 'vision'),
        # Other ophthalmic
        ('H00', 'التهاب جفن العين', 'Hordeolum and chalazion', 'eyelid'),
        ('H01', 'التهاب الجفن', 'Blepharitis', 'eyelid'),
        ('H02', 'اضطرابات الجفن الأخرى', 'Other disorders of eyelid', 'eyelid'),
        ('H02.0', 'انقلاب الجفن', 'Entropion', 'eyelid'),
        ('H02.1', 'ارتداد الجفن', 'Ectropion', 'eyelid'),
        ('H02.2', 'ارتخاء الجفن', 'Ptosis', 'eyelid'),
        ('H04', 'اضطرابات الجهاز الدمعي', 'Disorders of lacrimal system', 'lacrimal'),
        ('H04.0', 'التهاب الغدة الدمعية', 'Dacryoadenitis', 'lacrimal'),
        ('H04.4', 'انسداد القناة الدمعية', 'Lacrimal duct obstruction', 'lacrimal'),
        ('H05', 'اضطرابات المحجر', 'Disorders of orbit', 'orbit'),
        ('H05.0', 'التهاب المحجر', 'Orbital cellulitis', 'orbit'),
        ('Z01.0', 'فحص العين الروتيني', 'Routine eye examination', 'encounter'),
        ('Z96.1', 'وجود عدسة داخل العين', 'Presence of intraocular lens', 'encounter'),
        ('Z98.8', 'حالة بعد جراحة العين', 'Post eye surgery state', 'encounter'),
    ]
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    for code, ar, en, cat in codes:
        try:
            conn.execute(f"INSERT OR IGNORE INTO icd10_codes (code, title_ar, title_en, category) VALUES ({ph},{ph},{ph},{ph})",
                         (code, ar, en, cat))
        except Exception:
            pass
    conn.close()


def search_icd10(query='', category=None):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    sql = "SELECT * FROM icd10_codes WHERE (code LIKE ? OR title_ar LIKE ? OR title_en LIKE ?)"
    args = [f'%{query}%', f'%{query}%', f'%{query}%']
    if category:
        sql += " AND category = ?"
        args.append(category)
    sql += " ORDER BY code LIMIT 30"
    if USE_POSTGRES:
        sql = sql.replace('?', '%s')
        for i in range(len(args)):
            if isinstance(args[i], str) and '%' in args[i]:
                pass
    cur = conn.execute(sql, args)
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def ensure_admin():
    """Create default admin if no users exist."""
    conn = get_conn()
    cur = conn.execute("SELECT COUNT(*) FROM users")
    count = _val(cur)
    if count == 0:
        from passlib.context import CryptContext
        ctx = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
        conn.execute(
            "INSERT INTO users (username, hashed_password, role, approved) VALUES (?,?,?,?)" if not USE_POSTGRES else
            "INSERT INTO users (username, hashed_password, role, approved) VALUES (%s,%s,%s,%s)",
            ("admin", ctx.hash("admin123"), "admin", 1)
        )
    conn.close()


# ── Follow-ups ──

def add_follow_up(patient_id, follow_up_date, type_="routine", notes=None):
    conn = get_conn()
    if USE_POSTGRES:
        conn.execute("INSERT INTO follow_ups (patient_id, follow_up_date, type, notes) VALUES (%s,%s,%s,%s)",
                     (patient_id, follow_up_date, type_, notes))
    else:
        conn.execute("INSERT INTO follow_ups (patient_id, follow_up_date, type, notes) VALUES (?,?,?,?)",
                     (patient_id, follow_up_date, type_, notes))
    conn.close()


def get_follow_ups(patient_id, status=None):
    conn = get_conn()
    sql = "SELECT * FROM follow_ups WHERE patient_id = ?" if not USE_POSTGRES else "SELECT * FROM follow_ups WHERE patient_id = %s"
    args = [patient_id]
    if status:
        sql += " AND status = ?" if not USE_POSTGRES else " AND status = %s"
        args.append(status)
    sql += " ORDER BY follow_up_date DESC"
    cur = conn.execute(sql, args)
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_follow_up(fu_id, data):
    if not data:
        return
    conn = get_conn()
    set_clause = ", ".join([f"{k} = ?" for k in data])
    conn.execute(f"UPDATE follow_ups SET {set_clause} WHERE id = ?", (*data.values(), fu_id))
    conn.close()


def get_pending_follow_ups(limit=10):
    conn = get_conn()
    cur = conn.execute(
        "SELECT fu.*, p.name as patient_name FROM follow_ups fu LEFT JOIN patients p ON fu.patient_id = p.patient_id "
        "WHERE fu.status = 'pending' AND fu.follow_up_date <= date('now','+7 days') ORDER BY fu.follow_up_date LIMIT ?" if not USE_POSTGRES else
        "SELECT fu.*, p.name as patient_name FROM follow_ups fu LEFT JOIN patients p ON fu.patient_id = p.patient_id "
        "WHERE fu.status = 'pending' AND fu.follow_up_date <= CURRENT_DATE + INTERVAL '7 days' ORDER BY fu.follow_up_date LIMIT %s",
        (limit,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Patient Timeline ──

def get_patient_timeline(patient_id):
    conn = get_conn()
    events = []
    for r in conn.execute("SELECT 'exam' as ev_type, exam_date as ev_date, exam_type||' exam' as title, notes as description FROM eye_exams WHERE patient_id = ?" if not USE_POSTGRES else
                          "SELECT 'exam' as ev_type, exam_date as ev_date, exam_type||' exam' as title, notes as description FROM eye_exams WHERE patient_id = %s", (patient_id,)):
        events.append(dict(r))
    for r in conn.execute("SELECT 'surgery' as ev_type, surgery_date as ev_date, surgery_type||' - '||eye as title, notes as description FROM surgeries WHERE patient_id = ?" if not USE_POSTGRES else
                          "SELECT 'surgery' as ev_type, surgery_date as ev_date, surgery_type||' - '||eye as title, notes as description FROM surgeries WHERE patient_id = %s", (patient_id,)):
        events.append(dict(r))
    for r in conn.execute("SELECT 'visual_field' as ev_type, test_date as ev_date, 'Visual Field - '||eye as title, 'MD: '||mean_deviation||' PSD: '||pattern_std_deviation as description FROM visual_fields WHERE patient_id = ?" if not USE_POSTGRES else
                          "SELECT 'visual_field' as ev_type, test_date as ev_date, 'Visual Field - '||eye as title, 'MD: '||mean_deviation||' PSD: '||pattern_std_deviation as description FROM visual_fields WHERE patient_id = %s", (patient_id,)):
        events.append(dict(r))
    for r in conn.execute("SELECT 'oct' as ev_type, scan_date as ev_date, 'OCT - '||scan_type||' '||eye as title, findings as description FROM oct_scans WHERE patient_id = ?" if not USE_POSTGRES else
                          "SELECT 'oct' as ev_type, scan_date as ev_date, 'OCT - '||scan_type||' '||eye as title, findings as description FROM oct_scans WHERE patient_id = %s", (patient_id,)):
        events.append(dict(r))
    for r in conn.execute("SELECT 'lab' as ev_type, test_date as ev_date, test_type as title, result||' ('||normal_range||')' as description FROM investigations WHERE patient_id = ?" if not USE_POSTGRES else
                          "SELECT 'lab' as ev_type, test_date as ev_date, test_type as title, result||' ('||normal_range||')' as description FROM investigations WHERE patient_id = %s", (patient_id,)):
        events.append(dict(r))
    for r in conn.execute("SELECT 'follow_up' as ev_type, follow_up_date as ev_date, type||' follow-up' as title, notes as description FROM follow_ups WHERE patient_id = ?" if not USE_POSTGRES else
                          "SELECT 'follow_up' as ev_type, follow_up_date as ev_date, type||' follow-up' as title, notes as description FROM follow_ups WHERE patient_id = %s", (patient_id,)):
        events.append(dict(r))
    for r in conn.execute("SELECT 'admission' as ev_type, admission_date as ev_date, 'Admission' as title, admission_reason as description FROM admissions WHERE patient_id = ?" if not USE_POSTGRES else
                          "SELECT 'admission' as ev_type, admission_date as ev_date, 'Admission' as title, admission_reason as description FROM admissions WHERE patient_id = %s", (patient_id,)):
        events.append(dict(r))
    conn.close()
    events.sort(key=lambda e: (e.get("ev_date") or "", e.get("ev_type", "")), reverse=True)
    return events
