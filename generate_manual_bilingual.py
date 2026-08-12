#!/usr/bin/env python3
"""Generate a single bilingual (English + Arabic) user manual PDF for Eye Care MS."""

import os
from fpdf import FPDF
from bidi.algorithm import get_display
from arabic_reshaper import ArabicReshaper

AR_CONFIG = {
    'support_ligatures': False,
    'use_unshaped_instead_of_isolated': False,
}
_RESHAPER = ArabicReshaper(AR_CONFIG)

FONT_AR = "/usr/share/fonts/paktype-naskh-basic-fonts/PakTypeNaskhBasic.ttf"
FONT_AR_B = "/usr/share/fonts/paktype-naskh-basic-fonts/PakTypeNaskhBasic.ttf"
FONT_EN = "/usr/share/fonts/google-droid-sans-fonts/DroidSans.ttf"
FONT_EN_B = "/usr/share/fonts/google-droid-sans-fonts/DroidSans-Bold.ttf"

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "manual_pdf")
os.makedirs(OUT_DIR, exist_ok=True)

BLUE = (25, 60, 120)


class BilingualManual(FPDF):
    def __init__(self):
        super().__init__()
        self.add_font("En", "", FONT_EN)
        self.add_font("En", "B", FONT_EN_B)
        self.add_font("Ar", "", FONT_AR)
        self.add_font("Ar", "B", FONT_AR_B)
        self.set_auto_page_break(auto=True, margin=20)
        self.mode = "en"

    def _t(self, text):
        text = str(text)
        if self.mode == "ar":
            return get_display(_RESHAPER.reshape(text))
        return text

    def cell(self, w=0, h=0, text="", **kwargs):
        super().cell(w, h, self._t(text), **kwargs)

    def multi_cell(self, w, h, text="", **kwargs):
        super().multi_cell(w, h, self._t(text), **kwargs)

    def header(self):
        if self.page_no() > 1:
            if self.mode == "ar":
                head = "عيادة العيون — نظام إدارة العيون  |  دليل المستخدم"
                fname = "Ar"
            else:
                head = "Eye Care MS — Ophthalmology Clinic  |  User Manual"
                fname = "En"
            self.set_font(fname, "", 7)
            self.set_text_color(120, 120, 120)
            self.cell(0, 8, head, align="C")
            self.ln(4)
            self.set_draw_color(200, 200, 200)
            self.line(10, self.get_y(), 200, self.get_y())
            self.ln(4)

    def footer(self):
        fname = "Ar" if self.mode == "ar" else "En"
        lbl = "الصفحة" if self.mode == "ar" else "Page"
        self.set_y(-15)
        self.set_font(fname, "", 7)
        self.set_text_color(120, 120, 120)
        self.cell(0, 10, f"{lbl} {self.page_no()}", align="C")

    def fname(self):
        return "Ar" if self.mode == "ar" else "En"

    def cover(self, title1, title2, label):
        self.add_page()
        self.ln(46)
        self.set_font(self.fname(), "B", 26)
        self.set_text_color(*BLUE)
        self.cell(0, 15, title1, align="C", new_x="LMARGIN", new_y="NEXT")
        self.cell(0, 15, title2, align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(8)
        self.set_font(self.fname(), "", 14)
        self.set_text_color(80, 80, 80)
        self.cell(0, 10, label, align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(20)
        self.set_font(self.fname(), "", 11)
        self.set_text_color(120, 120, 120)
        author = "إعداد: كريم عبد العزيز" if self.mode == "ar" else "Created by Karim Abdelaziz"
        support = "الدعم الفني: 00201029927276" if self.mode == "ar" else "Support: 00201029927276"
        version = "الإصدار 1.0.0" if self.mode == "ar" else "Version 1.0.0"
        self.cell(0, 8, author, align="C", new_x="LMARGIN", new_y="NEXT")
        self.cell(0, 8, support, align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(10)
        self.set_font(self.fname(), "", 9)
        self.cell(0, 8, version, align="C", new_x="LMARGIN", new_y="NEXT")

    def toc(self, entries):
        self.add_page()
        self.set_font(self.fname(), "B", 18)
        self.set_text_color(*BLUE)
        label = "المحتويات" if self.mode == "ar" else "Table of Contents"
        self.cell(0, 14, label, new_x="LMARGIN", new_y="NEXT")
        self.ln(4)
        for num, title in entries:
            sub = num.startswith(" ")
            self.set_font(self.fname(), "" if sub else "B", 10)
            self.set_text_color(30, 30, 30)
            indent = 15 if sub else 0
            self.set_x(12 + indent)
            self.cell(0, 7, f"{num.strip()}   {title}", new_x="LMARGIN", new_y="NEXT")

    def chapter(self, num, title):
        self.add_page()
        self.set_font(self.fname(), "B", 16)
        self.set_text_color(*BLUE)
        self.cell(0, 12, f"{num}. {title}", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*BLUE)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(6)

    def section(self, title):
        self.set_font(self.fname(), "B", 12)
        self.set_text_color(50, 50, 50)
        self.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def body(self, text):
        self.set_font(self.fname(), "", 10)
        self.set_text_color(30, 30, 30)
        h = 7 if self.mode == "ar" else 6
        self.multi_cell(0, h, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def bullet(self, text):
        self.set_font(self.fname(), "", 10)
        self.set_text_color(30, 30, 30)
        h = 7 if self.mode == "ar" else 6
        mark = "-  " if self.mode == "ar" else " * "
        self.multi_cell(0, h, mark + text, new_x="LMARGIN", new_y="NEXT")

    def step(self, num, text):
        fname = self.fname()
        step_lbl = f"الخطوة {num}:" if self.mode == "ar" else f"Step {num}:"
        self.set_font(fname, "B", 10)
        self.set_text_color(*BLUE)
        self.cell(0, 6, step_lbl, new_x="LMARGIN", new_y="NEXT")
        self.set_font(fname, "", 10)
        self.set_text_color(30, 30, 30)
        h = 7 if self.mode == "ar" else 6
        self.multi_cell(0, h, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def note(self, text):
        fname = self.fname()
        self.set_fill_color(240, 245, 255)
        self.set_draw_color(*BLUE)
        y = self.get_y()
        self.rect(12, y, 186, 18)
        self.set_xy(14, y + 1)
        self.set_font(fname, "B", 9)
        self.set_text_color(*BLUE)
        note_lbl = "ملاحظة:" if self.mode == "ar" else "NOTE:"
        self.cell(0, 6, note_lbl)
        self.set_xy(14, y + 7)
        self.set_font(fname, "", 9)
        self.set_text_color(50, 50, 50)
        h = 6 if self.mode == "ar" else 5
        self.multi_cell(182, h, text)
        self.ln(20)


def render(pdf, blocks):
    for b in blocks:
        kind = b[0]
        if kind == "section":
            pdf.section(b[1])
        elif kind == "body":
            pdf.body(b[1])
        elif kind == "bullets":
            for item in b[1]:
                pdf.bullet(item)
        elif kind == "steps":
            for i, s in enumerate(b[1], 1):
                pdf.step(i, s)
        elif kind == "note":
            pdf.note(b[1])


# ─────────────────────────── ENGLISH CONTENT ───────────────────────────
EN_APP_TITLE = "Eye Care MS"
EN_APP_SUB = "Ophthalmology Clinic Management System"
EN_COVER_LABEL = "User Manual"

EN_TOC = [
    ("1", "Introduction"),
    ("2", "Getting Started"),
    ("  2.1", "System Requirements"),
    ("  2.2", "How to Start the Application"),
    ("3", "Login & Language Settings"),
    ("  3.1", "Default Login Credentials"),
    ("  3.2", "Facility Code"),
    ("  3.3", "Switching Between English and Arabic"),
    ("  3.4", "Password Visibility Toggle"),
    ("  3.5", "New User Registration"),
    ("4", "Dashboard Overview"),
    ("5", "Patient Management"),
    ("  5.1", "Adding a New Patient"),
    ("  5.2", "Searching for Patients"),
    ("  5.3", "Patient Profile"),
    ("6", "Eye Examination"),
    ("  6.1", "Recording an Eye Exam"),
    ("  6.2", "Visual Acuity & Refraction"),
    ("  6.3", "IOP, Cornea & Biometry"),
    ("  6.4", "Optic Nerve, Lens & Posterior Segment"),
    ("7", "OCT Scans"),
    ("8", "Visual Field Testing"),
    ("9", "Imaging & AI Analysis"),
    ("  9.1", "Uploading Images & AI Analysis"),
    ("  9.2", "OCR Import of Eye Reports"),
    ("10", "Surgery Management"),
    ("11", "AI Risk Assessment"),
    ("  11.1", "Eye Disease Risk"),
    ("  11.2", "Surgery Risk"),
    ("  11.3", "Auto Follow-up & Assessment History"),
    ("12", "Prescriptions & Medications"),
    ("13", "Investigations (Laboratory)"),
    ("14", "Follow-up Scheduling"),
    ("15", "Referrals, ICD-10 & Handovers"),
    ("16", "Admin Panel"),
    ("  16.1", "User Management"),
    ("  16.2", "Facility Management & Branding"),
    ("17", "Troubleshooting"),
    ("18", "Support"),
]

EN_CHAPTERS = [
    ("1", "Introduction", [
        ("body", "Eye Care MS is a comprehensive management system built for ophthalmology clinics and eye hospitals. It manages the complete patient journey — from registration through eye examination, diagnostic imaging, OCT scans, visual field testing, surgery, and follow-up — in one offline application."),
        ("body", "The system is bilingual (English and Arabic) with full right-to-left support. It works offline using a local database, runs directly from a USB drive without installation, and supports multiple facilities (clinics or hospitals) with isolated patient data and independent branding (name, logo, and support phone)."),
        ("body", "Key features include:"),
        ("bullets", [
            "Patient registration and comprehensive profiles (photo, medical history, allergies, family history, smoking status)",
            "Digital eye examination (visual acuity, refraction, intraocular pressure, biometry, lens, optic nerve, posterior segment)",
            "OCT scan management and visual field testing",
            "Imaging with AI analysis and OCR import of eye reports",
            "Surgery management",
            "AI-powered risk assessment for glaucoma, cataract, diabetic retinopathy, and macular degeneration, plus surgical risk",
            "Prescriptions, investigations, and follow-up scheduling",
            "Referrals, ICD-10 coding, and handovers between facilities",
            "Real-time dashboard with statistics and high-risk alerts",
        ]),
    ]),

    ("2", "Getting Started", [
        ("section", "2.1  System Requirements"),
        ("bullets", [
            "Operating system: Windows 10/11, Linux, or macOS",
            "RAM: 4 GB minimum, 8 GB recommended",
            "Free disk space: 200 MB",
            "Screen resolution: 1280 x 720 or higher",
            "No internet connection required for daily use",
        ]),
        ("section", "2.2  How to Start the Application"),
        ("steps", [
            "Insert the USB drive into your computer.",
            "Open the folder and locate the start file: Windows — double-click start.bat. Linux — run bash start.sh. macOS — run bash start.sh in Terminal.",
            "Wait for the application to load. Your browser will open automatically.",
            "The system opens at: http://localhost:5000/dashboard",
        ]),
        ("note", "If the browser does not open automatically, open your browser manually and go to http://localhost:5000/dashboard"),
    ]),

    ("3", "Login & Language Settings", [
        ("section", "3.1  Default Login Credentials"),
        ("body", "On first use, log in with the default administrator account:"),
        ("bullets", ["Username: admin", "Password: admin123"]),
        ("body", "It is strongly recommended to change the admin password after your first login."),
        ("section", "3.2  Facility Code"),
        ("body", "If you run a single clinic, leave the facility code field empty — DEFAULT will be used automatically. In multi-facility setups, enter your assigned facility code. A facility code is a short identifier such as 'CLINIC01' or 'HOSPITAL_A' that links to that facility's data and branding."),
        ("body", "You can browse the available facilities by clicking the magnifying-glass (search) icon next to the facility code field."),
        ("section", "3.3  Switching Between English and Arabic"),
        ("body", "On the login page and throughout the application you will find a language toggle button. Click it to switch between English and Arabic. All labels and messages update instantly."),
        ("section", "3.4  Password Visibility Toggle"),
        ("body", "When typing your password, click the eye icon next to the password field to reveal or hide the characters. This helps avoid typing errors."),
        ("section", "3.5  New User Registration"),
        ("body", "New users can register by clicking the 'Register' link on the login page. Fill in your name, username, password, and choose a role. After registration, an administrator must approve your account before you can log in."),
    ]),

    ("4", "Dashboard Overview", [
        ("body", "After logging in you will see the main dashboard — your central hub for navigating the system. The dashboard displays:"),
        ("bullets", [
            "Quick statistics: total patients, today's visits, pending follow-ups, and high-risk alerts",
            "Search bar to find patients quickly",
            "Navigation sidebar with links to all sections",
            "Your facility name and branding at the top",
            "Language toggle (English / Arabic)",
            "User profile and logout button",
        ]),
        ("body", "Use the sidebar to navigate between sections: Patients, Eye Exam, OCT, Visual Field, Imaging, Surgery, Risk Assessment, Prescriptions, Investigations, Follow-up, and Admin."),
    ]),

    ("5", "Patient Management", [
        ("section", "5.1  Adding a New Patient"),
        ("steps", [
            "From the sidebar, click 'Patients' then 'Add New Patient'.",
            "Enter the patient ID, full name (required), age, gender, date of birth, occupation, phone, email, and address.",
            "Record the emergency contact, blood type, medical history, allergies, family history, and smoking status.",
            "Click 'Save' to register the patient.",
            "You can add a patient photo (JPG/PNG) from the patient profile.",
        ]),
        ("body", "The patient appears in the patient list immediately."),
        ("section", "5.2  Searching for Patients"),
        ("body", "Use the search bar on the dashboard or the Patients page. You can search by:"),
        ("bullets", [
            "Patient name (partial matches supported)",
            "Patient ID",
            "Phone number",
        ]),
        ("body", "Results update in real time as you type."),
        ("section", "5.3  Patient Profile"),
        ("body", "Click on a patient's name to open their profile. The profile shows all information for that patient, including:"),
        ("bullets", [
            "Personal details and contact information",
            "Medical history, allergies, family history, and smoking status",
            "Eye examination records",
            "OCT scans and visual field results",
            "Imaging records",
            "Surgery records",
            "Prescriptions, investigations, and follow-up schedule",
        ]),
    ]),

    ("6", "Eye Examination", [
        ("section", "6.1  Recording an Eye Exam"),
        ("steps", [
            "From the sidebar, click 'Eye Exam'.",
            "Select the patient from the list or search for them.",
            "Click 'New Exam' to record an eye examination.",
            "Choose the exam type.",
            "Enter the measurements for each eye as described in the sections below.",
            "Click 'Save Exam' to store the record.",
        ]),
        ("section", "6.2  Visual Acuity & Refraction"),
        ("body", "Record the visual acuity for the right eye (OD) and left eye (OS), then enter the refraction — sphere, cylinder, and axis — for each eye separately."),
        ("section", "6.3  IOP, Cornea & Biometry"),
        ("body", "Enter the intraocular pressure (IOP), corneal thickness, axial length, and keratometry readings (K1 and K2) for each eye. These measurements are important for glaucoma assessment and for cataract surgery planning (IOL calculation)."),
        ("section", "6.4  Optic Nerve, Lens & Posterior Segment"),
        ("body", "Record the lens status (e.g., clear or cataractous), the optic nerve cup-to-disc ratio for each eye, and the status of the vitreous, macula, cornea, and conjunctiva. Add any notes and the examining physician's name before saving."),
    ]),

    ("7", "OCT Scans", [
        ("steps", [
            "From the sidebar, click 'OCT'.",
            "Select the patient.",
            "Click 'Add OCT Scan'.",
            "Choose the scan type (e.g., macular cube, optic disc cube, or anterior segment).",
            "Enter the measurements and findings (e.g., central macular thickness, retinal nerve fiber layer).",
            "Upload the scan image if available and click 'Save'.",
        ]),
        ("body", "OCT results are stored on the patient's profile and appear in the comprehensive report."),
    ]),

    ("8", "Visual Field Testing", [
        ("steps", [
            "From the sidebar, click 'Visual Field'.",
            "Select the patient.",
            "Click 'Add Visual Field Test'.",
            "Enter the test parameters for each eye (e.g., mean deviation, pattern standard deviation, reliability indices).",
            "Click 'Save'.",
        ]),
        ("body", "Repeated tests are kept on the patient's record so that progression can be compared over time, which is especially important for glaucoma."),
    ]),

    ("9", "Imaging & AI Analysis", [
        ("section", "9.1  Uploading Images & AI Analysis"),
        ("body", "The imaging module lets you upload fundus photographs and clinical images for a patient. The system stores the images with the patient's records and can run an AI analysis of supported image types to help identify findings."),
        ("section", "9.2  OCR Import of Eye Reports"),
        ("body", "The OCR feature reads text from a scanned or photographed eye report. After extraction, the system automatically fills the relevant exam fields. Review the extracted values and correct them if needed before saving."),
    ]),

    ("10", "Surgery Management", [
        ("steps", [
            "From the sidebar, click 'Surgery'.",
            "Select the patient.",
            "Click 'New Surgery'.",
            "Choose the procedure type and enter the surgery date, surgeon, and pre-operative notes.",
            "Record the intra-operative details and any complications.",
            "Record the post-operative notes and outcomes.",
            "Click 'Save Surgery'.",
        ]),
        ("body", "Surgery records remain attached to the patient for review in their profile and comprehensive report."),
    ]),

    ("11", "AI Risk Assessment", [
        ("section", "11.1  Eye Disease Risk"),
        ("body", "The system assesses the patient's risk of developing glaucoma, cataract, diabetic retinopathy, and macular degeneration. It uses an AI model (XGBoost) when trained and falls back to a rule-based scoring model otherwise. The assessment considers age, visual acuity, intraocular pressure, corneal thickness, cup-to-disc ratio, axial length, blood glucose, blood pressure, family history, and smoking status."),
        ("body", "The result is presented as a risk level (low, moderate, or high) for each condition together with a risk score and recommendations."),
        ("section", "11.2  Surgery Risk"),
        ("body", "A separate surgical risk assessment evaluates the patient before eye surgery and identifies risk factors, produces a risk level and score, and provides recommendations to support planning."),
        ("section", "11.3  Auto Follow-up & Assessment History"),
        ("body", "When an assessment returns a moderate or high risk, the system automatically schedules a follow-up (7 days for moderate risk, 3 days for high risk). All assessments are stored on the patient's profile and can be reviewed in the assessments history at any time."),
    ]),

    ("12", "Prescriptions & Medications", [
        ("steps", [
            "From the sidebar, click 'Prescriptions'.",
            "Select the patient.",
            "Click 'New Prescription'.",
            "Enter the medication name, dosage, frequency, and duration (e.g., eye drops).",
            "Click 'Save Prescription'.",
        ]),
        ("body", "Prescriptions are stored on the patient's record and can be reviewed or re-issued during follow-up visits."),
    ]),

    ("13", "Investigations (Laboratory)", [
        ("steps", [
            "From the sidebar, click 'Investigations'.",
            "Select the patient.",
            "Click 'Add Investigation' and choose the test (e.g., blood glucose).",
            "Add the result and attach the result file if available.",
            "Click 'Save'.",
        ]),
        ("body", "Investigation results appear in the patient's comprehensive report and are considered by the risk assessment model (for example, blood glucose affects diabetic retinopathy risk)."),
    ]),

    ("14", "Follow-up Scheduling", [
        ("steps", [
            "From the sidebar, click 'Follow-up'.",
            "Select the patient.",
            "Set the follow-up date and type (routine or high-risk).",
            "Click 'Schedule'.",
        ]),
        ("body", "The dashboard shows upcoming and overdue follow-ups. High-risk assessments also create follow-ups automatically."),
    ]),

    ("15", "Referrals, ICD-10 & Handovers", [
        ("section", "15.1  Referrals"),
        ("body", "Refer patients to specialists and track the status of each referral from within the patient's record."),
        ("section", "15.2  ICD-10 Coding"),
        ("body", "Use the built-in ICD-10 search to find and attach the correct diagnosis codes to patient records."),
        ("section", "15.3  Handovers Between Facilities"),
        ("body", "Hand over a patient's care summary to another facility in the same installation. The handover report bundles the key patient information for the receiving facility."),
    ]),

    ("16", "Admin Panel", [
        ("body", "The Admin panel is accessible to users with the Admin role."),
        ("section", "16.1  User Management"),
        ("body", "Administrators can manage user accounts:"),
        ("bullets", [
            "View all registered users",
            "Approve or reject new user registrations",
            "Edit user roles (Admin, Doctor, Nurse, Receptionist)",
            "Deactivate or delete user accounts",
        ]),
        ("steps", [
            "From the sidebar, click 'Admin' then 'User Management'.",
            "Pending users appear with an 'Approve' button.",
            "Click 'Approve' to grant access, or 'Reject' to deny it.",
        ]),
        ("section", "16.2  Facility Management & Branding"),
        ("body", "Each facility can customize its branding. This controls what users see across the application:"),
        ("bullets", [
            "Clinic Name: displayed in the login box, sidebar, and footer",
            "Support Phone: displayed in the login box and footer",
            "Clinic Logo: upload a custom image (JPG/PNG) shown on the login page and sidebar",
        ]),
        ("steps", [
            "Go to Admin -> Facility Management -> Clinic Branding.",
            "Enter the clinic name and support phone number.",
            "Click 'Choose File' to upload a logo image.",
            "Click 'Save Branding' to update.",
        ]),
        ("body", "Changes take effect immediately. Each facility sees only its own branding."),
    ]),

    ("17", "Troubleshooting", [
        ("section", "The application does not start"),
        ("bullets", [
            "Ensure Python 3.8+ is installed (if running from source)",
            "Check that port 5000 is not in use by another application",
            "On Windows, run start.bat as Administrator",
            "On Linux/macOS, make start.sh executable (chmod +x start.sh)",
        ]),
        ("section", "The browser does not open automatically"),
        ("body", "Open your browser manually and go to http://localhost:5000/dashboard"),
        ("section", "Cannot log in"),
        ("bullets", [
            "Check that Caps Lock is off",
            "Use the default credentials: admin / admin123",
            "If you registered a new account, ask an administrator to approve it",
            "Verify the facility code is correct",
        ]),
        ("section", "Language is not switching properly"),
        ("body", "Click the language toggle again. If the issue persists, refresh the page (F5)."),
    ]),

    ("18", "Support", [
        ("body", "For technical support, questions, or feedback:"),
        ("bullets", [
            "Developer: Karim Abdelaziz",
            "Phone: 00201029927276",
        ]),
        ("body", "We welcome your feedback to help improve the system."),
    ]),
]


# ─────────────────────────── ARABIC CONTENT ───────────────────────────
AR_APP_TITLE = "نظام إدارة العيون"
AR_APP_SUB = "عيادة العيون"
AR_COVER_LABEL = "دليل المستخدم"

AR_TOC = [
    ("1", "مقدمة"),
    ("2", "بدء الاستخدام"),
    ("  2.1", "متطلبات النظام"),
    ("  2.2", "كيفية تشغيل التطبيق"),
    ("3", "تسجيل الدخول وإعدادات اللغة"),
    ("  3.1", "بيانات الدخول الافتراضية"),
    ("  3.2", "رمز المنشأة"),
    ("  3.3", "التبديل بين الإنجليزية والعربية"),
    ("  3.4", "إظهار / إخفاء كلمة المرور"),
    ("  3.5", "تسجيل مستخدم جديد"),
    ("4", "نظرة عامة على لوحة التحكم"),
    ("5", "إدارة المرضى"),
    ("  5.1", "إضافة مريض جديد"),
    ("  5.2", "البحث عن مريض"),
    ("  5.3", "ملف المريض"),
    ("6", "فحص العيون"),
    ("  6.1", "تسجيل فحص العيون"),
    ("  6.2", "حدة الإبصار وقياس النظر"),
    ("  6.3", "ضغط العين والقرنية والقياسات الحيوية"),
    ("  6.4", "العصب البصري والعدسة والجزء الخلفي"),
    ("7", "فحوصات التصوير المقطعي البصري (OCT)"),
    ("8", "اختبار مجال الإبصار"),
    ("9", "التصوير والتحليل بالذكاء الاصطناعي"),
    ("  9.1", "رفع الصور والتحليل بالذكاء الاصطناعي"),
    ("  9.2", "استيراد تقارير العيون عبر OCR"),
    ("10", "إدارة الجراحات"),
    ("11", "تقييم المخاطر بالذكاء الاصطناعي"),
    ("  11.1", "مخاطر أمراض العيون"),
    ("  11.2", "مخاطر الجراحة"),
    ("  11.3", "المتابعة التلقائية وسجل التقييمات"),
    ("12", "الوصفات الطبية والأدوية"),
    ("13", "الفحوصات (المعملية)"),
    ("14", "جدولة المتابعة"),
    ("15", "التحويلات وترميز ICD-10 والتحويلات بين المنشآت"),
    ("16", "لوحة الإدارة"),
    ("  16.1", "إدارة المستخدمين"),
    ("  16.2", "إدارة المنشأة والهوية البصرية"),
    ("17", "حل المشكلات"),
    ("18", "الدعم الفني"),
]

AR_CHAPTERS = [
    ("1", "مقدمة", [
        ("body", "نظام إدارة العيون هو نظام إدارة شامل مصمم لعيادات ومستشفيات العيون. يدير رحلة المريض كاملة — بدءًا من التسجيل مرورًا بفحص العيون والتصوير التشخيصي وفحوصات OCT واختبارات مجال الإبصار والجراحات وحتى المتابعة — في تطبيق واحد يعمل دون اتصال بالإنترنت."),
        ("body", "النظام ثنائي اللغة (الإنجليزية والعربية) مع دعم كامل للكتابة من اليمين إلى اليسار. يعمل دون اتصال باستخدام قاعدة بيانات محلية، ويمكن تشغيله مباشرة من ذاكرة USB دون تثبيت، ويدعم عدة منشآت (عيادات أو مستشفيات) مع بيانات معزولة وهوية بصرية مستقلة (الاسم والشعار ورقم الدعم)."),
        ("body", "الميزات الرئيسية:"),
        ("bullets", [
            "تسجيل المرضى وملفات شاملة (صورة، تاريخ مرضي، حساسية، تاريخ عائلي، حالة التدخين)",
            "فحص العيون الرقمي (حدة الإبصار، قياس النظر، ضغط العين، القياسات الحيوية، العدسة، العصب البصري، الجزء الخلفي)",
            "إدارة فحوصات OCT واختبارات مجال الإبصار",
            "التصوير مع التحليل بالذكاء الاصطناعي واستيراد تقارير العيون عبر OCR",
            "إدارة الجراحات",
            "تقييم المخاطر بالذكاء الاصطناعي للجلوكوما والمياه البيضاء واعتلال الشبكية السكري والضمور البقعي، ومخاطر الجراحة",
            "الوصفات الطبية والفحوصات وجدولة المتابعة",
            "التحويلات وترميز ICD-10 والتحويلات بين المنشآت",
            "لوحة تحكم فورية مع إحصائيات وتنبيهات عالية الخطورة",
        ]),
    ]),

    ("2", "بدء الاستخدام", [
        ("section", "متطلبات النظام"),
        ("bullets", [
            "نظام التشغيل: ويندوز 10/11، لينكس، أو ماك",
            "الذاكرة: 4 جيجابايت كحد أدنى، 8 جيجابايت موصى بها",
            "مساحة تخزين فارغة: 200 ميجابايت",
            "دقة الشاشة: 1280 × 720 أو أعلى",
            "لا يحتاج اتصالًا بالإنترنت للاستخدام اليومي",
        ]),
        ("section", "كيفية تشغيل التطبيق"),
        ("steps", [
            "أدخل ذاكرة USB في جهاز الكمبيوتر.",
            "افتح المجلد وابحث عن ملف التشغيل: في ويندوز اضغط مرتين على start.bat، وفي لينكس شغّل bash start.sh، وفي ماك شغّل bash start.sh في الطرفية.",
            "انتظر حتى يتم تحميل التطبيق. سيفتح المتصفح تلقائيًا.",
            "يفتح النظام على الرابط: http://localhost:5000/dashboard",
        ]),
        ("note", "إذا لم يفتح المتصفح تلقائيًا، افتح المتصفح يدويًا واذهب إلى http://localhost:5000/dashboard"),
    ]),

    ("3", "تسجيل الدخول وإعدادات اللغة", [
        ("section", "بيانات الدخول الافتراضية"),
        ("body", "في أول استخدام، سجل الدخول بحساب المدير الافتراضي:"),
        ("bullets", ["اسم المستخدم: admin", "كلمة المرور: admin123"]),
        ("body", "يوصى بشدة بتغيير كلمة مرور المدير بعد أول تسجيل دخول."),
        ("section", "رمز المنشأة"),
        ("body", "إذا كنت تدير عيادة واحدة، اترك حقل رمز المنشأة فارغًا — سيتم استخدام DEFAULT تلقائيًا. في حالة وجود عدة منشآت، أدخل رمز المنشأة الخاص بك. رمز المنشأة هو معرف قصير مثل 'CLINIC01' أو 'HOSPITAL_A' يربط ببيانات وهوية تلك المنشأة."),
        ("body", "يمكنك تصفح المنشآت المتاحة بالضغط على أيقونة البحث بجانب حقل رمز المنشأة."),
        ("section", "التبديل بين الإنجليزية والعربية"),
        ("body", "في صفحة تسجيل الدخول وفي جميع أنحاء التطبيق ستجد زر تبديل اللغة. اضغط عليه للتبديل بين الإنجليزية والعربية. يتم تحديث جميع النصوص والرسائل فورًا."),
        ("section", "إظهار / إخفاء كلمة المرور"),
        ("body", "عند كتابة كلمة المرور، اضغط على أيقونة العين بجانب حقل كلمة المرور لإظهار أو إخفاء الأحرف. هذا يساعد في تجنب أخطاء الكتابة."),
        ("section", "تسجيل مستخدم جديد"),
        ("body", "يمكن للمستخدمين الجدد التسجيل بالضغط على رابط 'تسجيل' في صفحة الدخول. املأ الاسم واسم المستخدم وكلمة المرور واختر الدور. بعد التسجيل، يجب أن يوافق المدير على الحساب قبل أن تتمكن من تسجيل الدخول."),
    ]),

    ("4", "نظرة عامة على لوحة التحكم", [
        ("body", "بعد تسجيل الدخول ستظهر لوحة التحكم الرئيسية — مركزك الرئيسي للتنقل في النظام. تعرض لوحة التحكم:"),
        ("bullets", [
            "إحصائيات سريعة: إجمالي المرضى، زيارات اليوم، المتابعات المعلقة، وتنبيهات عالية الخطورة",
            "شريط بحث للعثور على المرضى بسرعة",
            "قائمة جانبية للتنقل مع روابط لجميع الأقسام",
            "اسم المنشأة والهوية البصرية في الأعلى",
            "زر تبديل اللغة (إنجليزي / عربي)",
            "ملف المستخدم وزر تسجيل الخروج",
        ]),
        ("body", "استخدم القائمة الجانبية للتنقل بين الأقسام: المرضى، فحص العيون، OCT، مجال الإبصار، التصوير، الجراحات، تقييم المخاطر، الوصفات الطبية، الفحوصات، المتابعة، والإدارة."),
    ]),

    ("5", "إدارة المرضى", [
        ("section", "إضافة مريض جديد"),
        ("steps", [
            "من القائمة الجانبية، اضغط 'المرضى' ثم 'إضافة مريض جديد'.",
            "أدخل رقم المريض، الاسم الكامل (مطلوب)، العمر، الجنس، تاريخ الميلاد، المهنة، الهاتف، البريد الإلكتروني، والعنوان.",
            "سجل بيانات الاتصال الطارئ، فصيلة الدم، التاريخ المرضي، الحساسية، التاريخ العائلي، وحالة التدخين.",
            "اضغط 'حفظ' لتسجيل المريض.",
            "يمكنك إضافة صورة للمريض (JPG/PNG) من ملف المريض.",
        ]),
        ("body", "سيظهر المريض في قائمة المرضى فورًا."),
        ("section", "البحث عن مريض"),
        ("body", "استخدم شريط البحث في لوحة التحكم أو صفحة المرضى. يمكنك البحث بـ:"),
        ("bullets", [
            "اسم المريض (يدعم البحث الجزئي)",
            "رقم المريض",
            "رقم الهاتف",
        ]),
        ("body", "يتم تحديث النتائج فورًا أثناء الكتابة."),
        ("section", "ملف المريض"),
        ("body", "اضغط على اسم المريض لفتح ملفه. يعرض الملف جميع معلومات المريض، بما في ذلك:"),
        ("bullets", [
            "البيانات الشخصية ومعلومات الاتصال",
            "التاريخ المرضي، الحساسية، التاريخ العائلي، وحالة التدخين",
            "سجلات فحص العيون",
            "فحوصات OCT ونتائج مجال الإبصار",
            "سجلات التصوير",
            "سجلات الجراحات",
            "الوصفات الطبية والفحوصات وجدول المتابعة",
        ]),
    ]),

    ("6", "فحص العيون", [
        ("section", "تسجيل فحص العيون"),
        ("steps", [
            "من القائمة الجانبية، اضغط 'فحص العيون'.",
            "اختر المريض من القائمة أو ابحث عنه.",
            "اضغط 'فحص جديد' لتسجيل فحص العيون.",
            "اختر نوع الفحص.",
            "أدخل القياسات لكل عين كما هو موضح في الأقسام التالية.",
            "اضغط 'حفظ الفحص' لتخزين السجل.",
        ]),
        ("section", "حدة الإبصار وقياس النظر"),
        ("body", "سجل حدة الإبصار للعين اليمنى (OD) والعين اليسرى (OS)، ثم أدخل قياس النظر — الاستدارة والأسطوانة والمحور — لكل عين على حدة."),
        ("section", "ضغط العين والقرنية والقياسات الحيوية"),
        ("body", "أدخل ضغط العين (IOP) وسمك القرنية وطول العين المحوري وقراءات تقويس القرنية (K1 وK2) لكل عين. هذه القياسات مهمة لتقييم الجلوكوما ولتخطيط جراحة المياه البيضاء (حساب العدسة)."),
        ("section", "العصب البصري والعدسة والجزء الخلفي"),
        ("body", "سجل حالة العدسة (مثل شفافة أو مصابة بالكاتاراكت)، ونسبة الكأس إلى القرص للعصب البصري لكل عين، وحالة الجسم الزجاجي والبقعة والقرنية والملتحمة. أضف أي ملاحظات واسم الطبيب الفاحص قبل الحفظ."),
    ]),

    ("7", "فحوصات التصوير المقطعي البصري (OCT)", [
        ("steps", [
            "من القائمة الجانبية، اضغط 'OCT'.",
            "اختر المريض.",
            "اضغط 'إضافة فحص OCT'.",
            "اختر نوع الفحص (مثل مكعب البقعة، مكعب القرص البصري، أو الجزء الأمامي).",
            "أدخل القياسات والنتائج (مثل سمك البقعة المركزي، سمك طبقة الألياف العصبية).",
            "ارفع صورة الفحص إن وجدت واضغط 'حفظ'.",
        ]),
        ("body", "تُخزن نتائج OCT في ملف المريض وتظهر في التقرير الشامل."),
    ]),

    ("8", "اختبار مجال الإبصار", [
        ("steps", [
            "من القائمة الجانبية، اضغط 'مجال الإبصار'.",
            "اختر المريض.",
            "اضغط 'إضافة اختبار مجال الإبصار'.",
            "أدخل معايير الاختبار لكل عين (مثل متوسط الانحراف، الانحراف المعياري للنمط، مؤشرات الموثوقية).",
            "اضغط 'حفظ'.",
        ]),
        ("body", "تُحفظ الاختبارات المتكررة في سجل المريض لمقارنة التقدم عبر الوقت، وهو مهم بشكل خاص للجلوكوما."),
    ]),

    ("9", "التصوير والتحليل بالذكاء الاصطناعي", [
        ("section", "رفع الصور والتحليل بالذكاء الاصطناعي"),
        ("body", "تتيح وحدة التصوير رفع صور قاع العين والصور السريرية للمريض. يخزن النظام الصور مع سجلات المريض ويمكنه إجراء تحليل بالذكاء الاصطناعي لأنواع الصور المدعومة للمساعدة في تحديد النتائج."),
        ("section", "استيراد تقارير العيون عبر OCR"),
        ("body", "تقرأ ميزة OCR النصوص من تقرير عيون ممسوح ضوئيًا أو مصورًا. بعد الاستخراج، يملأ النظام حقول الفحص ذات الصلة تلقائيًا. راجع القيم المستخرجة وصححها قبل الحفظ."),
    ]),

    ("10", "إدارة الجراحات", [
        ("steps", [
            "من القائمة الجانبية، اضغط 'الجراحات'.",
            "اختر المريض.",
            "اضغط 'جراحة جديدة'.",
            "اختر نوع الإجراء وأدخل تاريخ الجراحة والجراح والملاحظات قبل الجراحة.",
            "سجل تفاصيل العملية وأي مضاعفات.",
            "سجل ملاحظات ما بعد الجراحة والنتائج.",
            "اضغط 'حفظ الجراحة'.",
        ]),
        ("body", "تبقى سجلات الجراحات مرتبطة بالمريض للمراجعة في ملفه الشخصي والتقرير الشامل."),
    ]),

    ("11", "تقييم المخاطر بالذكاء الاصطناعي", [
        ("section", "مخاطر أمراض العيون"),
        ("body", "يقيّم النظام خطر إصابة المريض بالجلوكوما والمياه البيضاء واعتلال الشبكية السكري والضمور البقعي. يستخدم نموذج ذكاء اصطناعي (XGBoost) عند تدريبه، ويعود إلى نموذج قواعد عند عدم التدريب. يأخذ التقييم في الاعتبار: العمر، حدة الإبصار، ضغط العين، سمك القرنية، نسبة الكأس إلى القرص، طول العين المحوري، سكر الدم، ضغط الدم، التاريخ العائلي، وحالة التدخين."),
        ("body", "تُعرض النتيجة كمستوى خطر (منخفض، متوسط، أو مرتفع) لكل حالة مع درجة خطر وتوصيات."),
        ("section", "مخاطر الجراحة"),
        ("body", "يقيم تقييم منفصل لمخاطر الجراحة حالة المريض قبل جراحة العيون، ويحدد عوامل الخطر، ويُنتج مستوى ودرجة الخطر، ويقدم توصيات لدعم التخطيط."),
        ("section", "المتابعة التلقائية وسجل التقييمات"),
        ("body", "عندما يعيد التقييم خطرًا متوسطًا أو مرتفعًا، يقوم النظام بجدولة متابعة تلقائيًا (7 أيام للخطر المتوسط و3 أيام للخطر المرتفع). تُخزن جميع التقييمات في ملف المريض ويمكن مراجعتها في سجل التقييمات في أي وقت."),
    ]),

    ("12", "الوصفات الطبية والأدوية", [
        ("steps", [
            "من القائمة الجانبية، اضغط 'الوصفات الطبية'.",
            "اختر المريض.",
            "اضغط 'وصفة جديدة'.",
            "أدخل اسم الدواء والجرعة والتكرار والمدة (مثل قطرات العيون).",
            "اضغط 'حفظ الوصفة'.",
        ]),
        ("body", "تُخزن الوصفات في سجل المريض ويمكن مراجعتها أو إعادة صرفها أثناء زيارات المتابعة."),
    ]),

    ("13", "الفحوصات (المعملية)", [
        ("steps", [
            "من القائمة الجانبية، اضغط 'الفحوصات'.",
            "اختر المريض.",
            "اضغط 'إضافة فحص' واختر التحليل (مثل سكر الدم).",
            "أضف النتيجة وأرفق ملف النتيجة إن وجد.",
            "اضغط 'حفظ'.",
        ]),
        ("body", "تظهر نتائج الفحوصات في التقرير الشامل للمريض ويأخذها نموذج تقييم المخاطر في الاعتبار (على سبيل المثال، يؤثر سكر الدم على خطر اعتلال الشبكية السكري)."),
    ]),

    ("14", "جدولة المتابعة", [
        ("steps", [
            "من القائمة الجانبية، اضغط 'المتابعة'.",
            "اختر المريض.",
            "حدد تاريخ المتابعة ونوعها (روتينية أو عالية الخطورة).",
            "اضغط 'جدولة'.",
        ]),
        ("body", "تعرض لوحة التحكم المواعيد القادمة والمتأخرة. كما تنشئ تقييمات الخطر المرتفع متابعات تلقائيًا."),
    ]),

    ("15", "التحويلات وترميز ICD-10 والتحويلات بين المنشآت", [
        ("section", "التحويلات"),
        ("body", "حوّل المرضى إلى أخصائيين وتابع حالة كل تحويل من داخل سجل المريض."),
        ("section", "ترميز ICD-10"),
        ("body", "استخدم البحث المدمج لترميز ICD-10 للعثور على رموز التشخيص الصحيحة وإرفاقها بسجلات المرضى."),
        ("section", "التحويلات بين المنشآت"),
        ("body", "حوّل ملخص رعاية المريض إلى منشأة أخرى في نفس التثبيت. يجمع تقرير التحويل المعلومات الرئيسية للمريض للمنشأة المستقبلة."),
    ]),

    ("16", "لوحة الإدارة", [
        ("body", "لوحة الإدارة متاحة للمستخدمين بدور المدير."),
        ("section", "إدارة المستخدمين"),
        ("body", "يمكن للمديرين إدارة حسابات المستخدمين:"),
        ("bullets", [
            "عرض جميع المستخدمين المسجلين",
            "الموافقة على تسجيلات المستخدمين الجدد أو رفضها",
            "تعديل أدوار المستخدمين (مدير، طبيب، ممرضة، استقبال)",
            "إلغاء تنشيط حسابات المستخدمين أو حذفها",
        ]),
        ("steps", [
            "من القائمة الجانبية، اضغط 'الإدارة' ثم 'إدارة المستخدمين'.",
            "يظهر المستخدمون المعلقون مع زر 'موافقة'.",
            "اضغط 'موافقة' لمنح الوصول أو 'رفض' للحرمان منه.",
        ]),
        ("section", "إدارة المنشأة والهوية البصرية"),
        ("body", "يمكن لكل منشأة تخصيص هويتها البصرية. هذا يتحكم في ما يراه المستخدمون في التطبيق:"),
        ("bullets", [
            "اسم العيادة: يظهر في شاشة الدخول والقائمة الجانبية والتذييل",
            "رقم الدعم: يظهر في شاشة الدخول والتذييل",
            "شعار العيادة: رفع صورة مخصصة (JPG/PNG) تظهر في صفحة الدخول والقائمة الجانبية",
        ]),
        ("steps", [
            "اذهب إلى الإدارة ثم إدارة المنشآت ثم الهوية البصرية للعيادة.",
            "أدخل اسم العيادة ورقم الدعم.",
            "اضغط 'اختيار ملف' لرفع صورة الشعار.",
            "اضغط 'حفظ الهوية' لتحديث.",
        ]),
        ("body", "تصبح التغييرات سارية المفعول فورًا. كل منشأة ترى هويتها فقط."),
    ]),

    ("17", "حل المشكلات", [
        ("section", "التطبيق لا يعمل"),
        ("bullets", [
            "تأكد من تثبيت بايثون 3.8+ (إذا كان التشغيل من المصدر)",
            "تأكد أن المنفذ 5000 غير مستخدم من تطبيق آخر",
            "في ويندوز، شغّل start.bat كمسؤول",
            "في لينكس/ماك، اجعل start.sh قابلاً للتنفيذ (chmod +x start.sh)",
        ]),
        ("section", "المتصفح لا يفتح تلقائيًا"),
        ("body", "افتح المتصفح يدويًا واذهب إلى http://localhost:5000/dashboard"),
        ("section", "لا يمكن تسجيل الدخول"),
        ("bullets", [
            "تأكد أن Caps Lock غير مفعل",
            "استخدم بيانات الدخول الافتراضية: admin / admin123",
            "إذا سجلت حسابًا جديدًا، اطلب من المدير الموافقة عليه",
            "تأكد من صحة رمز المنشأة",
        ]),
        ("section", "اللغة لا تعمل بشكل صحيح"),
        ("body", "اضغط على زر تبديل اللغة مرة أخرى. إذا استمرت المشكلة، حدّث الصفحة (F5)."),
    ]),

    ("18", "الدعم الفني", [
        ("body", "للدعم الفني والاستفسارات أو الملاحظات:"),
        ("bullets", [
            "المطور: كريم عبد العزيز",
            "الهاتف: 00201029927276",
        ]),
        ("body", "نرحب بملاحظاتكم للمساعدة في تطوير النظام."),
    ]),
]


def build():
    pdf = BilingualManual()
    pdf.set_title("Eye Care MS — Bilingual User Manual")
    pdf.set_author("Karim Abdelaziz")

    # English part
    pdf.mode = "en"
    pdf.cover(EN_APP_TITLE, EN_APP_SUB, EN_COVER_LABEL)
    pdf.toc(EN_TOC)
    for num, title, blocks in EN_CHAPTERS:
        pdf.chapter(num, title)
        render(pdf, blocks)

    # Arabic part
    pdf.mode = "ar"
    pdf.cover(AR_APP_TITLE, AR_APP_SUB, AR_COVER_LABEL)
    pdf.toc(AR_TOC)
    for num, title, blocks in AR_CHAPTERS:
        pdf.chapter(num, title)
        render(pdf, blocks)

    out_path = os.path.join(OUT_DIR, "Eye_Care_MS_User_Manual_EN_AR.pdf")
    pdf.output(out_path)
    return out_path


if __name__ == "__main__":
    print("Generated:", build())
