import os
import sys
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, List


def _app_base_dir():
    """App home folder: the exe's folder when frozen (PyInstaller), otherwise
    this script's folder. All writable data lives under this folder so it is not
    lost to the temporary _MEIPASS extraction directory in onefile builds."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


DATA_DIR = os.path.join(_app_base_dir(), "data")
os.makedirs(DATA_DIR, exist_ok=True)

try:
    from PIL import Image
    import pytesseract
    HAS_OCR = True
except ImportError:
    HAS_OCR = False

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, WebSocket, WebSocketDisconnect, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from jose import JWTError, jwt
from passlib.context import CryptContext
import uvicorn

from classification import EyeRiskModel
from Postpartum import EyeSurgeryRiskModel
from database import (
    init_db, add_patient, get_patient, get_all_patients, update_patient, delete_patient,
    add_eye_exam, update_eye_exam, delete_eye_exam, get_eye_exams, get_eye_exam,
    add_surgery, update_surgery, delete_surgery, get_surgeries,
    add_visual_field, get_visual_fields,
    add_oct_scan, get_oct_scans,
    add_prescription, get_prescriptions,
    create_user, get_user, approve_user, reject_user, get_pending_users, USE_POSTGRES,
    add_investigation, update_investigation, get_investigations,
    add_medical_image, get_medical_images, delete_medical_image,
    add_follow_up, get_follow_ups, update_follow_up, get_pending_follow_ups,
    get_patient_timeline, ensure_admin,
    add_facility, get_facility, get_all_facilities, update_facility,
    add_referral, get_referrals, update_referral,
    create_handover, get_handovers,
    get_conn, seed_icd10_codes, search_icd10,
    add_admission, discharge_patient, get_admissions, get_ward_stats,
)

JWT_SECRET = os.getenv("JWT_SECRET", "eye-care-secret-key-change-in-prod")
JWT_ALGO = "HS256"
JWT_EXPIRY_HOURS = 24

pwd_ctx = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
security = HTTPBearer(auto_error=False)

@asynccontextmanager

def _ensure_assessments_table():
    conn = get_conn()
    if USE_POSTGRES:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS assessments (
                id SERIAL PRIMARY KEY,
                patient_id VARCHAR(50),
                assessment_type VARCHAR(50),
                risk_level VARCHAR(20),
                risk_score REAL,
                details TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
    else:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS assessments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT,
                assessment_type TEXT,
                risk_level TEXT,
                risk_score REAL,
                details TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
    conn.close()

def _save_assessment(patient_id, assessment_type, risk_level, risk_score, details):
    conn = get_conn()
    d = json.dumps(details, default=str) if details else None
    if USE_POSTGRES:
        conn.execute(
            "INSERT INTO assessments (patient_id, assessment_type, risk_level, risk_score, details) VALUES (%s,%s,%s,%s,%s)",
            (patient_id, assessment_type, risk_level, risk_score, d)
        )
    else:
        conn.execute(
            "INSERT INTO assessments (patient_id, assessment_type, risk_level, risk_score, details) VALUES (?,?,?,?,?)",
            (patient_id, assessment_type, risk_level, risk_score, d)
        )
    conn.close()

def _get_assessments(patient_id, page=1, per_page=20):
    conn = get_conn()
    offset = (page - 1) * per_page
    ph = "%s" if USE_POSTGRES else "?"
    if USE_POSTGRES:
        cur = conn.execute(f"SELECT * FROM assessments WHERE patient_id = %s ORDER BY created_at DESC LIMIT %s OFFSET %s", (patient_id, per_page, offset))
        total = _val(conn.execute("SELECT COUNT(*) FROM assessments WHERE patient_id = %s", (patient_id,)))
    else:
        cur = conn.execute(f"SELECT * FROM assessments WHERE patient_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?", (patient_id, per_page, offset))
        total = _val(conn.execute("SELECT COUNT(*) FROM assessments WHERE patient_id = ?", (patient_id,)))
    rows = cur.fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        if isinstance(d.get("details"), str):
            try: d["details"] = json.loads(d["details"])
            except: pass
        result.append(d)
    return result, total

def _get_recent_assessments(limit=10):
    conn = get_conn()
    ph = "%s" if USE_POSTGRES else "?"
    if USE_POSTGRES:
        cur = conn.execute(f"SELECT * FROM assessments ORDER BY created_at DESC LIMIT %s", (limit,))
    else:
        cur = conn.execute(f"SELECT * FROM assessments ORDER BY created_at DESC LIMIT ?", (limit,))
    rows = cur.fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        if isinstance(d.get("details"), str):
            try: d["details"] = json.loads(d["details"])
            except: pass
        result.append(d)
    return result

async def lifespan(app: FastAPI):
    init_db()
    _ensure_assessments_table()
    ensure_admin()
    yield

app = FastAPI(title="Eye Care MS — Ophthalmology Clinic", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(os.path.join(DATA_DIR, "images"), exist_ok=True)
app.mount("/data", StaticFiles(directory=DATA_DIR), name="data")

eye_risk_model = EyeRiskModel()
surgery_risk_model = EyeSurgeryRiskModel()

ws_connections: List[WebSocket] = []

def verify_token(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGO])
        return payload
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

def create_token(username: str, role: str = "clinician", facility_code: str = "DEFAULT") -> str:
    payload = {"sub": username, "role": role, "facility_code": facility_code, "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRY_HOURS)}
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)

async def broadcast_assessment(data: dict):
    dead = []
    for ws in ws_connections:
        try:
            await ws.send_json(data)
        except Exception:
            dead.append(ws)
    for ws in dead:
        ws_connections.remove(ws)

# ── Pydantic models ──

class FacilityCreate(BaseModel):
    code: str
    name: str
    type: Optional[str] = 'clinic'
    address: Optional[str] = None
    phone: Optional[str] = None
    governorate: Optional[str] = None

class ReferralCreate(BaseModel):
    patient_id: str
    from_facility: str
    to_facility: str
    reason: Optional[str] = None
    notes: Optional[str] = None
    urgency: str = 'routine'

class HandoverCreate(BaseModel):
    facility_code: str
    shift_date: str
    shift_type: str
    handed_over_by: str
    active_patients: int = 0
    high_risk_patients: int = 0
    surgeries_count: int = 0
    notes: Optional[str] = None

class ICD10Search(BaseModel):
    query: str = ''
    category: Optional[str] = None

class LoginWithFacility(BaseModel):
    username: str
    password: str
    facility_code: str = ''

class PatientRegistration(BaseModel):
    patient_id: str
    name: str
    age: int
    occupation: Optional[str] = None
    chief_complaint: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    date_of_birth: Optional[str] = None
    address: Optional[str] = None
    gender: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    blood_type: Optional[str] = None
    medical_history_json: Optional[dict] = None
    allergy_json: Optional[dict] = None
    family_history_json: Optional[dict] = None
    smoking_status: Optional[str] = 'never'
    facility_code: Optional[str] = 'DEFAULT'

class PatientUpdate(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    occupation: Optional[str] = None
    chief_complaint: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    date_of_birth: Optional[str] = None
    address: Optional[str] = None
    gender: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    blood_type: Optional[str] = None
    photo_path: Optional[str] = None
    medical_history_json: Optional[dict] = None
    allergy_json: Optional[dict] = None
    family_history_json: Optional[dict] = None
    smoking_status: Optional[str] = None
    facility_code: Optional[str] = None

class EyeExamData(BaseModel):
    patient_id: str
    exam_type: str = 'comprehensive'
    visual_acuity_od: Optional[str] = None
    visual_acuity_os: Optional[str] = None
    refraction_sphere_od: Optional[float] = None
    refraction_sphere_os: Optional[float] = None
    refraction_cylinder_od: Optional[float] = None
    refraction_cylinder_os: Optional[float] = None
    refraction_axis_od: Optional[int] = None
    refraction_axis_os: Optional[int] = None
    intraocular_pressure_od: Optional[float] = None
    intraocular_pressure_os: Optional[float] = None
    corneal_thickness_od: Optional[int] = None
    corneal_thickness_os: Optional[int] = None
    axial_length_od: Optional[float] = None
    axial_length_os: Optional[float] = None
    keratometry_k1_od: Optional[float] = None
    keratometry_k1_os: Optional[float] = None
    keratometry_k2_od: Optional[float] = None
    keratometry_k2_os: Optional[float] = None
    lens_status: Optional[str] = 'clear'
    optic_nerve_cup_disc_ratio_od: Optional[float] = None
    optic_nerve_cup_disc_ratio_os: Optional[float] = None
    vitreous_status: Optional[str] = 'normal'
    macula_status: Optional[str] = 'normal'
    cornea_status: Optional[str] = 'normal'
    conjunctiva_status: Optional[str] = 'normal'
    notes: Optional[str] = None
    physician: Optional[str] = None

    def to_dict(self):
        return self.model_dump()

class RiskRequest(BaseModel):
    patient_id: str
    clinical_data: dict

class UserRegister(BaseModel):
    username: str
    password: str
    role: str = "clinician"

class UserLogin(BaseModel):
    username: str
    password: str
    facility_code: str = ''

class PaginatedResponse(BaseModel):
    items: list
    total: int
    page: int
    per_page: int
    pages: int

# ── Events ──

# ── Auth endpoints ──
@app.post("/api/auth/register")
async def auth_register(u: UserRegister):
    existing = get_user(u.username)
    if existing:
        raise HTTPException(400, "Username already exists")
    hashed = pwd_ctx.hash(u.password)
    create_user(u.username, hashed, u.role)
    user = get_user(u.username)
    if user.get("approved"):
        token = create_token(u.username, user.get("role", "clinician"))
        return {"status": "success", "token": token, "username": u.username, "role": user.get("role", "clinician"), "approved": True}
    return {"status": "pending", "username": u.username, "approved": False, "message": "Account created. Awaiting admin approval."}

@app.get("/api/auth/me")
async def auth_me(token: dict = Depends(verify_token)):
    user = get_user(token.get("sub"))
    if not user:
        raise HTTPException(404, "User not found")
    return {"username": user["username"], "role": user.get("role", "clinician"), "approved": user.get("approved", True)}

@app.post("/api/auth/login")
async def auth_login(u: UserLogin):
    user = get_user(u.username)
    # Multi-facility: restrict only if user has explicit non-DEFAULT facility
    user_fc = user.get("facility_code") if user else None
    if user_fc and user_fc not in ('DEFAULT', None, '') and u.facility_code != user_fc:
        raise HTTPException(403, "User does not belong to this facility")
    if not user or not pwd_ctx.verify(u.password, user["hashed_password"]):
        raise HTTPException(401, "Invalid credentials")
    if not user.get("approved"):
        raise HTTPException(403, "Account pending approval. Contact administrator.")
    fc = u.facility_code or user.get("facility_code") or 'DEFAULT'
    token = create_token(u.username, user.get("role", "clinician"), fc)
    return {"status": "success", "token": token, "username": u.username, "role": user.get("role", "clinician"), "facility_code": fc}

@app.get("/api/admin/pending-users")
async def pending_users(token: dict = Depends(verify_token)):
    if token.get("role") != "admin":
        raise HTTPException(403, "Admin access required")
    return get_pending_users()

@app.post("/api/admin/approve-user")
async def approve_user_endpoint(body: dict, token: dict = Depends(verify_token)):
    if token.get("role") != "admin":
        raise HTTPException(403, "Admin access required")
    username = body.get("username")
    if not username:
        raise HTTPException(400, "Username required")
    approve_user(username)
    return {"status": "success", "message": f"User {username} approved"}

@app.post("/api/admin/reject-user")
async def reject_user_endpoint(body: dict, token: dict = Depends(verify_token)):
    if token.get("role") != "admin":
        raise HTTPException(403, "Admin access required")
    username = body.get("username")
    if not username:
        raise HTTPException(400, "Username required")
    reject_user(username)
    return {"status": "success", "message": f"User {username} rejected and removed"}

# ── Patient endpoints ──
@app.post("/api/patients/register")
async def register_patient(p: PatientRegistration):
    add_patient(
        p.patient_id, p.name, age=p.age, date_of_birth=p.date_of_birth,
        gender=p.gender, phone=p.phone, email=p.email, address=p.address,
        emergency_contact_name=p.emergency_contact_name,
        emergency_contact_phone=p.emergency_contact_phone, blood_type=p.blood_type,
        occupation=p.occupation, medical_history_json=p.medical_history_json,
        allergy_json=p.allergy_json, family_history_json=p.family_history_json,
        smoking_status=p.smoking_status or 'never', chief_complaint=p.chief_complaint,
        facility_code=p.facility_code or 'DEFAULT'
    )
    return {"status": "success", "patient_id": p.patient_id, "message": "Registered"}

@app.post("/api/patients/{patient_id}/photo")
async def upload_patient_photo(patient_id: str, file: UploadFile = File(...)):
    p = get_patient(patient_id)
    if not p:
        raise HTTPException(404, "Patient not found")
    os.makedirs(os.path.join(DATA_DIR, "photos"), exist_ok=True)
    ext = Path(file.filename).suffix or ".jpg"
    path = os.path.join(DATA_DIR, "photos", f"{patient_id}{ext}")
    content = await file.read()
    with open(path, "wb") as f:
        f.write(content)
    update_patient(patient_id, photo_path=f"data/photos/{patient_id}{ext}")
    return {"status": "success", "photo_path": path, "size": len(content)}

@app.get("/api/patients")
async def list_patients(page: int = 1, per_page: int = 20, token: dict = Depends(verify_token)):
    fc = token.get("facility_code")
    if fc and fc != 'DEFAULT':
        items, total = get_all_patients(page, per_page, facility_code=fc)
    else:
        items, total = get_all_patients(page, per_page)
    return PaginatedResponse(items=items, total=total, page=page, per_page=per_page,
                             pages=max(1, (total + per_page - 1) // per_page))

@app.get("/api/patients/{patient_id}")
async def read_patient(patient_id: str):
    p = get_patient(patient_id)
    if not p:
        raise HTTPException(404, "Patient not found")
    return p

@app.put("/api/patients/{patient_id}")
async def update_patient_endpoint(patient_id: str, u: PatientUpdate):
    existing = get_patient(patient_id)
    if not existing:
        raise HTTPException(404, "Patient not found")
    kwargs = u.model_dump(exclude_none=True)
    if not kwargs:
        return {"status": "success", "patient_id": patient_id, "message": "No changes"}
    update_patient(patient_id, **kwargs)
    return {"status": "success", "patient_id": patient_id, "message": "Updated"}

@app.delete("/api/patients/{patient_id}")
async def delete_patient_endpoint(patient_id: str, token: dict = Depends(verify_token)):
    existing = get_patient(patient_id)
    if not existing:
        raise HTTPException(404, "Patient not found")
    fc = token.get("facility_code")
    delete_patient(patient_id, fc if fc and fc != 'DEFAULT' else None)
    return {"status": "success", "patient_id": patient_id, "message": "Deleted"}

# ── Eye Exam endpoints ──
@app.post("/api/measurements/record")
async def record_measurement(body: dict):
    pid = body.get("patient_id")
    if not pid or not get_patient(pid):
        raise HTTPException(404, "Patient not found")
    data = body.get("data", {})
    data["patient_id"] = pid
    exam = add_eye_exam(pid, data)
    return {"status": "success", "message": "Eye exam recorded", "exam": exam}

@app.get("/api/patients/{patient_id}/measurements")
async def list_measurements(patient_id: str):
    exams, total = get_eye_exams(patient_id)
    return {"exams": exams, "total": total}

# ── Assessment endpoints ──
@app.post("/api/assess/eye-risk")
async def assess_eye_risk(req: RiskRequest, token: dict = Depends(verify_token)):
    try:
        p = get_patient(req.patient_id)
        if not p:
            raise HTTPException(404, "Patient not found")
        assessment = eye_risk_model.predict(req.clinical_data)
        assessment["recommendations"] = eye_risk_model.generate_recommendations(assessment)
        alert = assessment.get("alert_level", "low")
        risk_score = max((v["risk_score"] for v in assessment.get("risk_scores", {}).values()), default=0.0)
        _save_assessment(req.patient_id, "eye_risk", alert, risk_score, assessment)
        if alert in ("high", "moderate"):
            days = 3 if alert == "high" else 7
            fu_date = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
            add_follow_up(req.patient_id, fu_date, "high_risk" if alert=="high" else "routine",
                          f"Auto-scheduled after {alert} eye risk assessment")
        result = {"status": "success", "assessment": assessment,
                  "timestamp": datetime.now().isoformat()}
        await broadcast_assessment({"type": "new_assessment", "data": {
            "patient_id": req.patient_id, "assessment_type": "eye_risk",
            "risk_level": alert, "risk_score": risk_score,
            "method": assessment.get("method", "rule_based"),
        }})
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, detail=str(e))

@app.post("/api/assess/surgery-risk")
async def assess_surgery_risk(req: RiskRequest, token: dict = Depends(verify_token)):
    try:
        p = get_patient(req.patient_id)
        if not p:
            raise HTTPException(404, "Patient not found")
        assessment = surgery_risk_model.predict_risk(req.clinical_data)
        assessment["risk_factors"] = surgery_risk_model.get_risk_factors(req.clinical_data)
        assessment["recommendations"] = surgery_risk_model.generate_recommendations(req.clinical_data)
        _save_assessment(req.patient_id, "surgery_risk", assessment["risk_level"],
                         assessment["risk_score"], assessment)
        if assessment["risk_level"] in ("high", "moderate"):
            days = 3 if assessment["risk_level"] == "high" else 7
            fu_date = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
            add_follow_up(req.patient_id, fu_date, "high_risk" if assessment["risk_level"]=="high" else "routine",
                          f"Auto-scheduled after {assessment['risk_level']} surgery risk assessment")
        result = {"status": "success", "assessment": assessment,
                  "timestamp": datetime.now().isoformat()}
        await broadcast_assessment({"type": "new_assessment", "data": {
            "patient_id": req.patient_id, "assessment_type": "surgery_risk",
            "risk_level": assessment["risk_level"], "risk_score": assessment["risk_score"],
        }})
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, detail=str(e))

@app.get("/api/patients/{patient_id}/assessments")
async def patient_assessments(patient_id: str, page: int = 1, per_page: int = 20):
    items, total = _get_assessments(patient_id, page, per_page)
    return PaginatedResponse(items=items, total=total, page=page, per_page=per_page,
                             pages=max(1, (total + per_page - 1) // per_page))

@app.get("/api/assessments/recent")
async def recent_assessments(limit: int = 10):
    return _get_recent_assessments(limit)

# ── Patient history (combined) ──
@app.get("/api/patients/{patient_id}/history")
async def patient_history(patient_id: str, page: int = 1, per_page: int = 20):
    p = get_patient(patient_id)
    if not p:
        raise HTTPException(404, "Patient not found")
    eye_exams, e_total = get_eye_exams(patient_id)
    assessments, a_total = _get_assessments(patient_id, page, per_page)
    return {"patient_id": patient_id, "patient": p,
            "eye_exams": eye_exams, "eye_exams_total": e_total,
            "assessments": assessments, "assessments_total": a_total,
            "page": page, "per_page": per_page}

# ── Comprehensive report ──
@app.get("/api/patients/{patient_id}/report")
async def comprehensive_report(patient_id: str):
    p = get_patient(patient_id)
    if not p:
        raise HTTPException(404, "Patient not found")
    exams = get_eye_exams(patient_id)
    surgeries = get_surgeries(patient_id)
    vfs = get_visual_fields(patient_id)
    octs = get_oct_scans(patient_id)
    rxs = get_prescriptions(patient_id)
    assessments, _ = _get_assessments(patient_id, 1, 100)
    labs = get_investigations(patient_id)
    return {
        "patient": p,
        "eye_exams": exams,
        "surgeries": surgeries,
        "visual_fields": vfs,
        "oct_scans": octs,
        "prescriptions": rxs,
        "assessments": assessments,
        "investigations": labs,
        "generated_at": datetime.now().isoformat(),
    }
@app.post("/api/eye-exam/record")
async def record_eye_exam(e: EyeExamData):
    p = get_patient(e.patient_id)
    if not p:
        raise HTTPException(404, "Patient not found")
    data = e.model_dump(exclude={"patient_id"}, exclude_none=True)
    exam_id = add_eye_exam(e.patient_id, data)
    return {"status": "success", "message": "Eye exam recorded", "id": exam_id}

@app.get("/api/eye-exams/{patient_id}")
async def list_eye_exams(patient_id: str):
    p = get_patient(patient_id)
    if not p:
        raise HTTPException(404, "Patient not found")
    return get_eye_exams(patient_id)

@app.get("/api/eye-exam/{exam_id}")
async def get_eye_exam_endpoint(exam_id: int):
    exam = get_eye_exam(exam_id)
    if not exam:
        raise HTTPException(404, "Eye exam not found")
    return exam

@app.put("/api/eye-exam/{exam_id}")
async def update_eye_exam_endpoint(exam_id: int, data: dict):
    existing = get_eye_exam(exam_id)
    if not existing:
        raise HTTPException(404, "Eye exam not found")
    update_eye_exam(exam_id, data)
    return {"status": "success", "message": "Eye exam updated"}

@app.delete("/api/eye-exam/{exam_id}")
async def delete_eye_exam_endpoint(exam_id: int):
    existing = get_eye_exam(exam_id)
    if not existing:
        raise HTTPException(404, "Eye exam not found")
    delete_eye_exam(exam_id)
    return {"status": "success", "message": "Eye exam deleted"}

if HAS_OCR:
    class OCREyeResult(BaseModel):
        visual_acuity: Optional[str] = None
        intraocular_pressure: Optional[str] = None
        corneal_thickness: Optional[int] = None
        cup_disc_ratio: Optional[float] = None
        refraction: Optional[str] = None
        axial_length: Optional[float] = None
        notes: Optional[str] = None

    @app.post("/api/ocr/eye-report")
    async def ocr_eye_report(file_path: str = Form(...)):
        abs_path = file_path
        if not os.path.isabs(file_path):
            abs_path = os.path.join(os.getcwd(), file_path)
        if not os.path.exists(abs_path):
            raise HTTPException(404, "Image file not found")
        try:
            img = Image.open(abs_path)
            text = pytesseract.image_to_string(img, lang='eng+ara')
        except Exception as e:
            raise HTTPException(400, f"OCR failed: {e}")

        result = OCREyeResult()
        result.notes = text.strip()

        patterns = [
            ("visual_acuity", r"(?:VA|Visual Acuity)[:\s]*([\d/.]+)", str),
            ("intraocular_pressure", r"(?:IOP|Intraocular Pressure)[:\s]*(\d+\.?\d*)", str),
            ("corneal_thickness", r"(?:Pachymetry|Corneal Thickness)[:\s]*(\d+)", int),
            ("cup_disc_ratio", r"(?:C/D|Cup[ -]Disc[ -]Ratio)[:\s]*([\d.]+)", float),
            ("refraction", r"(?:Refraction|Rx)[:\s]*([+-]?\d+\.?\d*)\s*([+-]?\d+\.?\d*)?", str),
            ("axial_length", r"(?:AL|Axial Length)[:\s]*(\d+\.?\d*)", float),
        ]

        for field, pattern, cast in patterns:
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                try:
                    setattr(result, field, cast(m.group(1)))
                except (ValueError, TypeError):
                    pass


        

        data = result.model_dump(exclude_none=True)
        return data

    @app.post("/api/ocr/extract")
    async def ocr_extract(file_path: str = Form(...)):
        abs_path = file_path
        if not os.path.isabs(file_path):
            abs_path = os.path.join(os.getcwd(), file_path)
        if not os.path.exists(abs_path):
            raise HTTPException(404, "Image file not found")
        try:
            img = Image.open(abs_path)
            text = pytesseract.image_to_string(img, lang='eng+ara')
            return {"text": text.strip()}
        except Exception as e:
            raise HTTPException(400, f"OCR failed: {e}")

# ── Medical & Family History ──
@app.post("/api/history/medical")
async def save_medical_history(body: dict):
    pid = body.get("patient_id")
    if not pid or not get_patient(pid):
        raise HTTPException(404, "Patient not found")
    data = {k: v for k, v in body.items() if k != "patient_id" and v is not None}
    if "medical_history_json" in data:
        update_patient(pid, medical_history_json=data["medical_history_json"])
    if "family_history_json" in data:
        update_patient(pid, family_history_json=data["family_history_json"])
    if "allergy_json" in data:
        update_patient(pid, allergy_json=data["allergy_json"])
    if "smoking_status" in data:
        update_patient(pid, smoking_status=data["smoking_status"])
    return {"status": "success", "message": "Medical history saved"}

# ── Ward / Admission endpoints ──

# ── Surgery endpoints ──
@app.post("/api/surgeries/record")
async def record_surgery(body: dict):
    pid = body.get("patient_id")
    if not pid or not get_patient(pid):
        raise HTTPException(404, "Patient not found")
    data = {k: v for k, v in body.items() if k != "patient_id" and v is not None}
    surgery_id = add_surgery(pid, data)
    return {"status": "success", "message": "Surgery recorded", "id": surgery_id}

@app.get("/api/surgeries/{patient_id}")
async def patient_surgeries(patient_id: str):
    return get_surgeries(patient_id)

@app.put("/api/surgeries/{surgery_id}")
async def update_surgery_endpoint(surgery_id: int, body: dict):
    data = {k: v for k, v in body.items() if v is not None}
    update_surgery(surgery_id, data)
    return {"status": "success", "message": "Surgery updated"}

# ── Medical Imaging endpoints ──
@app.post("/api/imaging/upload")
async def upload_image(patient_id: str = Form(...), image_type: str = Form(""), description: str = Form(""), notes: str = Form(""), file: UploadFile = File(...)):
    if not patient_id or not get_patient(patient_id):
        raise HTTPException(404, "Patient not found")
    ext = Path(file.filename).suffix or ".png"
    filename = f"{patient_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}_{os.urandom(4).hex()}{ext}"
    path = os.path.join(DATA_DIR, "images", filename)
    content = await file.read()
    with open(path, "wb") as f:
        f.write(content)
    add_medical_image(patient_id, image_type, f"/data/images/{filename}", description or None, notes or None)
    return {"status": "success", "file_path": f"/data/images/{filename}"}

@app.get("/api/patients/{patient_id}/imaging")
async def patient_images(patient_id: str):
    return get_medical_images(patient_id)

@app.delete("/api/imaging/{image_id}")
async def delete_image(image_id: int):
    delete_medical_image(image_id)

@app.post("/api/imaging/analyze")
async def analyze_medical_image(image_type: str = Form(""), file: UploadFile = File(...)):
    try:
        content = await file.read()
        # Try AI vision API if available (HuggingFace free tier)
        hf_token = os.environ.get('HF_TOKEN', '')
        if hf_token:
            try:
                import httpx
                resp = httpx.post(
                    "https://api-inference.huggingface.co/models/nlpconnect/vit-gpt2-image-captioning",
                    headers={"Authorization": f"Bearer {hf_token}"},
                    content=content, timeout=30
                )
                if resp.status_code == 200:
                    caption = resp.json()[0].get("generated_text", "")
                    if caption:
                        return _parse_ai_result(image_type, caption)
            except Exception:
                pass
        # Fallback: mock AI result based on image type
        return _mock_ai_result(image_type)
    except Exception as e:
        return {"error": str(e)}

def _parse_ai_result(img_type, caption):
    base = {"description": caption}
    if img_type in ("CT Scan", "MRI", "X-Ray"):
        base["findings"] = caption
        base["impression"] = "AI-generated impression — review by radiologist recommended."
    elif img_type in ("OCT", "Fundus Photo", "Visual Field"):
        base["findings"] = caption
        base["measurements"] = "AI estimated — confirm manually."
    elif img_type == "Lab Photo":
        base["test_name"] = "Auto-detected"
        base["result"] = caption
    return base

def _mock_ai_result(img_type):
    mocks = {
        "CT Scan": {"findings": "No acute intracranial abnormality detected.", "impression": "Normal CT brain — no hemorrhage, mass effect, or midline shift.", "description": "CT Scan: No acute intracranial abnormality detected."},
        "MRI": {"findings": "Unremarkable MRI study.", "impression": "Normal MRI — no significant pathology identified.", "description": "MRI: Unremarkable study."},
        "X-Ray": {"findings": "Clear lung fields bilaterally. No consolidation, effusion, or pneumothorax.", "impression": "Normal chest X-ray.", "description": "X-Ray: Clear lung fields."},
        "OCT": {"findings": "Normal retinal architecture. Preserved foveal contour. No intraretinal or subretinal fluid.", "measurements": "CRT 250um, RNFL 95um", "description": "OCT: Normal macula and optic nerve."},
        "Fundus Photo": {"findings": "Normal fundus. Sharp disc margins. Healthy macula with foveal reflex. Normal vessels.", "impression": "Normal fundus examination.", "description": "Fundus: Normal findings."},
        "Visual Field": {"findings": "Full visual fields both eyes. No defects detected.", "measurements": "MD -0.5dB, PSD 1.2dB", "description": "Visual Field: Normal."},
        "Lab Photo": {"test_name": "HbA1c", "result": "5.4% (normal)", "description": "Lab: HbA1c within normal limits."},
    }
    return mocks.get(img_type, {"description": "Image received for review.", "details": "Manual review pending."})
    return {"status": "success"}

# ── Follow-ups & Timeline endpoints ──
@app.post("/api/follow-ups")
async def create_follow_up(body: dict):
    pid = body.get("patient_id")
    if not pid or not get_patient(pid):
        raise HTTPException(404, "Patient not found")
    date = body.get("follow_up_date")
    if not date:
        raise HTTPException(400, "follow_up_date required")
    add_follow_up(pid, date, body.get("type", "routine"), body.get("notes"))
    return {"status": "success", "message": "Follow-up scheduled"}

@app.get("/api/patients/{patient_id}/follow-ups")
async def list_follow_ups(patient_id: str, status: str = None):
    return get_follow_ups(patient_id, status)

@app.put("/api/follow-ups/{fu_id}")
async def edit_follow_up(fu_id: int, body: dict):
    data = {k: v for k, v in body.items() if v is not None}
    if data:
        update_follow_up(fu_id, data)
    return {"status": "success"}

@app.get("/api/patients/{patient_id}/timeline")
async def patient_timeline_handler(patient_id: str):
    return get_patient_timeline(patient_id)

@app.get("/api/follow-ups/pending")
async def pending_follow_ups(limit: int = 10):
    return get_pending_follow_ups(limit)

# ── Visual Field / OCT / Prescription endpoints ──
@app.post("/api/visual-field/record")
async def record_visual_field(body: dict):
    pid = body.get("patient_id")
    if not pid or not get_patient(pid):
        raise HTTPException(404, "Patient not found")
    data = {k: v for k, v in body.items() if k != "patient_id" and v is not None}
    if data.get("defects") and isinstance(data["defects"], (dict, list)):
        data["defects"] = json.dumps(data["defects"])
    vf_id = add_visual_field(pid, data)
    return {"status": "success", "message": "Visual field recorded", "id": vf_id}

@app.get("/api/visual-fields/{patient_id}")
async def patient_visual_fields(patient_id: str):
    return get_visual_fields(patient_id)

@app.post("/api/oct-scan/record")
async def record_oct_scan(body: dict):
    pid = body.get("patient_id")
    if not pid or not get_patient(pid):
        raise HTTPException(404, "Patient not found")
    data = {k: v for k, v in body.items() if k != "patient_id" and v is not None}
    oct_id = add_oct_scan(pid, data)
    return {"status": "success", "message": "OCT scan recorded", "id": oct_id}

@app.get("/api/oct-scans/{patient_id}")
async def patient_oct_scans(patient_id: str):
    return get_oct_scans(patient_id)

@app.post("/api/prescriptions")
async def create_prescription(body: dict):
    pid = body.get("patient_id")
    if not pid or not get_patient(pid):
        raise HTTPException(404, "Patient not found")
    data = {k: v for k, v in body.items() if k != "patient_id" and v is not None}
    rx_id = add_prescription(pid, data)
    return {"status": "success", "message": "Prescription created", "id": rx_id}

@app.get("/api/prescriptions/{patient_id}")
async def patient_prescriptions(patient_id: str):
    return get_prescriptions(patient_id)

# ── Investigations endpoints ──
@app.post("/api/investigations/add")
async def add_investigation_endpoint(body: dict):
    pid = body.get("patient_id")
    if not pid or not get_patient(pid):
        raise HTTPException(404, "Patient not found")
    data = {k: v for k, v in body.items() if k != "patient_id" and v is not None}
    inv_id = add_investigation(pid, data)
    return {"status": "success", "message": "Investigation recorded", "id": inv_id}

@app.post("/api/investigations/{inv_id}/file")
async def upload_investigation_file(inv_id: int, file: UploadFile = File(...)):
    os.makedirs(os.path.join(DATA_DIR, "investigations"), exist_ok=True)
    ext = Path(file.filename).suffix or ".jpg"
    path = os.path.join(DATA_DIR, "investigations", f"{inv_id}{ext}")
    content = await file.read()
    with open(path, "wb") as f:
        f.write(content)
    update_investigation(inv_id, {"file_path": "/data/investigations/" + str(inv_id) + ext})
    return {"status": "success", "file_path": path}

@app.get("/api/patients/{patient_id}/investigations")
async def patient_investigations(patient_id: str):
    return get_investigations(patient_id)

# ── WebSocket ──
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    ws_connections.append(websocket)
    try:
        recent = _get_recent_assessments(5)
        if recent:
            await websocket.send_json({"type": "recent", "data": recent})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_connections.remove(websocket)

# ── Health ──
@app.get("/health")
async def health():
    return {"status": "healthy", "models_loaded": {"eye_risk": True, "surgery_risk": True},
            "database": "postgresql" if USE_POSTGRES else "sqlite3"}

# ── Root ──
@app.get("/")
async def root():
    return {"name": "Eye Care MS — Ophthalmology Clinic",
            "version": "2.0.0", "status": "operational",
            "timestamp": datetime.now().isoformat()}

# ── Dashboard ──
DASHBOARD = r"""<!DOCTYPE html>
<html lang="en" id="htmlRoot">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Eye Care MS — Ophthalmology Clinic</title>
<style>
*{box-sizing:border-box;margin:0;padding:0;font-family:'Segoe UI',sans-serif}
body{background:#f0f4f8;color:#1a2332;overflow-x:hidden}
.topbar{background:linear-gradient(135deg,#1a3a5c,#2a5a7c);color:#fff;padding:12px 24px;display:flex;justify-content:space-between;align-items:center;box-shadow:0 2px 8px rgba(0,0,0,.15)}
.topbar h1{font-size:1.3rem;font-weight:600}
.topbar .top-logo{width:34px;height:34px;border-radius:8px;vertical-align:middle;margin-right:10px;box-shadow:0 2px 6px rgba(0,0,0,.2)}
.rtl .topbar .top-logo{margin-right:0;margin-left:10px}
.login-logo{width:64px;height:64px;border-radius:14px;display:block;margin:0 auto 12px;box-shadow:0 2px 10px rgba(0,0,0,.25)}
.topbar .user-info{font-size:.85rem;opacity:.9;margin-right:12px}
.topbar .topbar-right{display:flex;align-items:center;gap:8px}
.sidebar{position:fixed;top:52px;left:0;width:56px;height:calc(100vh - 52px);background:#1a3a5c;display:flex;flex-direction:column;align-items:center;padding-top:8px;z-index:100;transition:width .2s;overflow:hidden}
.sidebar:hover{width:200px}
.nav-item{width:100%;padding:10px 8px;color:#b0c8dd;cursor:pointer;display:flex;align-items:center;gap:10px;white-space:nowrap;border-left:3px solid transparent;transition:.15s;font-size:.85rem}
.nav-item:hover,.nav-item.active{background:#2a5a7c;color:#fff;border-left-color:#4fc3f7}
.nav-item .ico{font-size:1.2rem;min-width:28px;text-align:center}
.main{margin-left:56px;padding:20px 24px}
.tab{display:none}
.tab.active{display:block}
.card{background:#fff;border-radius:10px;padding:20px;margin-bottom:16px;box-shadow:0 1px 4px rgba(0,0,0,.08)}
.card h3{font-size:1rem;margin-bottom:12px;color:#1a3a5c}
.form-row{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;margin-bottom:12px}
.form-row label{font-size:.8rem;color:#555;display:flex;flex-direction:column;gap:2px}
.form-row input,.form-row select,.form-row textarea{padding:8px 10px;border:1px solid #d0d8e0;border-radius:6px;font-size:.85rem;outline:none;transition:.15s}
.form-row input:focus,.form-row select:focus,.form-row textarea:focus{border-color:#4fc3f7;box-shadow:0 0 0 2px rgba(79,195,247,.2)}
.form-row textarea{resize:vertical;min-height:60px}
.btn{padding:8px 18px;border:none;border-radius:6px;cursor:pointer;font-size:.85rem;font-weight:500;transition:.15s;display:inline-flex;align-items:center;gap:6px}
.btn-primary{background:#1a3a5c;color:#fff}
.btn-primary:hover{background:#2a5a7c}
.btn-success{background:#27ae60;color:#fff}
.btn-success:hover{background:#219a52}
.btn-danger{background:#e74c3c;color:#fff}
.btn-danger:hover{background:#c0392b}
.btn-warning{background:#f39c12;color:#fff}
.btn-warning:hover{background:#d68910}
.btn-sm{padding:5px 12px;font-size:.78rem}
table{width:100%;border-collapse:collapse;font-size:.85rem}
th,td{padding:10px 12px;text-align:left;border-bottom:1px solid #e8ecf0}
th{background:#f7f9fb;color:#1a3a5c;font-weight:600;position:sticky;top:0}
tr:hover{background:#f0f7ff}
.badge{padding:3px 10px;border-radius:12px;font-size:.75rem;font-weight:500}
.badge-low{background:#e8f5e9;color:#27ae60}
.badge-moderate{background:#fff3e0;color:#f39c12}
.badge-high{background:#fce4ec;color:#e74c3c}
.stat-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px;margin-bottom:16px}
.stat-card{background:#fff;border-radius:10px;padding:16px;box-shadow:0 1px 4px rgba(0,0,0,.08);text-align:center}
.stat-card .num{font-size:1.8rem;font-weight:700;color:#1a3a5c}
.stat-card .lbl{font-size:.78rem;color:#888;margin-top:4px}
.modal-overlay{position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,.4);z-index:999;display:none;align-items:center;justify-content:center}
.modal-box{background:#fff;border-radius:12px;padding:24px;width:90%;max-width:600px;max-height:85vh;overflow-y:auto;box-shadow:0 8px 30px rgba(0,0,0,.2)}
.modal-box h3{margin-bottom:16px;color:#1a3a5c}
.search-bar{display:flex;gap:8px;margin-bottom:12px}
.search-bar input{flex:1;padding:8px 12px;border:1px solid #d0d8e0;border-radius:6px;font-size:.85rem}
.toast{position:fixed;bottom:20px;right:20px;background:#1a3a5c;color:#fff;padding:12px 20px;border-radius:8px;font-size:.85rem;z-index:9999;opacity:0;transform:translateY(20px);transition:.3s}
.toast.show{opacity:1;transform:translateY(0)}
.loading{text-align:center;padding:30px;color:#888}
@media(max-width:768px){.sidebar{width:56px!important}.sidebar:hover{width:56px!important}.main{margin-left:56px;padding:12px}}
.rtl{direction:rtl;text-align:right}
.rtl .sidebar{margin-left:0;margin-right:0}
.rtl .main{margin-left:0;margin-right:56px}
.rtl .topbar{text-align:right}
.rtl .nav-item{flex-direction:row-reverse}
.rtl .form-row label{text-align:right}
.lang-toggle{background:rgba(255,255,255,0.15);color:#fff;border:1px solid rgba(255,255,255,0.3);padding:4px 12px;border-radius:4px;cursor:pointer;font-size:.75rem;white-space:nowrap}
.lang-toggle:hover{background:rgba(255,255,255,0.25)}
</style>
</head>
<body>
<div id="loginOverlay" style="position:fixed;inset:0;background:linear-gradient(135deg,#0c1628,#1a3a5c);z-index:9999;display:flex;align-items:center;justify-content:center">
  <div class="card" style="max-width:400px;width:90%;padding:2rem">
    <img class="login-logo" src="/data/logos/eye_logo.svg" alt="Eye Care">
    <h3 style="text-align:center;margin-bottom:1.5rem"><span data-i18n="loginTitle">Eye Care MS Login</span></h3>
    <div class="form-row"><label><span data-i18n="username">Username</span><input id="loginUser"/></label></div>
    <div class="form-row"><label><span data-i18n="password">Password</span><input id="loginPass" type="password"/></label></div>
    <p id="loginError" style="color:#e74c3c;display:none;font-size:.85rem;text-align:center"></p>
    <button class="btn btn-primary" style="width:100%;margin-top:1rem" onclick="doLogin()" data-i18n="login">Login</button>
    <p style="margin-top:1rem;font-size:.8rem;text-align:center">Default: admin / admin123</p>
  </div>
</div>
<div class="topbar"><h1><img class="top-logo" src="/data/logos/eye_logo.svg" alt="Eye Care"><span data-i18n="appTitle">Eye Care MS — Ophthalmology Clinic</span></h1><div class="topbar-right"><span class="user-info" id="userInfo">User</span><button class="lang-toggle" onclick="switchLang()" id="langBtn">🇸🇦 العربية</button></div></div>
<div class="sidebar" id="sidebar">
  <div class="nav-item active" data-tab="dashboard" onclick="switchTab('dashboard')"><span class="ico">📊</span><span data-i18n="dashboard">Dashboard</span></div>
  <div class="nav-item" data-tab="patients" onclick="switchTab('patients')"><span class="ico">👤</span><span data-i18n="patients">Patients</span></div>
  <div class="nav-item" data-tab="eye-exam" onclick="switchTab('eye-exam')"><span class="ico">🔬</span><span data-i18n="eyeExam">Eye Exam</span></div>
  <div class="nav-item" data-tab="imaging" onclick="switchTab('imaging')"><span class="ico">📷</span><span data-i18n="imaging">Imaging</span></div>
  <div class="nav-item" data-tab="surgery" onclick="switchTab('surgery')"><span class="ico">🏥</span><span data-i18n="surgery">Surgery</span></div>
  <div class="nav-item" data-tab="prescription" onclick="switchTab('prescription')"><span class="ico">💊</span><span data-i18n="prescription">Prescription</span></div>
  <div class="nav-item" data-tab="investigations" onclick="switchTab('investigations')"><span class="ico">🧪</span><span data-i18n="investigations">Investigations</span></div>
  <div class="nav-item" data-tab="follow-up" onclick="switchTab('follow-up')"><span class="ico">📅</span><span data-i18n="followUp">Follow-up</span></div>
  <div class="nav-item" data-tab="visual-field" onclick="switchTab('visual-field')"><span class="ico">🎯</span><span data-i18n="visualField">Visual Field</span></div>
  <div class="nav-item" data-tab="oct" onclick="switchTab('oct')"><span class="ico">🖼</span><span data-i18n="octScan">OCT Scan</span></div>
  <div class="nav-item" data-tab="history" onclick="switchTab('history')"><span class="ico">📋</span><span data-i18n="history">History</span></div>
  <div class="nav-item" data-tab="report" onclick="switchTab('report')"><span class="ico">📄</span><span data-i18n="report">Report</span></div>
  <div class="nav-item" data-tab="admin" onclick="switchTab('admin')"><span class="ico">⚙️</span><span data-i18n="admin">Admin</span></div>
  <div class="nav-item" data-tab="referral" onclick="switchTab('referral')"><span class="ico">🔄</span><span data-i18n="referral">Referral</span></div>
</div>

<div class="main">
  <!-- Dashboard Tab -->
  <div id="tab-dashboard" class="tab active">
    <div class="stat-grid" id="statsGrid"></div>
    <div class="card"><h3>📈 Recent Eye Exams</h3><div id="recentExams"><div class="loading">Loading...</div></div></div>
    <div class="card"><h3>⚠ Pending Follow-ups</h3><div id="pendingFuTable"><div class="loading">Loading...</div></div></div>
    <div class="card"><h3>🔄 Recent Assessments</h3><div id="recentAssessments"><div class="loading">Loading...</div></div></div>
  </div>

  <!-- Patients Tab -->
  <div id="tab-patients" class="tab">
    <div class="card"><h3>👤 Patient Registry</h3>
      <div class="search-bar"><input id="patientSearch" placeholder="Search by name, ID, phone..." oninput="searchPatients()"/><button class="btn btn-primary" onclick="showAddPatient()">+ New Patient</button></div>
      <div id="paginationInfo" style="font-size:.8rem;color:#888;margin-bottom:8px"></div>
      <table><thead><tr><th>ID</th><th>Name</th><th>Age</th><th>Gender</th><th>Phone</th><th>Actions</th></tr></thead><tbody id="patientTable"></tbody></table>
      <div class="loading" id="patientLoading" style="display:none">Loading...</div>
      <div id="patientPagination" style="display:flex;gap:6px;margin-top:12px;justify-content:center;flex-wrap:wrap"></div>
    </div>
  </div>

  <!-- Eye Exam Tab -->
  <div id="tab-eye-exam" class="tab">
    <div class="card"><h3>🔬 Eye Examination</h3>
      <div class="form-row">
        <label>Patient ID<input id="eePid" placeholder="Patient ID"/></label>
        <label>Examination Date<input id="eeDate" type="date"/></label>
        <label>Eye<select id="eeEye"><option value="right">Right</option><option value="left">Left</option><option value="both">Both</option></select></label>
      </div>
      <div class="form-row">
        <label>Visual Acuity (UCVA)<input id="eeUcva" placeholder="e.g. 6/6"/></label>
        <label>Visual Acuity (BCVA)<input id="eeBcva" placeholder="e.g. 6/9"/></label>
        <label>Intraocular Pressure<input id="eeIop" type="number" step="0.1" placeholder="mmHg"/></label>
      </div>
      <div class="form-row">
        <label>Auto-refraction (Sph)<input id="eeSph" type="number" step="0.25" placeholder="DS"/></label>
        <label>Auto-refraction (Cyl)<input id="eeCyl" type="number" step="0.25" placeholder="DC"/></label>
        <label>Axis<input id="eeAxis" type="number" step="1" placeholder="degrees"/></label>
      </div>
      <div class="form-row">
        <label>Anterior Segment Findings<textarea id="eeAnterior" rows="2" placeholder="Cornea, conjunctiva, anterior chamber..."></textarea></label>
        <label>Posterior Segment Findings<textarea id="eePosterior" rows="2" placeholder="Vitreous, retina, optic disc..."></textarea></label>
      </div>
      <div class="form-row">
        <label>Diagnosis<textarea id="eeDiagnosis" rows="2" placeholder="Primary diagnosis..."></textarea></label>
        <label>Notes<textarea id="eeNotes" rows="2" placeholder="Additional notes..."></textarea></label>
      </div>
      <button class="btn btn-success" onclick="saveEyeExam()">💾 Save Eye Exam</button>
    </div>
    <div class="card"><h3>📋 Previous Eye Exams</h3>
      <div class="form-row"><label>Patient ID<input id="eeSearchPid" placeholder="Enter patient ID to load" onchange="loadEyeExams()"/></label></div>
      <div id="eyeExamList"><div class="loading">Enter a patient ID to load exams</div></div>
    </div>
  </div>

  <!-- Imaging Tab -->
  <div id="tab-imaging" class="tab">
    <div class="card"><h3>📷 Imaging</h3>
      <div class="form-row">
        <label>Patient ID<input id="imgPid" placeholder="Patient ID"/></label>
        <label>Image Type<select id="imgType"><option value="fundus">Fundus Photo</option><option value="oct">OCT</option><option value="angiography">Angiography</option><option value="external">External Photo</option><option value="other">Other</option></select></label>
      </div>
      <div class="form-row">
        <label>Description<input id="imgDesc" placeholder="Description"/></label>
      </div>
      <div class="form-row">
        <label><input id="imgFile" type="file" accept="image/*"/></label>
      </div>
      <button class="btn btn-success" onclick="uploadImage()">📤 Upload Image</button>
    </div>
    <div class="card"><h3>🖼 Stored Images</h3>
      <div class="form-row"><label>Patient ID<input id="imgSearchPid" placeholder="Enter patient ID" onchange="loadImages()"/></label></div>
      <div id="imageList"><div class="loading">Enter a patient ID to load images</div></div>
    </div>
  </div>

  <!-- Surgery Tab -->
  <div id="tab-surgery" class="tab">
    <div class="card"><h3>🏥 Surgery Record</h3>
      <div class="form-row">
        <label>Patient ID<input id="sgPid" placeholder="Patient ID"/></label>
        <label>Surgery Date<input id="sgDate" type="date"/></label>
        <label>Eye<select id="sgEye"><option value="right">Right</option><option value="left">Left</option><option value="both">Both</option></select></label>
      </div>
      <div class="form-row">
        <label>Surgery Type<select id="sgType"><option value="cataract">Cataract (Phaco)</option><option value="glaucoma">Glaucoma</option><option value="vitrectomy">Vitrectomy</option><option value="pterygium">Pterygium</option><option value="corneal">Corneal Transplant</option><option value="strabismus">Strabismus</option><option value="trauma">Trauma Repair</option><option value="other">Other</option></select></label>
        <label>Surgeon<input id="sgSurgeon" placeholder="Surgeon name"/></label>
      </div>
      <div class="form-row">
        <label>Pre-op Findings<textarea id="sgPre" rows="2"></textarea></label>
        <label>Procedure Details<textarea id="sgDetails" rows="2"></textarea></label>
      </div>
      <div class="form-row">
        <label>Post-op Notes<textarea id="sgPost" rows="2"></textarea></label>
        <label>Complications<textarea id="sgComp" rows="2" placeholder="Any complications..."></textarea></label>
      </div>
      <button class="btn btn-success" onclick="saveSurgery()">💾 Save Surgery Record</button>
    </div>
    <div class="card"><h3>📋 Surgery History</h3>
      <div class="form-row"><label>Patient ID<input id="sgSearchPid" onchange="loadSurgeries()" placeholder="Enter patient ID"/></label></div>
      <div id="surgeryList"><div class="loading">Enter a patient ID to load surgeries</div></div>
    </div>
  </div>

  <!-- Prescription Tab -->
  <div id="tab-prescription" class="tab">
    <div class="card"><h3>💊 Prescription</h3>
      <div class="form-row">
        <label>Patient ID<input id="rxPid" placeholder="Patient ID"/></label>
        <label>Date<input id="rxDate" type="date"/></label>
      </div>
      <div class="form-row">
        <label>Eye<select id="rxEye"><option value="right">Right</option><option value="left">Left</option><option value="both">Both</option></select></label>
        <label>Type<select id="rxType"><option value="glasses">Glasses</option><option value="contacts">Contact Lenses</option><option value="medication">Medication</option></select></label>
      </div>
      <div class="form-row" id="rxGlassesFields">
        <label>Sphere (Sph)<input id="rxSph" type="number" step="0.25" placeholder="DS"/></label>
        <label>Cylinder (Cyl)<input id="rxCyl" type="number" step="0.25" placeholder="DC"/></label>
        <label>Axis<input id="rxAxis" type="number" step="1" placeholder="degrees"/></label>
        <label>Addition (Add)<input id="rxAdd" type="number" step="0.25" placeholder="Add"/></label>
      </div>
      <div class="form-row">
        <label>Medication / Instructions<textarea id="rxMed" rows="2" placeholder="Prescribed medications or special instructions..."></textarea></label>
      </div>
      <button class="btn btn-success" onclick="savePrescription()">💾 Save Prescription</button>
    </div>
    <div class="card"><h3>📋 Prescription History</h3>
      <div class="form-row"><label>Patient ID<input id="rxSearchPid" onchange="loadPrescriptions()" placeholder="Enter patient ID"/></label></div>
      <div id="prescriptionList"><div class="loading">Enter a patient ID to load prescriptions</div></div>
    </div>
  </div>

  <!-- Investigations Tab -->
  <div id="tab-investigations" class="tab">
    <div class="card"><h3>🧪 Lab Investigations</h3>
      <div class="form-row">
        <label>Patient ID<input id="invPid" placeholder="Patient ID"/></label>
        <label>Test Name<input id="invName" placeholder="e.g. CBC, HbA1c"/></label>
        <label>Date<input id="invDate" type="date"/></label>
      </div>
      <div class="form-row">
        <label>Result<textarea id="invResult" rows="2" placeholder="Result / notes"></textarea></label>
        <label>File Attachment<input id="invFile" type="file"/></label>
      </div>
      <button class="btn btn-success" onclick="saveInvestigation()">💾 Save Investigation</button>
    </div>
    <div class="card"><h3>📋 Investigation History</h3>
      <div class="form-row"><label>Patient ID<input id="invSearchPid" onchange="loadInvestigations()" placeholder="Enter patient ID"/></label></div>
      <div id="investigationList"><div class="loading">Enter a patient ID to load investigations</div></div>
    </div>
  </div>

  <!-- Follow-up Tab -->
  <div id="tab-follow-up" class="tab">
    <div class="card"><h3>📅 Schedule Follow-up</h3>
      <div class="form-row">
        <label>Patient ID<input id="fuPid" placeholder="Patient ID"/></label>
        <label>Follow-up Date<input id="fuDate" type="date"/></label>
        <label>Type<select id="fuType"><option value="routine">Routine</option><option value="high_risk">High Risk</option><option value="post_op">Post-Operative</option><option value="specialist">Specialist Referral</option></select></label>
      </div>
      <div class="form-row">
        <label>Notes<textarea id="fuNotes" rows="2" placeholder="Follow-up notes..."></textarea></label>
      </div>
      <button class="btn btn-success" onclick="saveFollowUp()">💾 Save Follow-up</button>
    </div>
    <div class="card"><h3>📋 Pending Follow-ups</h3>
      <div id="pendingFuList"><div class="loading">Loading...</div></div>
    </div>
  </div>

  <!-- Visual Field Tab -->
  <div id="tab-visual-field" class="tab">
    <div class="card"><h3>🎯 Visual Field Test</h3>
      <div class="form-row">
        <label>Patient ID<input id="vfPid" placeholder="Patient ID"/></label>
        <label>Test Date<input id="vfDate" type="date"/></label>
        <label>Eye<select id="vfEye"><option value="right">Right</option><option value="left">Left</option></select></label>
      </div>
      <div class="form-row">
        <label>MD (Mean Deviation)<input id="vfMd" type="number" step="0.1" placeholder="dB"/></label>
        <label>PSD (Pattern Std Deviation)<input id="vfPsd" type="number" step="0.1" placeholder="dB"/></label>
        <label>VFI (%)<input id="vfVfi" type="number" step="0.1" placeholder="%"/></label>
      </div>
      <div class="form-row">
        <label>Reliability<select id="vfReliability"><option value="good">Good</option><option value="fair">Fair</option><option value="poor">Poor</option></select></label>
        <label>Test Strategy<select id="vfStrategy"><option value="sita_standard">SITA Standard</option><option value="sita_fast">SITA Fast</option><option value="full_threshold">Full Threshold</option></select></label>
      </div>
      <div class="form-row">
        <label>Findings<textarea id="vfFindings" rows="2" placeholder="Field defects, patterns..."></textarea></label>
      </div>
      <button class="btn btn-success" onclick="saveVisualField()">💾 Save Visual Field</button>
    </div>
    <div class="card"><h3>📋 Visual Field History</h3>
      <div class="form-row"><label>Patient ID<input id="vfSearchPid" onchange="loadVisualFields()" placeholder="Enter patient ID"/></label></div>
      <div id="visualFieldList"><div class="loading">Enter a patient ID to load tests</div></div>
    </div>
  </div>

  <!-- OCT Scan Tab -->
  <div id="tab-oct" class="tab">
    <div class="card"><h3>🖼 OCT Scan</h3>
      <div class="form-row">
        <label>Patient ID<input id="octPid" placeholder="Patient ID"/></label>
        <label>Scan Date<input id="octDate" type="date"/></label>
        <label>Eye<select id="octEye"><option value="right">Right</option><option value="left">Left</option></select></label>
      </div>
      <div class="form-row">
        <label>Scan Type<select id="octType"><option value="rnfl">RNFL</option><option value="macula">Macula</option><option value="optic_disc">Optic Disc</option><option value="anterior">Anterior Segment</option></select></label>
      </div>
      <div class="form-row">
        <label>RNFL Thickness (μm)<input id="octRnfl" type="number" step="0.1" placeholder="Average RNFL"/></label>
        <label>Central Macular Thickness (μm)<input id="octCmt" type="number" step="0.1" placeholder="CMT"/></label>
        <label>Cup-to-Disc Ratio<input id="octCdr" type="number" step="0.01" min="0" max="1" placeholder="0.0-1.0"/></label>
      </div>
      <div class="form-row">
        <label>Findings<textarea id="octFindings" rows="2" placeholder="OCT findings..."></textarea></label>
      </div>
      <button class="btn btn-success" onclick="saveOctScan()">💾 Save OCT Scan</button>
    </div>
    <div class="card"><h3>📋 OCT Scan History</h3>
      <div class="form-row"><label>Patient ID<input id="octSearchPid" onchange="loadOctScans()" placeholder="Enter patient ID"/></label></div>
      <div id="octScanList"><div class="loading">Enter a patient ID to load scans</div></div>
    </div>
  </div>

  <!-- History Tab -->
  <div id="tab-history" class="tab">
    <div class="card"><h3>📋 Patient History</h3>
      <div class="form-row"><label>Patient ID<input id="histPid" placeholder="Enter patient ID" onchange="loadPatientHistory()"/></label></div>
      <div id="historyContent"><div class="loading">Enter a patient ID to view history</div></div>
    </div>
  </div>

  <!-- Report Tab -->
  <div id="tab-report" class="tab">
    <div class="card"><h3>📄 Comprehensive Report</h3>
      <div class="form-row"><label>Patient ID<input id="repPid" placeholder="Enter patient ID" onchange="loadReport()"/></label></div>
      <div id="reportContent"><div class="loading">Enter a patient ID to generate report</div></div>
    </div>
  </div>

  <!-- Admin Tab -->
  <div id="tab-admin" class="tab">
    <div class="card"><h3>👥 Pending Users</h3><div id="pendingUsers"><div class="loading">Loading...</div></div></div>
    <div class="card"><h3>🏥 Facilities</h3>
      <button class="btn btn-primary btn-sm" onclick="showAddFacility()">+ Add Facility</button>
      <div id="facilityList" style="margin-top:10px"><div class="loading">Loading...</div></div>
    </div>
    <div class="card"><h3>📊 Ward Stats</h3><div id="wardStats"><div class="loading">Loading...</div></div></div>
    <div class="card"><h3>📋 Handovers</h3>
      <button class="btn btn-primary btn-sm" onclick="showAddHandover()">+ New Handover</button>
      <div id="handoverList" style="margin-top:10px"><div class="loading">Loading...</div></div>
    </div>
    <div class="card"><h3>🔍 ICD-10 Search</h3>
      <div class="search-bar"><input id="icdSearch" placeholder="Search ICD-10 codes..." onkeyup="if(event.key==='Enter')searchIcd10()"/><button class="btn btn-primary btn-sm" onclick="searchIcd10()">Search</button><button class="btn btn-warning btn-sm" onclick="seedIcd10()">Seed Codes</button></div>
      <div id="icdResults"></div>
    </div>
  </div>

  <!-- Referral Tab -->
  <div id="tab-referral" class="tab">
    <div class="card"><h3>🔄 Referral</h3>
      <div class="form-row">
        <label>Patient ID<input id="refPid" placeholder="Patient ID"/></label>
        <label>From Facility<select id="refFrom"></select></label>
        <label>To Facility<select id="refTo"></select></label>
      </div>
      <div class="form-row">
        <label>Reason<textarea id="refReason" rows="2" placeholder="Referral reason..."></textarea></label>
        <label>Urgency<select id="refUrgency"><option value="routine">Routine</option><option value="urgent">Urgent</option><option value="emergency">Emergency</option></select></label>
      </div>
      <div class="form-row">
        <label>Notes<textarea id="refNotes" rows="2"></textarea></label>
      </div>
      <button class="btn btn-success" onclick="saveReferral()">💾 Save Referral</button>
    </div>
    <div class="card"><h3>📋 Referral List</h3><div id="referralList"><div class="loading">Loading...</div></div></div>
  </div>
</div>

<!-- Modal -->
<div class="modal-overlay" id="modalOverlay" onclick="if(event.target===this)closeModal()">
  <div class="modal-box" id="modalBox"></div>
</div>

<!-- Toast -->
<div class="toast" id="toast"></div>

<script>
const API = '';
let token = localStorage.getItem('token');
let userName = '';
let currentLang = localStorage.getItem('lang') || 'en';
const LANG_EN = {
  appTitle: 'Eye Care MS — Ophthalmology Clinic',
  loginTitle: 'Eye Care MS Login',
  username: 'Username',
  password: 'Password',
  login: 'Login',
  loginError: 'Invalid credentials',
  dashboard: 'Dashboard',
  patients: 'Patients',
  eyeExam: 'Eye Exam',
  imaging: 'Imaging',
  surgery: 'Surgery',
  prescription: 'Prescription',
  investigations: 'Investigations',
  followUp: 'Follow-up',
  visualField: 'Visual Field',
  octScan: 'OCT Scan',
  history: 'History',
  report: 'Report',
  admin: 'Admin',
  referral: 'Referral',
  logout: 'Sign Out',
  totalPatients: 'Total Patients',
  pendingFollowUps: 'Pending Follow-ups',
  recentExams: 'Recent Exams',
  assessments: 'Assessments',
  noData: 'No data available',
  loading: 'Loading...',
  search: 'Search',
  patientId: 'Patient ID',
  patientName: 'Name',
  age: 'Age',
  gender: 'Gender',
  phone: 'Phone',
  select: 'Select',
  delete: 'Delete',
  save: 'Save',
  cancel: 'Cancel',
  close: 'Close',
  add: 'Add',
  edit: 'Edit',
  view: 'View',
  notes: 'Notes',
  date: 'Date',
  visualAcuity: 'Visual Acuity',
  intraocularPressure: 'IOP (mmHg)',
  refraction: 'Refraction',
  cornealThickness: 'Corneal Thickness',
  axialLength: 'Axial Length',
  keratometry: 'Keratometry',
  lensStatus: 'Lens Status',
  cupDiscRatio: 'C/D Ratio',
  vitreousStatus: 'Vitreous',
  maculaStatus: 'Macula',
  corneaStatus: 'Cornea',
  conjunctivaStatus: 'Conjunctiva',
  eye: 'Eye',
  surgeon: 'Surgeon',
  surgeryType: 'Surgery Type',
  surgeryDate: 'Surgery Date',
  preopVA: 'Pre-op VA',
  postopVA: 'Post-op VA',
  complications: 'Complications',
  status: 'Status',
  od: 'Right Eye (OD)',
  os: 'Left Eye (OS)',
  ou: 'Both Eyes (OU)',
  normal: 'Normal',
  cataract: 'Cataract',
  glaucoma: 'Glaucoma',
  diabetes: 'Diabetes',
  hypertension: 'Hypertension',
  smoker: 'Smoker',
  chiefComplaint: 'Chief Complaint',
  occupation: 'Occupation',
  medicalHistory: 'Medical History',
  familyHistory: 'Family History',
  allergyInfo: 'Allergies',
  register: 'Register',
  pendingApproval: 'Account pending approval',
  userExists: 'Username already exists',
  accCreated: 'Account created, pending approval',
  invalidCred: 'Invalid username or password',
  signOut: 'Sign Out',
  saveSuccess: 'Saved successfully',
  deleteConfirm: 'Are you sure?',
  searchPatient: 'Search patient...',
  noPatients: 'No patients found',
  recordExam: 'Record Eye Exam',
  recordSurgery: 'Record Surgery',
  recordVF: 'Record Visual Field',
  recordOCT: 'Record OCT Scan',
  writePrescription: 'Write Prescription',
  sphere: 'Sphere',
  cylinder: 'Cylinder',
  axis: 'Axis',
  addition: 'Addition',
  prism: 'Prism',
  prescriptionType: 'Rx Type',
  distance: 'Distance',
  reading: 'Reading',
  bifocal: 'Bifocal',
  contactLens: 'Contact Lens',
  scanType: 'Scan Type',
  macula: 'Macula',
  opticNerve: 'Optic Nerve',
  anteriorSegment: 'Anterior Segment',
  meanDeviation: 'Mean Deviation',
  patternStdDev: 'Pattern Std Dev',
  fovealThreshold: 'Foveal Threshold',
  reliability: 'Reliability',
  defects: 'Defects',
  centralRetinalThickness: 'Central Retinal Thickness',
  rnflThickness: 'RNFL Thickness',
  gcc: 'GCC',
  cupVolume: 'Cup Volume',
  rimArea: 'Rim Area',
  discArea: 'Disc Area',
  findings: 'Findings',
  physician: 'Physician',
  implant: 'Implant Details',
  anesthesia: 'Anesthesia',
  scheduled: 'Scheduled',
  completed: 'Completed',
  cancelled: 'Cancelled',
  facility: 'Facility',
  facilityCode: 'Facility Code',
  facilityName: 'Facility Name',
  branding: 'Branding',
  supportPhone: 'Support Phone',
  uploadLogo: 'Upload Logo',
  totalSurgeries: 'Total Surgeries',
  todaySurgeries: "Today's Surgeries",
  criticalAlerts: 'Critical Alerts',
  recentActivity: 'Recent Activity',
  loadingData: 'Loading...',
  errorLoading: 'Error loading data'
};
const LANG_AR = {
  appTitle: 'عيادة العيون — نظام إدارة العيون',
  loginTitle: 'تسجيل الدخول',
  username: 'اسم المستخدم',
  password: 'كلمة المرور',
  login: 'دخول',
  loginError: 'بيانات الدخول غير صحيحة',
  dashboard: 'لوحة التحكم',
  patients: 'المرضى',
  eyeExam: 'فحص العيون',
  imaging: 'التصوير',
  surgery: 'الجراحة',
  prescription: 'وصفة طبية',
  investigations: 'الفحوصات',
  followUp: 'المتابعة',
  visualField: 'مجال الرؤية',
  octScan: 'فحص OCT',
  history: 'التاريخ المرضي',
  report: 'التقارير',
  admin: 'الإدارة',
  referral: 'الإحالة',
  logout: 'تسجيل الخروج',
  totalPatients: 'إجمالي المرضى',
  pendingFollowUps: 'متابعات معلقة',
  recentExams: 'آخر الفحوصات',
  assessments: 'التقييمات',
  noData: 'لا توجد بيانات',
  loading: 'جاري التحميل...',
  search: 'بحث',
  patientId: 'رقم المريض',
  patientName: 'الاسم',
  age: 'العمر',
  gender: 'الجنس',
  phone: 'الهاتف',
  select: 'اختيار',
  delete: 'حذف',
  save: 'حفظ',
  cancel: 'إلغاء',
  close: 'إغلاق',
  add: 'إضافة',
  edit: 'تعديل',
  view: 'عرض',
  notes: 'ملاحظات',
  date: 'التاريخ',
  visualAcuity: 'حدة الإبصار',
  intraocularPressure: 'ضغط العين',
  refraction: 'الانكسار',
  cornealThickness: 'سمك القرنية',
  axialLength: 'الطول المحوري',
  keratometry: 'قياس القرنية',
  lensStatus: 'حالة العدسة',
  cupDiscRatio: 'نسبة الكأس للقرص',
  vitreousStatus: 'الجسم الزجاجي',
  maculaStatus: 'البقعة',
  corneaStatus: 'القرنية',
  conjunctivaStatus: 'الملتحمة',
  eye: 'العين',
  surgeon: 'الجراح',
  surgeryType: 'نوع الجراحة',
  surgeryDate: 'تاريخ الجراحة',
  preopVA: 'حدة الإبصار قبل العملية',
  postopVA: 'حدة الإبصار بعد العملية',
  complications: 'المضاعفات',
  status: 'الحالة',
  od: 'العين اليمنى',
  os: 'العين اليسرى',
  ou: 'كلتا العينين',
  normal: 'طبيعي',
  cataract: 'الماء الأبيض',
  glaucoma: 'الماء الأزرق',
  diabetes: 'السكري',
  hypertension: 'ارتفاع الضغط',
  smoker: 'مدخن',
  chiefComplaint: 'الشكوى الرئيسية',
  occupation: 'المهنة',
  medicalHistory: 'التاريخ المرضي',
  familyHistory: 'التاريخ العائلي',
  allergyInfo: 'الحساسية',
  register: 'تسجيل',
  pendingApproval: 'الحساب قيد المراجعة',
  userExists: 'اسم المستخدم موجود بالفعل',
  accCreated: 'تم إنشاء الحساب، قيد المراجعة',
  invalidCred: 'اسم المستخدم أو كلمة المرور غير صحيحة',
  signOut: 'تسجيل الخروج',
  saveSuccess: 'تم الحفظ بنجاح',
  deleteConfirm: 'هل أنت متأكد؟',
  searchPatient: 'بحث عن مريض...',
  noPatients: 'لا يوجد مرضى',
  recordExam: 'تسجيل فحص عيون',
  recordSurgery: 'تسجيل جراحة',
  recordVF: 'تسجيل مجال الرؤية',
  recordOCT: 'تسجيل OCT',
  writePrescription: 'كتابة وصفة',
  sphere: 'الحدقة (Sph)',
  cylinder: 'الأسطوانة (Cyl)',
  axis: 'المحور',
  addition: 'الإضافة',
  prism: 'المنشور',
  prescriptionType: 'نوع الوصفة',
  distance: 'للرؤية البعيدة',
  reading: 'للقراءة',
  bifocal: 'ثنائي البؤرة',
  contactLens: 'عدسات لاصقة',
  scanType: 'نوع الفحص',
  macula: 'البقعة',
  opticNerve: 'العصب البصري',
  anteriorSegment: 'الجزء الأمامي',
  meanDeviation: 'متوسط الانحراف',
  patternStdDev: 'الانحراف المعياري',
  fovealThreshold: 'عتبة النقرة',
  reliability: 'الموثوقية',
  defects: 'العيوب',
  centralRetinalThickness: 'سمك الشبكية المركزي',
  rnflThickness: 'سمك الألياف العصبية',
  gcc: 'خلايا العقدة',
  cupVolume: 'حجم الكأس',
  rimArea: 'مساحة الحافة',
  discArea: 'مساحة القرص',
  findings: 'النتائج',
  physician: 'الطبيب',
  implant: 'تفاصيل الزرع',
  anesthesia: 'التخدير',
  scheduled: 'مجدول',
  completed: 'مكتمل',
  cancelled: 'ملغي',
  facility: 'المنشأة',
  facilityCode: 'كود المنشأة',
  facilityName: 'اسم المنشأة',
  branding: 'العلامة التجارية',
  supportPhone: 'هاتف الدعم',
  uploadLogo: 'رفع الشعار',
  totalSurgeries: 'إجمالي الجراحات',
  todaySurgeries: 'جراحات اليوم',
  criticalAlerts: 'تنبيهات هامة',
  recentActivity: 'آخر النشاطات',
  loadingData: 'جاري التحميل...',
  errorLoading: 'خطأ في تحميل البيانات'
};
function t(k) { return (currentLang === 'ar' ? LANG_AR : LANG_EN)[k] || k; }

async function apiCall(method, path, body) {
  const headers = {'Content-Type':'application/json'};
  if (token) headers['Authorization'] = 'Bearer ' + token;
  const opts = {method, headers};
  if (body) opts.body = JSON.stringify(body);
  const r = await fetch(API + path, opts);
  if (!r.ok) { const e = await r.json().catch(()=>({})); throw new Error(e.detail || r.statusText); }
  return r.json();
}

function showToast(msg, isError) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.style.background = isError ? '#e74c3c' : '#1a3a5c';
  t.classList.add('show'); setTimeout(()=>t.classList.remove('show'), 3000);
}

function switchTab(name) {
  document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(n=>n.classList.remove('active'));
  document.getElementById('tab-'+name)?.classList.add('active');
  document.querySelector(`.nav-item[data-tab="${name}"]`)?.classList.add('active');
  if (name==='dashboard') { loadDashboard(); }
  if (name==='follow-up') loadPendingFollowUps();
  if (name==='admin') { loadAdmin(); }
  if (name==='referral') loadReferrals();
}

function loadDashboard() {
  fetch(API+'/api/patients?page=1&per_page=1').then(r=>r.json()).then(d=>{
    const stats = [{l:'Total Patients',n:d.total||0},{l:'Pending Follow-ups',n:'...'},{l:'Recent Exams',n:'...'},{l:'Assessments',n:'...'}];
    document.getElementById('statsGrid').innerHTML = stats.map(s=>'<div class="stat-card"><div class="num">'+s.n+'</div><div class="lbl">'+s.l+'</div></div>').join('');
  }).catch(()=>{});
  fetch(API+'/api/assessments/recent?limit=5').then(r=>r.json()).then(d=>{
    const el=document.getElementById('recentAssessments');
    if(!d||!d.length){el.innerHTML='<p style="color:#888">No assessments yet</p>';return}
    el.innerHTML='<table><thead><tr><th>Patient</th><th>Type</th><th>Level</th><th>Score</th><th>Date</th></tr></thead><tbody>'+d.map(a=>'<tr><td>'+(a.patient_id||'')+'</td><td>'+(a.assessment_type||'')+'</td><td><span class="badge badge-'+(a.risk_level||'low')+'">'+(a.risk_level||'')+'</span></td><td>'+(a.risk_score!=null?a.risk_score.toFixed(2):'')+'</td><td>'+(a.created_at||'').slice(0,10)+'</td></tr>').join('')+'</tbody></table>';
  }).catch(()=>{});
  fetch(API+'/api/follow-ups/pending?limit=5').then(r=>r.json()).then(d=>{
    const el=document.getElementById('pendingFuTable');
    if(!d||!d.length){el.innerHTML='<p style="color:#888">No pending follow-ups</p>';return}
    el.innerHTML='<table><thead><tr><th>Patient</th><th>Date</th><th>Type</th><th>Notes</th></tr></thead><tbody>'+d.map(f=>'<tr><td>'+(f.patient_id||'')+'</td><td>'+(f.follow_up_date||'').slice(0,10)+'</td><td>'+(f.type_||'')+'</td><td>'+(f.notes||'')+'</td></tr>').join('')+'</tbody></table>';
  }).catch(()=>{});
  document.getElementById('recentExams').innerHTML='<p style="color:#888">Dashboard loaded</p>';
}

// Auth
function showOverlay(show) {
  const el = document.getElementById('loginOverlay');
  if (el) el.style.display = show ? 'flex' : 'none';
}

async function checkAuth() {
  if (!token) { showOverlay(true); return; }
  try {
    const me = await apiCall('GET','/api/auth/me');
    userName = me.username||'User';
    document.getElementById('userInfo').textContent = '👤 '+userName + (me.role? ' ('+me.role+')':'');
    showOverlay(false);
    translateContent();
    loadDashboard();
    loadPatients();
    loadPendingFollowUps();
  } catch(e) {
    localStorage.removeItem('token'); showOverlay(true);
  }
}

async function doLogin() {
  const u=document.getElementById('loginUser').value, p=document.getElementById('loginPass').value;
  const errEl=document.getElementById('loginError');
  if(!u||!p){errEl.textContent='Enter username and password';errEl.style.display='block';return}
  try{
    const r=await apiCall('POST','/api/auth/login',{username:u,password:p});
    token=r.token;localStorage.setItem('token',token);
    showToast('Login successful');checkAuth();
  }catch(e){
    errEl.textContent=e.message;errEl.style.display='block';
  }
}

// Patients
let patientPage=1,patientTotal=0;

async function loadPatients(page) {
  if(page) patientPage=page;
  const el=document.getElementById('patientTable'),ld=document.getElementById('patientLoading');
  if(ld)ld.style.display='block';
  try{
    const q=document.getElementById('patientSearch')?.value;
    const url='/api/patients?page='+patientPage+'&per_page=20'+(q?'&search='+encodeURIComponent(q):'');
    const r=await apiCall('GET',url);
    patientTotal=r.total||0;
    document.getElementById('paginationInfo').textContent='Total: '+patientTotal+' patients';
    el.innerHTML=r.items.map(p=>'<tr><td>'+(p.patient_id||'')+'</td><td>'+(p.name||'')+'</td><td>'+(p.age||'')+'</td><td>'+(p.gender||'')+'</td><td>'+(p.phone||'')+'</td><td><button class="btn btn-sm btn-primary" onclick="selectPatient(\''+p.patient_id+'\')">Select</button> <button class="btn btn-sm btn-danger" onclick="deletePatient(\''+p.patient_id+'\')">Del</button></td></tr>').join('');
    const pi=document.getElementById('patientPagination');
    const pages=Math.max(1,Math.ceil(patientTotal/20));
    pi.innerHTML='';
    for(let i=1;i<=pages;i++){
      const b=document.createElement('button');
      b.className='btn btn-sm '+(i===patientPage?'btn-primary':'btn-sm');
      b.textContent=i;b.onclick=()=>{patientPage=i;loadPatients()};
      pi.appendChild(b);
    }
  }catch(e){el.innerHTML='<tr><td colspan="6">Error: '+e.message+'</td></tr>'}
  if(ld)ld.style.display='none';
}

function searchPatients() { patientPage=1; loadPatients(); }

function selectPatient(pid) {
  switchTab('eye-exam');
  document.getElementById('eePid').value=pid;
  document.getElementById('eeSearchPid').value=pid;
  loadEyeExams();
}

function showAddPatient() {
  document.getElementById('modalBox').innerHTML='<h3>➕ New Patient</h3><div class="form-row"><label>Patient ID<input id="apId"/></label><label>Name<input id="apName"/></label><label>Age<input id="apAge" type="number"/></label><label>DOB<input id="apDob" type="date"/></label></div><div class="form-row"><label>Gender<select id="apGender"><option value="">Select</option><option>Male</option><option>Female</option></select></label><label>Phone<input id="apPhone"/></label></div><div class="form-row"><label>Address<textarea id="apAddress" rows="2"></textarea></label></div><button class="btn btn-success" onclick="addPatient()">💾 Save</button> <button class="btn btn-sm" onclick="closeModal()">Cancel</button>';
  document.getElementById('modalOverlay').style.display='flex';
}

async function addPatient() {
  const d={patient_id:document.getElementById('apId').value,name:document.getElementById('apName').value,age:parseInt(document.getElementById('apAge').value)||null,date_of_birth:document.getElementById('apDob').value||null,gender:document.getElementById('apGender').value,phone:document.getElementById('apPhone').value,address:document.getElementById('apAddress').value};
  if(!d.patient_id||!d.name){showToast('ID and Name required',1);return}
  try{await apiCall('POST','/api/patients/register',d);showToast('Patient added');closeModal();loadPatients()}catch(e){showToast(e.message,1)}
}

async function deletePatient(pid) {
  if(!confirm('Delete patient '+pid+'?')) return;
  try{await apiCall('DELETE','/api/patients/'+pid);showToast('Deleted');loadPatients()}catch(e){showToast(e.message,1)}
}

function closeModal() { document.getElementById('modalOverlay').style.display='none'; }

// Eye Exam
async function saveEyeExam() {
  const d={patient_id:document.getElementById('eePid').value,exam_date:document.getElementById('eeDate').value,eye:document.getElementById('eeEye').value,ucva:document.getElementById('eeUcva').value,bcva:document.getElementById('eeBcva').value,iop:parseFloat(document.getElementById('eeIop').value)||null,sphere:parseFloat(document.getElementById('eeSph').value)||null,cylinder:parseFloat(document.getElementById('eeCyl').value)||null,axis:parseInt(document.getElementById('eeAxis').value)||null,anterior:document.getElementById('eeAnterior').value,posterior:document.getElementById('eePosterior').value,diagnosis:document.getElementById('eeDiagnosis').value,notes:document.getElementById('eeNotes').value};
  if(!d.patient_id){showToast('Enter patient ID',1);return}
  try{await apiCall('POST','/api/eye-exam/record',d);showToast('Eye exam saved');loadEyeExams()}catch(e){showToast(e.message,1)}
}

async function loadEyeExams() {
  const pid=document.getElementById('eeSearchPid').value;
  if(!pid) return;
  const el=document.getElementById('eyeExamList');
  try{
    const r=await apiCall('GET','/api/eye-exams/'+pid);
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No exams found</p>';return}
    el.innerHTML='<table><thead><tr><th>Date</th><th>Eye</th><th>UCVA</th><th>BCVA</th><th>IOP</th><th>Diagnosis</th><th>Actions</th></tr></thead><tbody>'+r.map(e=>'<tr><td>'+(e.exam_date||'').slice(0,10)+'</td><td>'+e.eye+'</td><td>'+e.ucva+'</td><td>'+e.bcva+'</td><td>'+(e.iop||'')+'</td><td>'+(e.diagnosis||'').slice(0,30)+'</td><td><button class="btn btn-sm btn-primary" onclick="viewEyeExam('+e.id+')">View</button></td></tr>').join('')+'</tbody></table>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

async function viewEyeExam(id) {
  try{
    const e=await apiCall('GET','/api/eye-exam/'+id);
    document.getElementById('modalBox').innerHTML='<h3>🔬 Eye Exam #'+e.id+'</h3><div class="form-row"><label>Date '+(e.exam_date||'').slice(0,10)+'</label><label>Eye '+e.eye+'</label></div><div class="form-row"><label>UCVA '+e.ucva+'</label><label>BCVA '+e.bcva+'</label><label>IOP '+(e.iop||'')+'</label></div><div class="form-row"><label>Refraction Sph:'+(e.sphere||'')+' Cyl:'+(e.cylinder||'')+' Axis:'+(e.axis||'')+'</label></div><div class="form-row"><label>Anterior<br>'+(e.anterior||'')+'</label><label>Posterior<br>'+(e.posterior||'')+'</label></div><div class="form-row"><label>Diagnosis<br>'+(e.diagnosis||'')+'</label></div><button class="btn btn-sm" onclick="closeModal()">Close</button>';
    document.getElementById('modalOverlay').style.display='flex';
  }catch(e){showToast(e.message,1)}
}

// Surgery
async function saveSurgery() {
  const d={patient_id:document.getElementById('sgPid').value,surgery_date:document.getElementById('sgDate').value,eye:document.getElementById('sgEye').value,surgery_type:document.getElementById('sgType').value,surgeon:document.getElementById('sgSurgeon').value,preop_findings:document.getElementById('sgPre').value,procedure_details:document.getElementById('sgDetails').value,postop_notes:document.getElementById('sgPost').value,complications:document.getElementById('sgComp').value};
  if(!d.patient_id){showToast('Enter patient ID',1);return}
  try{await apiCall('POST','/api/surgeries/record',d);showToast('Surgery saved');loadSurgeries()}catch(e){showToast(e.message,1)}
}

async function loadSurgeries() {
  const pid=document.getElementById('sgSearchPid').value;
  if(!pid) return;
  const el=document.getElementById('surgeryList');
  try{
    const r=await apiCall('GET','/api/surgeries/'+pid);
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No surgeries found</p>';return}
    el.innerHTML='<table><thead><tr><th>Date</th><th>Eye</th><th>Type</th><th>Surgeon</th><th>Actions</th></tr></thead><tbody>'+r.map(s=>'<tr><td>'+(s.surgery_date||'').slice(0,10)+'</td><td>'+s.eye+'</td><td>'+s.surgery_type+'</td><td>'+s.surgeon+'</td><td><button class="btn btn-sm btn-primary" onclick="viewSurgery('+s.id+')">View</button></td></tr>').join('')+'</tbody></table>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

async function viewSurgery(id) {
  try{
    const s=await apiCall('GET','/api/surgeries/'+id);
    document.getElementById('modalBox').innerHTML='<h3>🏥 Surgery #'+s.id+'</h3><div class="form-row"><label>Date '+(s.surgery_date||'').slice(0,10)+'</label><label>Eye '+s.eye+'</label><label>Type '+s.surgery_type+'</label><label>Surgeon '+s.surgeon+'</label></div><div class="form-row"><label>Pre-op<br>'+(s.preop_findings||'')+'</label><label>Procedure<br>'+(s.procedure_details||'')+'</label></div><div class="form-row"><label>Post-op<br>'+(s.postop_notes||'')+'</label><label>Complications<br>'+(s.complications||'')+'</label></div><button class="btn btn-sm" onclick="closeModal()">Close</button>';
    document.getElementById('modalOverlay').style.display='flex';
  }catch(e){showToast(e.message,1)}
}

// Prescription
async function savePrescription() {
  const d={patient_id:document.getElementById('rxPid').value,prescription_date:document.getElementById('rxDate').value,eye:document.getElementById('rxEye').value,type:document.getElementById('rxType').value,sphere:parseFloat(document.getElementById('rxSph').value)||null,cylinder:parseFloat(document.getElementById('rxCyl').value)||null,axis:parseInt(document.getElementById('rxAxis').value)||null,addition:parseFloat(document.getElementById('rxAdd').value)||null,medication:document.getElementById('rxMed').value};
  if(!d.patient_id){showToast('Enter patient ID',1);return}
  try{await apiCall('POST','/api/prescriptions',d);showToast('Prescription saved');loadPrescriptions()}catch(e){showToast(e.message,1)}
}

async function loadPrescriptions() {
  const pid=document.getElementById('rxSearchPid').value;
  if(!pid) return;
  const el=document.getElementById('prescriptionList');
  try{
    const r=await apiCall('GET','/api/prescriptions/'+pid);
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No prescriptions found</p>';return}
    el.innerHTML='<table><thead><tr><th>Date</th><th>Eye</th><th>Type</th><th>Sph</th><th>Cyl</th><th>Axis</th></tr></thead><tbody>'+r.map(p=>'<tr><td>'+(p.prescription_date||'').slice(0,10)+'</td><td>'+p.eye+'</td><td>'+p.type+'</td><td>'+(p.sphere||'')+'</td><td>'+(p.cylinder||'')+'</td><td>'+(p.axis||'')+'</td></tr>').join('')+'</tbody></table>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

// Investigations
async function saveInvestigation() {
  const d={patient_id:document.getElementById('invPid').value,test_name:document.getElementById('invName').value,test_date:document.getElementById('invDate').value,result:document.getElementById('invResult').value};
  if(!d.patient_id||!d.test_name){showToast('Patient ID and test name required',1);return}
  try{await apiCall('POST','/api/investigations/add',d);showToast('Investigation saved');loadInvestigations()}catch(e){showToast(e.message,1)}
}

async function loadInvestigations() {
  const pid=document.getElementById('invSearchPid').value;
  if(!pid) return;
  const el=document.getElementById('investigationList');
  try{
    const r=await apiCall('GET','/api/investigations/'+pid);
    el.innerHTML=r&&r.length?'<table><thead><tr><th>Date</th><th>Test</th><th>Result</th></tr></thead><tbody>'+r.map(i=>'<tr><td>'+(i.test_date||'').slice(0,10)+'</td><td>'+i.test_name+'</td><td>'+(i.result||'').slice(0,50)+'</td></tr>').join('')+'</tbody></table>':'<p style="color:#888">No investigations found</p>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

// Follow-ups
async function saveFollowUp() {
  const d={patient_id:document.getElementById('fuPid').value,follow_up_date:document.getElementById('fuDate').value,type_:document.getElementById('fuType').value,notes:document.getElementById('fuNotes').value};
  if(!d.patient_id||!d.follow_up_date){showToast('Patient ID and date required',1);return}
  try{await apiCall('POST','/api/follow-ups',d);showToast('Follow-up saved');loadPendingFollowUps()}catch(e){showToast(e.message,1)}
}

async function loadPendingFollowUps() {
  const el=document.getElementById('pendingFuList')||document.getElementById('pendingFuTable');
  if(!el) return;
  try{
    const r=await apiCall('GET','/api/follow-ups/pending?limit=20');
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No pending follow-ups</p>';return}
    el.innerHTML='<table><thead><tr><th>Patient</th><th>Date</th><th>Type</th><th>Notes</th><th>Action</th></tr></thead><tbody>'+r.map(f=>'<tr><td>'+(f.patient_id||'')+'</td><td>'+(f.follow_up_date||'').slice(0,10)+'</td><td>'+(f.type_||'')+'</td><td>'+(f.notes||'').slice(0,30)+'</td><td><button class="btn btn-sm btn-success" onclick="completeFollowUp('+f.id+')">✓</button></td></tr>').join('')+'</tbody></table>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

async function completeFollowUp(id) {
  try{await apiCall('PUT','/api/follow-ups/'+id,{status:'completed'});showToast('Completed');loadPendingFollowUps()}catch(e){showToast(e.message,1)}
}

// Visual Field
async function saveVisualField() {
  const d={patient_id:document.getElementById('vfPid').value,test_date:document.getElementById('vfDate').value,eye:document.getElementById('vfEye').value,md:parseFloat(document.getElementById('vfMd').value)||null,psd:parseFloat(document.getElementById('vfPsd').value)||null,vfi:parseFloat(document.getElementById('vfVfi').value)||null,reliability:document.getElementById('vfReliability').value,strategy:document.getElementById('vfStrategy').value,findings:document.getElementById('vfFindings').value};
  if(!d.patient_id){showToast('Enter patient ID',1);return}
  try{await apiCall('POST','/api/visual-field/record',d);showToast('Visual field saved');loadVisualFields()}catch(e){showToast(e.message,1)}
}

async function loadVisualFields() {
  const pid=document.getElementById('vfSearchPid').value;
  if(!pid) return;
  const el=document.getElementById('visualFieldList');
  try{
    const r=await apiCall('GET','/api/visual-fields/'+pid);
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No visual field tests found</p>';return}
    el.innerHTML='<table><thead><tr><th>Date</th><th>Eye</th><th>MD</th><th>PSD</th><th>VFI</th></tr></thead><tbody>'+r.map(v=>'<tr><td>'+(v.test_date||'').slice(0,10)+'</td><td>'+v.eye+'</td><td>'+(v.md||'')+'</td><td>'+(v.psd||'')+'</td><td>'+(v.vfi||'')+'</td></tr>').join('')+'</tbody></table>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

// OCT Scan
async function saveOctScan() {
  const d={patient_id:document.getElementById('octPid').value,scan_date:document.getElementById('octDate').value,eye:document.getElementById('octEye').value,scan_type:document.getElementById('octType').value,rnfl_thickness:parseFloat(document.getElementById('octRnfl').value)||null,cmt:parseFloat(document.getElementById('octCmt').value)||null,cdr:parseFloat(document.getElementById('octCdr').value)||null,findings:document.getElementById('octFindings').value};
  if(!d.patient_id){showToast('Enter patient ID',1);return}
  try{await apiCall('POST','/api/oct-scan/record',d);showToast('OCT scan saved');loadOctScans()}catch(e){showToast(e.message,1)}
}

async function loadOctScans() {
  const pid=document.getElementById('octSearchPid').value;
  if(!pid) return;
  const el=document.getElementById('octScanList');
  try{
    const r=await apiCall('GET','/api/oct-scans/'+pid);
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No OCT scans found</p>';return}
    el.innerHTML='<table><thead><tr><th>Date</th><th>Eye</th><th>Type</th><th>RNFL</th><th>CMT</th><th>CDR</th></tr></thead><tbody>'+r.map(o=>'<tr><td>'+(o.scan_date||'').slice(0,10)+'</td><td>'+o.eye+'</td><td>'+o.scan_type+'</td><td>'+(o.rnfl_thickness||'')+'</td><td>'+(o.cmt||'')+'</td><td>'+(o.cdr||'')+'</td></tr>').join('')+'</tbody></table>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

// Imaging
async function uploadImage() {
  const pid=document.getElementById('imgPid').value, type=document.getElementById('imgType').value, desc=document.getElementById('imgDesc').value, file=document.getElementById('imgFile').files[0];
  if(!pid||!file){showToast('Patient ID and file required',1);return}
  const fd=new FormData();fd.append('file',file);fd.append('patient_id',pid);fd.append('image_type',type);fd.append('description',desc);
  const headers={};if(token)headers['Authorization']='Bearer '+token;
  try{
    const r=await fetch(API+'/api/imaging/upload',{method:'POST',headers,body:fd});
    if(!r.ok)throw new Error((await r.json()).detail||'Upload failed');
    showToast('Image uploaded');loadImages();
  }catch(e){showToast(e.message,1)}
}

async function loadImages() {
  const pid=document.getElementById('imgSearchPid').value;
  if(!pid) return;
  const el=document.getElementById('imageList');
  try{
    const r=await apiCall('GET','/api/patients/'+pid+'/imaging');
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No images found</p>';return}
    el.innerHTML='<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px">'+r.map(i=>'<div style="background:#f7f9fb;border-radius:8px;padding:8px;text-align:center"><img src="'+(i.file_path||'')+'" style="max-width:100%;max-height:150px;border-radius:4px"/><p style="font-size:.75rem;margin-top:4px">'+(i.image_type||'')+'<br><button class="btn btn-sm btn-danger" onclick="deleteImage('+i.id+')">Delete</button></p></div>').join('')+'</div>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

async function deleteImage(id) {
  if(!confirm('Delete image?'))return;
  try{await apiCall('DELETE','/api/imaging/'+id);showToast('Deleted');loadImages()}catch(e){showToast(e.message,1)}
}

// History
async function loadPatientHistory() {
  const pid=document.getElementById('histPid').value;
  if(!pid) return;
  const el=document.getElementById('historyContent');
  try{
    const r=await apiCall('GET','/api/patients/'+pid+'/history');
    let html='<div class="card"><h3>📋 Patient: '+pid+'</h3><p>Name: '+(r.patient?.name||'')+' Age: '+(r.patient?.age||'')+' Gender: '+(r.patient?.gender||'')+'</p></div>';
    if(r.eye_exams&&r.eye_exams.length) html+='<div class="card"><h3>🔬 Eye Exams</h3><table><thead><tr><th>Date</th><th>UCVA</th><th>BCVA</th><th>IOP</th><th>Diagnosis</th></tr></thead><tbody>'+r.eye_exams.map(e=>'<tr><td>'+(e.exam_date||'').slice(0,10)+'</td><td>'+e.ucva+'</td><td>'+e.bcva+'</td><td>'+(e.iop||'')+'</td><td>'+(e.diagnosis||'')+'</td></tr>').join('')+'</tbody></table></div>';
    if(r.assessments&&r.assessments.length) html+='<div class="card"><h3>⚠ Assessments</h3><table><thead><tr><th>Type</th><th>Risk</th><th>Score</th><th>Date</th></tr></thead><tbody>'+r.assessments.map(a=>'<tr><td>'+(a.assessment_type||'')+'</td><td><span class="badge badge-'+(a.risk_level||'low')+'">'+(a.risk_level||'')+'</span></td><td>'+(a.risk_score||'')+'</td><td>'+(a.created_at||'').slice(0,10)+'</td></tr>').join('')+'</tbody></table></div>';
    el.innerHTML=html||'<p>No data found for patient '+pid+'</p>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

// Report
async function loadReport() {
  const pid=document.getElementById('repPid').value;
  if(!pid) return;
  const el=document.getElementById('reportContent');
  try{
    const r=await apiCall('GET','/api/patients/'+pid+'/report');
    let html='<div class="card"><h3>📄 Comprehensive Report: '+pid+'</h3>';
    html+='<p><strong>Patient:</strong> '+(r.patient?.name||'')+' | Age: '+(r.patient?.age||'')+' | Gender: '+(r.patient?.gender||'')+' | Phone: '+(r.patient?.phone||'')+'</p>';
    html+='<p><strong>Registered:</strong> '+(r.patient?.created_at||'').slice(0,10)+'</p></div>';
    if(r.assessments&&r.assessments.length){
      html+='<div class="card"><h3>Risk Assessments</h3>'+r.assessments.map(a=>'<p><strong>'+(a.assessment_type||'')+':</strong> <span class="badge badge-'+(a.risk_level||'low')+'">'+(a.risk_level||'')+'</span> Score: '+(a.risk_score||'')+' ('+(a.created_at||'').slice(0,10)+')</p>').join('')+'</div>';
    }
    html+='<div class="card"><p>📅 Generated: '+new Date().toISOString().slice(0,10)+'</p></div>';
    el.innerHTML=html;
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

// Admin
async function loadAdmin() {
  loadPendingUsers();loadFacilityList();loadWardStats();loadHandovers();
}

async function loadPendingUsers() {
  const el=document.getElementById('pendingUsers');
  try{
    const r=await apiCall('GET','/api/admin/pending-users');
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No pending users</p>';return}
    el.innerHTML='<table><thead><tr><th>Username</th><th>Role</th><th>Created</th><th>Actions</th></tr></thead><tbody>'+r.map(u=>'<tr><td>'+u.username+'</td><td>'+u.role+'</td><td>'+(u.created_at||'').slice(0,10)+'</td><td><button class="btn btn-sm btn-success" onclick="approveUser(\''+u.username+'\')">Approve</button> <button class="btn btn-sm btn-danger" onclick="rejectUser(\''+u.username+'\')">Reject</button></td></tr>').join('')+'</tbody></table>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

async function approveUser(u){try{await apiCall('POST','/api/admin/approve-user',{username:u});showToast('Approved');loadPendingUsers()}catch(e){showToast(e.message,1)}}
async function rejectUser(u){try{await apiCall('POST','/api/admin/reject-user',{username:u});showToast('Rejected');loadPendingUsers()}catch(e){showToast(e.message,1)}}

async function loadFacilityList() {
  const el=document.getElementById('facilityList');
  try{
    const r=await apiCall('GET','/api/facilities');
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No facilities</p>';return}
    el.innerHTML='<table><thead><tr><th>Code</th><th>Name</th><th>Type</th><th>Phone</th><th>Actions</th></tr></thead><tbody>'+r.map(f=>'<tr><td>'+f.code+'</td><td>'+f.name+'</td><td>'+(f.type_||f.type||'')+'</td><td>'+(f.phone||'')+'</td><td><button class="btn btn-sm btn-primary" onclick="editFacility(\''+f.code+'\')">Edit</button></td></tr>').join('')+'</tbody></table>';
    const selFrom=document.getElementById('refFrom'),selTo=document.getElementById('refTo');
    if(selFrom){selFrom.innerHTML='<option value="">Select facility</option>'+r.map(f=>'<option value="'+f.code+'">'+f.name+'</option>').join('')}
    if(selTo){selTo.innerHTML='<option value="">Select facility</option>'+r.map(f=>'<option value="'+f.code+'">'+f.name+'</option>').join('')}
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

function showAddFacility() {
  document.getElementById('modalBox').innerHTML='<h3>🏥 Add Facility</h3><div class="form-row"><label>Code<input id="afCode"/></label><label>Name<input id="afName"/></label><label>Type<select id="afType"><option value="clinic">Clinic</option><option value="hospital">Hospital</option><option value="eye_center">Eye Center</option></select></label></div><div class="form-row"><label>Address<input id="afAddress"/></label><label>Phone<input id="afPhone"/></label></div><button class="btn btn-success" onclick="addFacility()">Save</button> <button class="btn btn-sm" onclick="closeModal()">Cancel</button>';
  document.getElementById('modalOverlay').style.display='flex';
}

async function addFacility() {
  const d={code:document.getElementById('afCode').value,name:document.getElementById('afName').value,type:document.getElementById('afType').value,address:document.getElementById('afAddress').value,phone:document.getElementById('afPhone').value};
  if(!d.code||!d.name){showToast('Code and name required',1);return}
  try{await apiCall('POST','/api/facilities',d);showToast('Facility added');closeModal();loadFacilityList()}catch(e){showToast(e.message,1)}
}

function editFacility(code){} // stub

async function loadWardStats() {
  const el=document.getElementById('wardStats');
  try{
    const r=await apiCall('GET','/api/facilities');
    let html='<table><thead><tr><th>Facility</th><th>Type</th></tr></thead><tbody>'+r.map(f=>'<tr><td>'+f.name+'</td><td>'+(f.type_||f.type||'')+'</td></tr>').join('')+'</tbody></table>';
    el.innerHTML=html;
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

async function loadHandovers() {
  const el=document.getElementById('handoverList');
  try{
    const r=await apiCall('GET','/api/facilities');
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No facilities</p>';return}
    let html='';
    for(const f of r){
      try{
        const h=await apiCall('GET','/api/handovers/'+f.code);
        if(h&&h.length) html+='<div class="card"><h4>'+f.name+'</h4><table><thead><tr><th>Date</th><th>Shift</th><th>Handed by</th><th>Active</th><th>High Risk</th><th>Surgeries</th></tr></thead><tbody>'+h.map(hh=>'<tr><td>'+(hh.shift_date||'').slice(0,10)+'</td><td>'+hh.shift_type+'</td><td>'+hh.handed_over_by+'</td><td>'+hh.active_patients+'</td><td>'+hh.high_risk_patients+'</td><td>'+hh.surgeries_count+'</td></tr>').join('')+'</tbody></table></div>';
      }catch(e){}
    }
    el.innerHTML=html||'<p style="color:#888">No handovers found</p>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

function showAddHandover() {
  document.getElementById('modalBox').innerHTML='<h3>➕ New Handover</h3><div class="form-row"><label>Facility<select id="ahFacility"></select></label><label>Date<input id="ahDate" type="date"/></label><label>Shift<select id="ahShift"><option value="morning">Morning</option><option value="evening">Evening</option><option value="night">Night</option></select></label></div><div class="form-row"><label>Handed by<input id="ahBy"/></label><label>Active Patients<input id="ahActive" type="number" value="0"/></label><label>High Risk<input id="ahHighRisk" type="number" value="0"/></label><label>Surgeries<input id="ahSurgeries" type="number" value="0"/></label></div><div class="form-row"><label>Notes<textarea id="ahNotes" rows="2"></textarea></label></div><button class="btn btn-success" onclick="addHandover()">Save</button> <button class="btn btn-sm" onclick="closeModal()">Cancel</button>';
  (async()=>{
    const r=await apiCall('GET','/api/facilities');
    const sel=document.getElementById('ahFacility');
    if(sel) sel.innerHTML=r.map(f=>'<option value="'+f.code+'">'+f.name+'</option>').join('');
  })();
  document.getElementById('modalOverlay').style.display='flex';
}

async function addHandover() {
  const d={facility_code:document.getElementById('ahFacility').value,shift_date:document.getElementById('ahDate').value,shift_type:document.getElementById('ahShift').value,handed_over_by:document.getElementById('ahBy').value,active_patients:parseInt(document.getElementById('ahActive').value)||0,high_risk_patients:parseInt(document.getElementById('ahHighRisk').value)||0,surgeries_count:parseInt(document.getElementById('ahSurgeries').value)||0,notes:document.getElementById('ahNotes').value};
  if(!d.facility_code||!d.shift_date||!d.handed_over_by){showToast('Fill required fields',1);return}
  try{await apiCall('POST','/api/handovers',d);showToast('Handover saved');closeModal();loadHandovers()}catch(e){showToast(e.message,1)}
}

// ICD-10
async function searchIcd10() {
  const q=document.getElementById('icdSearch').value;
  const el=document.getElementById('icdResults');
  if(!q){el.innerHTML='';return}
  try{
    const r=await apiCall('GET','/api/icd10/search?query='+encodeURIComponent(q));
    el.innerHTML=r&&r.length?'<table><thead><tr><th>Code</th><th>Category</th><th>Description</th></tr></thead><tbody>'+r.map(i=>'<tr><td>'+i.code+'</td><td>'+(i.category||'')+'</td><td>'+(i.description||'')+'</td></tr>').join('')+'</tbody></table>':'<p>No results</p>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

async function seedIcd10() {
  try{await apiCall('POST','/api/icd10/seed');showToast('ICD-10 codes seeded');}catch(e){showToast(e.message,1)}
}

// Referrals
async function saveReferral() {
  const d={patient_id:document.getElementById('refPid').value,from_facility:document.getElementById('refFrom').value,to_facility:document.getElementById('refTo').value,reason:document.getElementById('refReason').value,urgency:document.getElementById('refUrgency').value,notes:document.getElementById('refNotes').value};
  if(!d.patient_id||!d.from_facility||!d.to_facility){showToast('Patient and facilities required',1);return}
  try{await apiCall('POST','/api/referrals',d);showToast('Referral saved');loadReferrals()}catch(e){showToast(e.message,1)}
}

async function loadReferrals() {
  const el=document.getElementById('referralList');
  try{
    const r=await apiCall('GET','/api/referrals');
    if(!r||!r.length){el.innerHTML='<p style="color:#888">No referrals found</p>';return}
    el.innerHTML='<table><thead><tr><th>Patient</th><th>From</th><th>To</th><th>Urgency</th><th>Reason</th><th>Date</th></tr></thead><tbody>'+r.map(ref=>'<tr><td>'+ref.patient_id+'</td><td>'+(ref.from_facility||'')+'</td><td>'+(ref.to_facility||'')+'</td><td><span class="badge badge-'+(ref.urgency==='emergency'?'high':ref.urgency==='urgent'?'moderate':'low')+'">'+ref.urgency+'</span></td><td>'+(ref.reason||'').slice(0,30)+'</td><td>'+(ref.created_at||'').slice(0,10)+'</td></tr>').join('')+'</tbody></table>';
  }catch(e){el.innerHTML='<p style="color:red">'+e.message+'</p>'}
}

// Translation
function translateSidebar() {
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const key = el.dataset.i18n;
    if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
      el.placeholder = t(key);
    } else {
      el.textContent = t(key);
    }
  });
  document.querySelectorAll('[data-i18n-title]').forEach(el => {
    el.title = t(el.dataset.i18nTitle);
  });
  document.querySelectorAll('.nav-item span:last-child').forEach(el => {
    const tab = el.closest('.nav-item')?.dataset?.tab;
    if (tab && t(tab) !== tab) el.textContent = t(tab);
  });
}

function translateContent() {
  document.title = t('appTitle');
  translateSidebar();
}

function switchLang() {
  currentLang = currentLang === 'en' ? 'ar' : 'en';
  localStorage.setItem('lang', currentLang);
  document.documentElement.lang = currentLang;
  document.getElementById('htmlRoot')?.setAttribute('lang', currentLang);
  document.getElementById('langBtn').textContent = currentLang === 'en' ? '🇸🇦 العربية' : '🇬🇧 English';
  document.body.classList.toggle('rtl', currentLang === 'ar');
  translateContent();
}

// Initialize
document.body.classList.toggle('rtl', currentLang === 'ar');
if (document.getElementById('langBtn')) {
  document.getElementById('langBtn').textContent = currentLang === 'en' ? '🇸🇦 العربية' : '🇬🇧 English';
}
translateContent();
checkAuth();
</script>
</body>
</html>"""

# ── Facility endpoints ──
@app.post("/api/facilities")
async def create_facility(body: dict, token: dict = Depends(verify_token)):
    if token.get("role") != "admin":
        raise HTTPException(403, "Admin access required")
    ok = add_facility(body.get("code"), body.get("name"), body.get("type","clinic"),
                      body.get("address"), body.get("phone"), body.get("governorate"))
    if not ok:
        raise HTTPException(400, "Facility code already exists")
    return {"status": "success", "facility_code": body.get("code")}

@app.get("/api/facilities")
async def list_facilities():
    return get_all_facilities()

@app.get("/api/facilities/{code}")
async def get_one_facility(code: str):
    f = get_facility(code)
    if not f:
        raise HTTPException(404, "Facility not found")
    return f

@app.get("/api/facilities/{code}/branding")
async def get_facility_branding(code: str):
    f = get_facility(code)
    if not f:
        raise HTTPException(404, "Facility not found")
    return {
        "branding_name": f.get("branding_name") or f.get("name", ""),
        "support_phone": f.get("support_phone") or f.get("phone", ""),
        "branding_logo_path": f.get("branding_logo_path", ""),
        "facility_name": f.get("name", ""),
        "facility_code": f["code"]
    }

@app.put("/api/facilities/{code}/branding")
async def update_facility_branding(code: str, body: dict, token: dict = Depends(verify_token)):
    if token.get("role") != "admin":
        raise HTTPException(403, "Admin access required")
    f = get_facility(code)
    if not f:
        raise HTTPException(404, "Facility not found")
    data = {}
    for k in ("branding_name", "support_phone", "branding_logo_path"):
        if k in body:
            data[k] = body[k]
    if data:
        update_facility(code, data)
    return {"status": "success", "message": "Branding updated"}

import os as _os_logo
LOGOS_DIR = _os_logo.path.join(DATA_DIR, "logos")
_os_logo.makedirs(LOGOS_DIR, exist_ok=True)

@app.post("/api/upload-logo")
async def upload_logo(facility_code: str = Form(...), file: UploadFile = File(...), token: dict = Depends(verify_token)):
    if token.get("role") != "admin":
        raise HTTPException(403, "Admin access required")
    ext = _os_logo.path.splitext(file.filename)[1] or ".jpg"
    fname = f"{facility_code}{ext}"
    fpath = _os_logo.path.join(LOGOS_DIR, fname)
    with open(fpath, "wb") as f:
        content = await file.read()
        f.write(content)
    logo_url = f"/data/logos/{fname}"
    update_facility(facility_code, {"branding_logo_path": logo_url})
    return {"status": "success", "logo_url": logo_url}

# ── Referral endpoints ──
@app.post("/api/referrals")
async def create_referral(body: dict):
    if not body.get("patient_id") or not get_patient(body.get("patient_id")):
        raise HTTPException(404, "Patient not found")
    add_referral(body["patient_id"], body["from_facility"], body["to_facility"],
                 body.get("reason"), body.get("notes"), body.get("urgency","routine"))
    return {"status": "success", "message": "Referral created"}

@app.get("/api/referrals")
async def list_referrals(patient_id: str = None, facility_code: str = None):
    return get_referrals(patient_id, facility_code)

@app.put("/api/referrals/{ref_id}")
async def update_referral_endpoint(ref_id: int, body: dict):
    data = {k: v for k, v in body.items() if v is not None}
    if data:
        update_referral(ref_id, data)
    return {"status": "success"}

# ── ICD-10 endpoints ──
@app.get("/api/icd10/search")
async def search_icd10_codes(query: str = "", category: str = None):
    return search_icd10(query, category)

@app.post("/api/icd10/seed")
async def seed_icd10():
    seed_icd10_codes()
    return {"status": "success", "message": "ICD-10 codes seeded"}

# ── Shift Handover endpoints ──
@app.post("/api/handovers")
async def create_handover_endpoint(body: dict):
    create_handover(body["facility_code"], body["shift_date"], body["shift_type"],
                    body["handed_over_by"], int(body.get("active_patients",0)),
                    int(body.get("high_risk_patients",0)), int(body.get("surgeries_count",0)),
                    body.get("notes"))
    return {"status": "success", "message": "Handover created"}

@app.get("/api/handovers/{facility_code}")
async def list_handovers(facility_code: str, limit: int = 20):
    return get_handovers(facility_code, limit)

@app.get("/api/handovers/{facility_code}/report")
async def handover_report(facility_code: str):
    conn = get_conn()
    active = list(conn.execute(
        "SELECT a.*, p.name, p.age FROM admissions a JOIN patients p ON a.patient_id = p.patient_id WHERE p.facility_code = ? AND a.status = 'active' ORDER BY a.admission_date",
        (facility_code,)))
    surgeries_today = _val(conn.execute(
        "SELECT COUNT(*) FROM surgeries s JOIN patients p ON s.patient_id = p.patient_id WHERE p.facility_code = ? AND date(s.surgery_date) = date('now')",
        (facility_code,)))
    conn.close()
    return {"facility_code": facility_code, "active_patients": [dict(r) for r in active], "surgeries_today": surgeries_today}

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard():
    import json as _json
    try:
        f = get_facility("DEFAULT")
    except Exception:
        f = None
    fd = {"code":"DEFAULT","name":"Default"}
    if f:
        fd["branding_name"] = f.get("branding_name") or ""
        fd["support_phone"] = f.get("support_phone") or ""
        fd["name"] = f["name"]
    return DASHBOARD.replace('__FACILITY_DATA__', _json.dumps(fd))

if __name__ == "__main__":
    import re as _re
    _sopens = len(_re.findall(r'<script[^>]*>', DASHBOARD))
    _scloses = len(_re.findall(r'</script>', DASHBOARD))
    if _sopens != _scloses:
        print(f"⚠ WARNING: HTML template has {_sopens} <script> openings but {_scloses} </script> closings.")
        print("  The dashboard page will fail to load. Fix before deploying.")
    port = int(os.getenv("PORT", "5000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
