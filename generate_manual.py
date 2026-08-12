#!/usr/bin/env python3
"""Generate user manuals (English + Arabic PDF) for Eye Care MS."""

from fpdf import FPDF
import os
from bidi.algorithm import get_display
from arabic_reshaper import ArabicReshaper

AR_CONFIG = {
    'support_ligatures': False,
    'use_unshaped_instead_of_isolated': False,
}
_reshner = ArabicReshaper(AR_CONFIG)

DROID_KUFI = "/usr/share/fonts/paktype-naskh-basic-fonts/PakTypeNaskhBasic.ttf"
DROID_KUFI_BOLD = "/usr/share/fonts/paktype-naskh-basic-fonts/PakTypeNaskhBasic.ttf"
DROID_SANS = "/usr/share/fonts/google-droid-sans-fonts/DroidSans.ttf"
DROID_SANS_BOLD = "/usr/share/fonts/google-droid-sans-fonts/DroidSans-Bold.ttf"

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "manual_pdf")
os.makedirs(OUT_DIR, exist_ok=True)


class EnglishManual(FPDF):
    def __init__(self):
        super().__init__()
        self.add_font("DroidSans", "", DROID_SANS)
        self.add_font("DroidSans", "B", DROID_SANS_BOLD)
        self.set_auto_page_break(auto=True, margin=20)

    def header(self):
        if self.page_no() > 1:
            self.set_font("DroidSans", "", 7)
            self.set_text_color(120, 120, 120)
            self.cell(0, 8, "Eye Care MS — Ophthalmology Clinic  |  User Manual", align="C")
            self.ln(4)
            self.set_draw_color(200, 200, 200)
            self.line(10, self.get_y(), 200, self.get_y())
            self.ln(4)

    def footer(self):
        self.set_y(-15)
        self.set_font("DroidSans", "", 7)
        self.set_text_color(120, 120, 120)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")

    def chapter_title(self, num, title):
        self.set_font("DroidSans", "B", 16)
        self.set_text_color(25, 60, 120)
        self.cell(0, 12, f"{num}. {title}", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(25, 60, 120)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(6)

    def section_title(self, title):
        self.set_font("DroidSans", "B", 12)
        self.set_text_color(50, 50, 50)
        self.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def body_text(self, text):
        self.set_font("DroidSans", "", 10)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def bullet(self, text):
        self.set_font("DroidSans", "", 10)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 6, " * " + text, new_x="LMARGIN", new_y="NEXT")

    def step(self, num, text):
        self.set_font("DroidSans", "B", 10)
        self.set_text_color(25, 60, 120)
        self.cell(0, 6, f"Step {num}:", new_x="LMARGIN", new_y="NEXT")
        self.set_font("DroidSans", "", 10)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def note_box(self, text):
        self.set_fill_color(240, 245, 255)
        self.set_draw_color(25, 60, 120)
        y = self.get_y()
        self.rect(12, y, 186, 16)
        self.set_xy(14, y + 1)
        self.set_font("DroidSans", "B", 9)
        self.set_text_color(25, 60, 120)
        self.cell(0, 6, "NOTE:")
        self.set_xy(14, y + 7)
        self.set_font("DroidSans", "", 9)
        self.set_text_color(50, 50, 50)
        self.multi_cell(182, 5, text)
        self.ln(18)


class ArabicManual(FPDF):
    def __init__(self):
        super().__init__()
        self.add_font("DroidKufi", "", DROID_KUFI)
        self.add_font("DroidKufi", "B", DROID_KUFI_BOLD)
        self.set_auto_page_break(auto=True, margin=20)

    def _ar(self, text):
        return get_display(_reshner.reshape(str(text)))

    def cell(self, w, h=0, text="", **kwargs):
        super().cell(w, h, self._ar(str(text)), **kwargs)

    def multi_cell(self, w, h, text="", **kwargs):
        super().multi_cell(w, h, self._ar(str(text)), **kwargs)

    def header(self):
        if self.page_no() > 1:
            self.set_font("DroidKufi", "", 7)
            self.set_text_color(120, 120, 120)
            self.cell(0, 8, "عيادة العيون — نظام إدارة العيون  |  دليل المستخدم", align="C")
            self.ln(4)
            self.set_draw_color(200, 200, 200)
            self.line(10, self.get_y(), 200, self.get_y())
            self.ln(4)

    def footer(self):
        self.set_y(-15)
        self.set_font("DroidKufi", "", 7)
        self.set_text_color(120, 120, 120)
        self.cell(0, 10, f"الصفحة {self.page_no()}", align="C")

    def chapter_title(self, num, title):
        self.set_font("DroidKufi", "B", 16)
        self.set_text_color(25, 60, 120)
        self.cell(0, 12, f"{title}", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(25, 60, 120)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(6)

    def section_title(self, title):
        self.set_font("DroidKufi", "B", 12)
        self.set_text_color(50, 50, 50)
        self.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def body_text(self, text):
        self.set_font("DroidKufi", "", 10)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 7, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def bullet(self, text):
        self.set_font("DroidKufi", "", 10)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 7, "-  " + text, new_x="LMARGIN", new_y="NEXT")

    def step(self, num, text):
        self.set_font("DroidKufi", "B", 10)
        self.set_text_color(25, 60, 120)
        self.cell(0, 7, f"الخطوة {num}:", new_x="LMARGIN", new_y="NEXT")
        self.set_font("DroidKufi", "", 10)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 7, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def note_box(self, text):
        self.set_fill_color(240, 245, 255)
        self.set_draw_color(25, 60, 120)
        y = self.get_y()
        self.rect(12, y, 186, 18)
        self.set_xy(14, y + 1)
        self.set_font("DroidKufi", "B", 9)
        self.set_text_color(25, 60, 120)
        self.cell(0, 6, "ملاحظة:")
        self.set_xy(14, y + 7)
        self.set_font("DroidKufi", "", 9)
        self.set_text_color(50, 50, 50)
        self.multi_cell(182, 6, text)
        self.ln(20)


def build_english():
    pdf = EnglishManual()
    pdf.set_title("Eye Care MS — User Manual")
    pdf.set_author("Karim Abdelaziz")

    # ── Cover Page ──
    pdf.add_page()
    pdf.ln(50)
    pdf.set_font("DroidSans", "B", 26)
    pdf.set_text_color(25, 60, 120)
    pdf.cell(0, 15, "Eye Care MS", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 15, "Ophthalmology Clinic Management System", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)
    pdf.set_font("DroidSans", "", 14)
    pdf.set_text_color(80, 80, 80)
    pdf.cell(0, 10, "User Manual", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(20)
    pdf.set_font("DroidSans", "", 11)
    pdf.set_text_color(120, 120, 120)
    pdf.cell(0, 8, "Created by Karim Abdelaziz", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, "Support: 00201029927276", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)
    pdf.set_font("DroidSans", "", 9)
    pdf.cell(0, 8, "Version 2.0.0", align="C", new_x="LMARGIN", new_y="NEXT")

    # ── Table of Contents ──
    pdf.add_page()
    pdf.set_font("DroidSans", "B", 18)
    pdf.set_text_color(25, 60, 120)
    pdf.cell(0, 14, "Table of Contents", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    toc = [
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
        ("6", "Vision Examination"),
        ("  6.1", "Recording an Eye Exam"),
        ("  6.2", "Visual Acuity Testing"),
        ("  6.3", "IOP & Glaucoma Assessment"),
        ("7", "Diagnostic Investigations"),
        ("  7.1", "OCT Scans"),
        ("  7.2", "Visual Field Testing"),
        ("  7.3", "Fundus Photography & Angiography"),
        ("8", "Surgery Management"),
        ("  8.1", "Cataract Surgery"),
        ("  8.2", "LASIK & Refractive Surgery"),
        ("  8.3", "Glaucoma Surgery"),
        ("9", "Prescriptions & Medications"),
        ("10", "Follow-up & Recall Scheduling"),
        ("11", "Admin Panel"),
        ("  11.1", "User Management"),
        ("  11.2", "Facility Management & Branding"),
        ("12", "Troubleshooting"),
        ("13", "Support"),
    ]
    for num, title in toc:
        pdf.set_font("DroidSans", "B" if not num.startswith(" ") else "", 10)
        pdf.set_text_color(30, 30, 30)
        indent = 15 if num.startswith(" ") else 0
        pdf.set_x(12 + indent)
        pdf.cell(0, 7, f"{num.strip()}   {title}", new_x="LMARGIN", new_y="NEXT")

    # ── Chapter 1: Introduction ──
    pdf.add_page()
    pdf.chapter_title("1", "Introduction")
    pdf.body_text(
        "Eye Care MS — Ophthalmology Clinic Management System is a comprehensive software application "
        "designed for ophthalmology clinics and eye hospitals. It provides "
        "end-to-end management of patient care, from registration through vision examination, "
        "diagnostic imaging, surgical planning, and follow-up."
    )
    pdf.body_text(
        "The system is bilingual (English and Arabic) with full RTL support, works offline using "
        "a local database, and can run from a USB drive with no installation required. It supports "
        "multiple facilities (clinics or hospitals) with isolated patient data and independent "
        "branding (name, logo, support phone)."
    )
    pdf.body_text(
        "Key features include:"
    )
    pdf.bullet("Patient registration and comprehensive profile management")
    pdf.bullet("Vision examination recording (visual acuity, refraction, IOP)")
    pdf.bullet("Diagnostic imaging management (OCT, visual fields, fundus)")
    pdf.bullet("Surgery management (cataract, LASIK, glaucoma)")
    pdf.bullet("Prescription and medication tracking")
    pdf.bullet("Follow-up and recall scheduling")
    pdf.bullet("Bilingual interface (English / Arabic)")
    pdf.bullet("Multi-facility support with independent branding")
    pdf.bullet("Offline operation — no internet required")
    pdf.bullet("USB portable — runs without installation")

    # ── Chapter 2: Getting Started ──
    pdf.add_page()
    pdf.chapter_title("2", "Getting Started")

    pdf.section_title("2.1  System Requirements")
    pdf.bullet("Operating System: Windows 10/11, Linux, or macOS")
    pdf.bullet("RAM: 4 GB minimum, 8 GB recommended")
    pdf.bullet("Disk Space: 200 MB free")
    pdf.bullet("Screen Resolution: 1280 x 720 or higher")
    pdf.bullet("No internet connection required for daily use")

    pdf.section_title("2.2  How to Start the Application")
    pdf.step(1, "Insert the USB drive into your computer.")
    pdf.step(2, "Open the USB folder and locate the start file:")
    pdf.bullet("Windows: Double-click start.bat")
    pdf.bullet("Linux: Double-click start.sh (or run bash start.sh in terminal)")
    pdf.bullet("macOS: Run bash start.sh in Terminal")
    pdf.step(3, "Wait for the application to load. Your browser will open automatically.")
    pdf.step(4, "The system opens at: http://localhost:5000/dashboard")
    pdf.note_box("If the browser does not open automatically, manually open your browser and navigate to http://localhost:5000/dashboard")

    # ── Chapter 3: Login ──
    pdf.add_page()
    pdf.chapter_title("3", "Login & Language Settings")

    pdf.section_title("3.1  Default Login Credentials")
    pdf.body_text("On first use, log in with the default administrator account:")
    pdf.bullet("Username: admin")
    pdf.bullet("Password: admin123")
    pdf.body_text("It is recommended to change the admin password after first login.")

    pdf.section_title("3.2  Facility Code")
    pdf.body_text(
        "If you are running a single clinic, leave the facility code field empty "
        "(DEFAULT will be used automatically). For multi-facility setups, enter your "
        "assigned facility code. A facility code is a short identifier like 'CLINIC01' "
        "or 'HOSPITAL_A' that links to that facility's data and branding."
    )
    pdf.body_text("You can browse available facilities by clicking the magnifying glass (search) icon next to the facility code field.")

    pdf.section_title("3.3  Switching Between English and Arabic")
    pdf.body_text(
        "On the login page and throughout the application, you will find a language "
        "toggle button. Click it to switch between English and Arabic. The interface "
        "instantly updates all text, labels, and messages to the selected language."
    )

    pdf.section_title("3.4  Password Visibility Toggle")
    pdf.body_text(
        "When typing your password, click the eye icon (show/hide) next to the password "
        "field to reveal or hide the characters. This helps avoid typing errors."
    )

    pdf.section_title("3.5  New User Registration")
    pdf.body_text(
        "New users can register by clicking the 'Register' link on the login page. "
        "Fill in your name, username, password, and select a role. After registration, "
        "an administrator must approve your account before you can log in."
    )

    # ── Chapter 4: Dashboard ──
    pdf.add_page()
    pdf.chapter_title("4", "Dashboard Overview")
    pdf.body_text(
        "After logging in, you will see the main dashboard. This is your central "
        "hub for navigating the system. The dashboard displays:"
    )
    pdf.bullet("Quick statistics: total patients, today's visits, pending investigations")
    pdf.bullet("Search bar to find patients quickly")
    pdf.bullet("Navigation sidebar with links to all sections")
    pdf.bullet("Your facility name and branding at the top")
    pdf.bullet("Language toggle (English / Arabic)")
    pdf.bullet("User profile and logout button")
    pdf.body_text(
        "Use the sidebar menu to navigate between sections: "
        "Patients, Vision Exam, Investigations, Surgery, Prescriptions, Follow-up, and Admin."
    )

    # ── Chapter 5: Patient Management ──
    pdf.add_page()
    pdf.chapter_title("5", "Patient Management")

    pdf.section_title("5.1  Adding a New Patient")
    pdf.step(1, "From the sidebar, click 'Patients' then 'Add New Patient'.")
    pdf.step(2, "Fill in the patient's information:")
    pdf.bullet("Full name (required)")
    pdf.bullet("Date of birth")
    pdf.bullet("Phone number")
    pdf.bullet("Address")
    pdf.bullet("Medical history notes (e.g., diabetes, hypertension, family eye history)")
    pdf.step(3, "Click 'Save' to register the patient.")
    pdf.body_text("The patient will appear in the patient list immediately.")

    pdf.section_title("5.2  Searching for Patients")
    pdf.body_text(
        "Use the search bar on the dashboard or the Patients page. You can search by:"
    )
    pdf.bullet("Patient name (partial matches supported)")
    pdf.bullet("Patient ID")
    pdf.bullet("Phone number")
    pdf.body_text("Results update in real-time as you type.")

    pdf.section_title("5.3  Patient Profile")
    pdf.body_text(
        "Click on a patient's name to open their profile. The profile page shows "
        "all information for that patient, including:"
    )
    pdf.bullet("Personal details and contact information")
    pdf.bullet("Medical history and ocular history")
    pdf.bullet("Vision examination records")
    pdf.bullet("Diagnostic imaging results (OCT, visual fields, fundus)")
    pdf.bullet("Surgery records")
    pdf.bullet("Prescriptions and medications")
    pdf.bullet("Follow-up schedule and recall notes")

    # ── Chapter 6: Vision Examination ──
    pdf.add_page()
    pdf.chapter_title("6", "Vision Examination")

    pdf.section_title("6.1  Recording an Eye Exam")
    pdf.step(1, "From the sidebar, click 'Vision Exam'.")
    pdf.step(2, "Select the patient from the list or search for them.")
    pdf.step(3, "Click 'New Exam' to record a comprehensive eye examination.")
    pdf.step(4, "Enter the examination details:")
    pdf.bullet("Date of examination")
    pdf.bullet("Chief complaint and history of presenting complaint")
    pdf.bullet("Visual acuity (unaided, pinhole, best corrected)")
    pdf.bullet("Refraction (sphere, cylinder, axis) for each eye")
    pdf.bullet("Slit-lamp examination findings")
    pdf.bullet("Dilated fundus examination findings")
    pdf.step(5, "Click 'Save Exam' to record the data.")

    pdf.section_title("6.2  Visual Acuity Testing")
    pdf.body_text(
        "The system supports standard visual acuity recording including Snellen, LogMAR, "
        "and decimal notations. You can record unaided vision, pinhole vision, and best "
        "corrected visual acuity (BCVA) for each eye separately."
    )
    pdf.body_text(
        "Visual acuity is recorded as a fraction (e.g., 20/20, 20/40, 20/200) or "
        "decimal equivalent. The system automatically calculates the LogMAR value."
    )

    pdf.section_title("6.3  IOP & Glaucoma Assessment")
    pdf.body_text(
        "Record intraocular pressure (IOP) measurements for each eye, including the "
        "measurement method (Goldmann applanation, non-contact tonometry, Tonopen). "
        "The system tracks IOP trends over time and flags elevated readings."
    )
    pdf.bullet("IOP values for right eye (OD) and left eye (OS)")
    pdf.bullet("Measurement method and time")
    pdf.bullet("Gonioscopy findings")
    pdf.bullet("Pachymetry (central corneal thickness)")
    pdf.bullet("Optic disc evaluation (cup-to-disc ratio, neuroretinal rim)")
    pdf.body_text(
        "Glaucoma risk assessment is calculated based on IOP, CCT, cup-to-disc ratio, "
        "family history, and age."
    )

    # ── Chapter 7: Diagnostic Investigations ──
    pdf.add_page()
    pdf.chapter_title("7", "Diagnostic Investigations")

    pdf.section_title("7.1  OCT Scans")
    pdf.step(1, "From the sidebar, click 'Investigations' then 'OCT Scan'.")
    pdf.step(2, "Select the patient.")
    pdf.step(3, "Click 'Add OCT Scan'.")
    pdf.step(4, "Select the scan type (e.g., Macular Cube, Optic Disc Cube, Anterior Segment).")
    pdf.step(5, "Enter the findings and measurements:")
    pdf.bullet("Central macular thickness (CMT)")
    pdf.bullet("Retinal nerve fiber layer (RNFL) thickness")
    pdf.bullet("Ganglion cell complex (GCC)")
    pdf.bullet("Cup-to-disc ratio")
    pdf.step(6, "Upload the scan image if available and click 'Save'.")

    pdf.section_title("7.2  Visual Field Testing")
    pdf.body_text(
        "The visual field module records perimetry results for each eye. The system "
        "supports Humphrey, Octopus, and Goldmann visual field formats."
    )
    pdf.step(1, "Go to 'Investigations' -> 'Visual Field'.")
    pdf.step(2, "Select the patient.")
    pdf.step(3, "Enter the test parameters:")
    pdf.bullet("Test strategy (SITA Standard, SITA Fast, Full Threshold)")
    pdf.bullet("Mean deviation (MD)")
    pdf.bullet("Pattern standard deviation (PSD)")
    pdf.bullet("Visual field index (VFI)")
    pdf.bullet("Reliability indices (fixation losses, false positives, false negatives)")
    pdf.step(4, "Click 'Save'.")

    pdf.section_title("7.3  Fundus Photography & Angiography")
    pdf.body_text(
        "Record fundus photography and fluorescein angiography (FA) findings. "
        "The system stores images and allows annotations of pathological findings."
    )
    pdf.bullet("Fundus photos — disc, macula, vessels, periphery")
    pdf.bullet("Fluorescein angiography — filling phases, leakage, staining")
    pdf.bullet("ICG angiography for choroidal pathology")
    pdf.bullet("Autofluorescence imaging")

    # ── Chapter 8: Surgery Management ──
    pdf.add_page()
    pdf.chapter_title("8", "Surgery Management")

    pdf.section_title("8.1  Cataract Surgery")
    pdf.body_text(
        "The cataract surgery module tracks all aspects of surgical planning and "
        "post-operative care for cataract patients."
    )
    pdf.step(1, "From the sidebar, click 'Surgery' -> 'Cataract'.")
    pdf.step(2, "Select the patient.")
    pdf.step(3, "Record pre-operative assessment:")
    pdf.bullet("Biometry measurements (AL, K readings, ACD)")
    pdf.bullet("IOL power calculation and lens selection")
    pdf.bullet("Pre-existing ocular conditions")
    pdf.step(4, "Record intra-operative details:")
    pdf.bullet("Surgery date and surgeon")
    pdf.bullet("Procedure type (Phacoemulsification, ECCE, SICS)")
    pdf.bullet("IOL type and power implanted")
    pdf.bullet("Complications (if any)")
    pdf.step(5, "Record post-operative visits and outcomes:")
    pdf.bullet("Day 1, Week 1, Month 1 follow-up")
    pdf.bullet("BCVA, IOP, corneal status, inflammation")
    pdf.bullet("Posterior capsule status (PCO assessment)")
    pdf.step(6, "Click 'Save Surgery Record'.")

    pdf.section_title("8.2  LASIK & Refractive Surgery")
    pdf.body_text(
        "The refractive surgery module supports LASIK, PRK, SMILE, and ICL procedures. "
        "It tracks pre-operative workup, surgical details, and post-operative outcomes."
    )
    pdf.step(1, "Go to 'Surgery' -> 'Refractive Surgery'.")
    pdf.step(2, "Select the patient.")
    pdf.step(3, "Record pre-operative evaluation:")
    pdf.bullet("Manifest and cycloplegic refraction")
    pdf.bullet("Corneal topography/tomography (Pentacam, Orbscan)")
    pdf.bullet("Pachymetry")
    pdf.bullet("Pupil size (scotopic and photopic)")
    pdf.step(4, "Enter surgical plan and post-operative results:")
    pdf.bullet("Target refraction")
    pdf.bullet("Flap thickness / cap thickness (for SMILE)")
    pdf.bullet("Ablation depth")
    pdf.bullet("Post-op UCVA and refraction at each follow-up")
    pdf.step(5, "Click 'Save'.")

    pdf.section_title("8.3  Glaucoma Surgery")
    pdf.body_text(
        "The glaucoma surgery module covers trabeculectomy, glaucoma drainage devices "
        "(Ahmed, Baerveldt), and minimally invasive glaucoma surgery (MIGS)."
    )
    pdf.bullet("Pre-op medication history and IOP trends")
    pdf.bullet("Surgical technique and intra-operative mitomycin-C use")
    pdf.bullet("Post-op IOP, bleb morphology, and complications")
    pdf.bullet("Needling and medication adjustments")

    # ── Chapter 9: Prescriptions & Medications ──
    pdf.add_page()
    pdf.chapter_title("9", "Prescriptions & Medications")
    pdf.body_text(
        "The prescriptions module manages eye drop regimens, oral medications, and "
        "optical prescriptions (glasses and contact lenses)."
    )
    pdf.step(1, "From the sidebar, click 'Prescriptions'.")
    pdf.step(2, "Select the patient.")
    pdf.step(3, "Choose prescription type:")
    pdf.bullet("Optical prescription: sphere, cylinder, axis, add, prism")
    pdf.bullet("Contact lens: base curve, diameter, power, material")
    pdf.bullet("Medication: drug name, concentration, frequency, duration")
    pdf.step(4, "Enter the details and click 'Save Prescription'.")
    pdf.body_text(
        "The system tracks medication refills, expiry dates, and sends reminders "
        "for patients on chronic therapy (e.g., glaucoma drops)."
    )

    # ── Chapter 10: Follow-up & Recall ──
    pdf.add_page()
    pdf.chapter_title("10", "Follow-up & Recall Scheduling")
    pdf.body_text(
        "The follow-up module helps schedule and track patient return visits. "
        "This is essential for chronic eye conditions requiring long-term monitoring."
    )
    pdf.step(1, "From the sidebar, click 'Follow-up'.")
    pdf.step(2, "Select the patient.")
    pdf.step(3, "Set the follow-up interval:")
    pdf.bullet("Glaucoma: 3-6 months (based on risk stratification)")
    pdf.bullet("Diabetic retinopathy: 6-12 months")
    pdf.bullet("AMD: monthly or as required for anti-VEGF therapy")
    pdf.bullet("Post-operative: 1 day, 1 week, 1 month, 3 months")
    pdf.step(4, "The dashboard displays upcoming follow-ups and overdue patients.")
    pdf.body_text(
        "Automated recall notifications can be generated for patients who miss "
        "their scheduled follow-up appointments."
    )

    # ── Chapter 11: Admin Panel ──
    pdf.add_page()
    pdf.chapter_title("11", "Admin Panel")
    pdf.body_text("The Admin panel is accessible to users with the Admin role.")

    pdf.section_title("11.1  User Management")
    pdf.body_text(
        "Administrators can manage user accounts:"
    )
    pdf.bullet("View all registered users")
    pdf.bullet("Approve or reject new user registrations")
    pdf.bullet("Edit user roles (Admin, Doctor, Nurse, Receptionist)")
    pdf.bullet("Deactivate or delete user accounts")
    pdf.step(1, "From the sidebar, click 'Admin' then 'User Management'.")
    pdf.step(2, "Pending users appear with an 'Approve' button.")
    pdf.step(3, "Click 'Approve' to grant access, or 'Reject' to deny.")

    pdf.section_title("11.2  Facility Management & Branding")
    pdf.body_text(
        "Each facility can customize its branding. This controls what patients see "
        "when they log in:"
    )
    pdf.bullet("Clinic Name: Displayed in the login box, sidebar, and footer")
    pdf.bullet("Support Phone: Displayed in the login box and footer")
    pdf.bullet("Clinic Logo: Upload a custom image (JPG/PNG) displayed on the login page and sidebar")
    pdf.step(1, "Go to Admin -> Facility Management -> Clinic Branding.")
    pdf.step(2, "Enter the clinic name and support phone number.")
    pdf.step(3, "Click 'Choose File' to upload a logo image.")
    pdf.step(4, "Click 'Save Branding' to update.")
    pdf.body_text("Changes take effect immediately. Each facility sees only its own branding.")

    # ── Chapter 12: Troubleshooting ──
    pdf.add_page()
    pdf.chapter_title("12", "Troubleshooting")

    pdf.section_title("Application does not start")
    pdf.bullet("Ensure you have Python 3.8+ installed (if running from source)")
    pdf.bullet("Check that port 5000 is not in use by another application")
    pdf.bullet("On Windows, run start.bat as Administrator")
    pdf.bullet("On Linux/macOS, ensure the start.sh file has execute permissions (chmod +x start.sh)")

    pdf.section_title("Browser does not open automatically")
    pdf.body_text("Manually open your browser and go to http://localhost:5000/dashboard")

    pdf.section_title("Cannot log in")
    pdf.bullet("Check that Caps Lock is off")
    pdf.bullet("Use the default credentials: admin / admin123")
    pdf.bullet("If you registered a new account, ask an administrator to approve it")
    pdf.bullet("Verify the facility code is correct")

    pdf.section_title("Language not switching properly")
    pdf.body_text("Click the language toggle button again. If the issue persists, refresh the page (F5).")

    # ── Chapter 13: Support ──
    pdf.add_page()
    pdf.chapter_title("13", "Support")
    pdf.body_text("For technical support, questions, or feedback:")
    pdf.bullet("Developer: Karim Abdelaziz")
    pdf.bullet("Phone: 00201029927276")
    pdf.body_text("We welcome your feedback to help improve the system.")

    # ── Save ──
    out_path = os.path.join(OUT_DIR, "ECMS_User_Manual_EN.pdf")
    pdf.output(out_path)
    return out_path


def build_arabic():
    pdf = ArabicManual()
    pdf.set_title("نظام إدارة العيون — دليل المستخدم")
    pdf.set_author("كريم عبد العزيز")

    # ── Cover Page ──
    pdf.add_page()
    pdf.ln(50)
    pdf.set_font("DroidKufi", "B", 26)
    pdf.set_text_color(25, 60, 120)
    pdf.cell(0, 15, "نظام إدارة العيون", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 15, "عيادة العيون", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)
    pdf.set_font("DroidKufi", "", 14)
    pdf.set_text_color(80, 80, 80)
    pdf.cell(0, 10, "دليل المستخدم", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(20)
    pdf.set_font("DroidKufi", "", 11)
    pdf.set_text_color(120, 120, 120)
    pdf.cell(0, 8, "إعداد: كريم عبد العزيز", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 8, "الدعم الفني: 00201029927276", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)
    pdf.set_font("DroidKufi", "", 9)
    pdf.cell(0, 8, "الإصدار 2.0.0", align="C", new_x="LMARGIN", new_y="NEXT")

    # ── Table of Contents ──
    pdf.add_page()
    pdf.set_font("DroidKufi", "B", 18)
    pdf.set_text_color(25, 60, 120)
    pdf.cell(0, 14, "المحتويات", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    toc = [
        "مقدمة",
        "بدء الاستخدام",
        "تسجيل الدخول وإعدادات اللغة",
        "نظرة عامة على لوحة التحكم",
        "إدارة المرضى",
        "فحص العيون",
        "الفحوصات التشخيصية",
        "إدارة الجراحات",
        "الوصفات الطبية والأدوية",
        "جدولة المتابعة والتذكير",
        "لوحة الإدارة",
        "حل المشكلات",
        "الدعم الفني",
    ]
    for i, title in enumerate(toc, 1):
        pdf.set_font("DroidKufi", "", 10)
        pdf.set_text_color(30, 30, 30)
        pdf.set_x(12)
        pdf.cell(0, 7, f"{i}   {title}", new_x="LMARGIN", new_y="NEXT")

    # ── Chapter 1 ──
    pdf.add_page()
    pdf.chapter_title("1", "مقدمة")
    pdf.body_text(
        "نظام إدارة العيون (ECMS) هو تطبيق برمجي شامل مصمم لعيادات العيون "
        "ومستشفيات العيون. يوفر إدارة متكاملة لرعاية المرضى بدءًا من "
        "التسجيل مرورًا بفحص العيون والتصوير التشخيصي والتخطيط للجراحات والمتابعة."
    )
    pdf.body_text(
        "النظام ثنائي اللغة (الإنجليزية والعربية) مع دعم كامل للكتابة من اليمين إلى اليسار، "
        "ويعمل بدون اتصال بالإنترنت باستخدام قاعدة بيانات محلية، ويمكن تشغيله من ذاكرة USB "
        "بدون الحاجة إلى تثبيت. يدعم النظام عدة منشآت (عيادات أو مستشفيات) مع بيانات معزولة "
        "وهوية بصرية مستقلة (الاسم والشعار ورقم الدعم)."
    )
    pdf.body_text("الميزات الرئيسية:")
    pdf.bullet("تسجيل المرضى وإدارة الملفات الشاملة")
    pdf.bullet("تسجيل فحص العيون (حدة الإبصار، قياس النظر، ضغط العين)")
    pdf.bullet("إدارة التصوير التشخيصي (OCT، مجال الإبصار، قاع العين)")
    pdf.bullet("إدارة الجراحات (المياه البيضاء، الليزك، الجلوكوما)")
    pdf.bullet("الوصفات الطبية وتتبع الأدوية")
    pdf.bullet("جدولة المتابعة والتذكير")
    pdf.bullet("واجهة ثنائية اللغة (إنجليزي / عربي)")
    pdf.bullet("دعم عدة منشآت مع هوية بصرية مستقلة")
    pdf.bullet("يعمل بدون إنترنت")
    pdf.bullet("قابل للنقل عبر USB بدون تثبيت")

    # ── Chapter 2 ──
    pdf.add_page()
    pdf.chapter_title("2", "بدء الاستخدام")

    pdf.section_title("المتطلبات")
    pdf.bullet("نظام التشغيل: ويندوز 10/11، لينكس، أو ماك")
    pdf.bullet("الذاكرة: 4 جيجابايت كحد أدنى، 8 جيجابايت موصى به")
    pdf.bullet("مساحة التخزين: 200 ميجابايت")
    pdf.bullet("دقة الشاشة: 1280 × 720 أو أعلى")
    pdf.bullet("لا يحتاج اتصال بالإنترنت للاستخدام اليومي")

    pdf.section_title("كيفية تشغيل التطبيق")
    pdf.step(1, "أدخل ذاكرة USB في جهاز الكمبيوتر.")
    pdf.step(2, "افتح المجلد وابحث عن ملف التشغيل:")
    pdf.bullet("ويندوز: اضغط مرتين على start.bat")
    pdf.bullet("لينكس: اضغط مرتين على start.sh أو شغّل bash start.sh في الطرفية")
    pdf.bullet("ماك: شغّل bash start.sh في الطرفية")
    pdf.step(3, "انتظر حتى يتم تحميل التطبيق. سيفتح المتصفح تلقائيًا.")
    pdf.step(4, "يفتح النظام على الرابط: http://localhost:5000/dashboard")
    pdf.note_box("إذا لم يفتح المتصفح تلقائيًا، افتح المتصفح يدويًا واذهب إلى http://localhost:5000/dashboard")

    # ── Chapter 3 ──
    pdf.add_page()
    pdf.chapter_title("3", "تسجيل الدخول وإعدادات اللغة")

    pdf.section_title("بيانات الدخول الافتراضية")
    pdf.body_text("في أول استخدام، سجل الدخول بحساب المدير الافتراضي:")
    pdf.bullet("اسم المستخدم: admin")
    pdf.bullet("كلمة المرور: admin123")
    pdf.body_text("يوصى بتغيير كلمة مرور المدير بعد أول تسجيل دخول.")

    pdf.section_title("رمز المنشأة")
    pdf.body_text(
        "إذا كنت تدير عيادة واحدة، اترك حقل رمز المنشأة فارغًا (سيتم استخدام "
        "DEFAULT تلقائيًا). في حالة وجود عدة منشآت، أدخل رمز المنشأة الخاص بك. "
        "رمز المنشأة هو معرف قصير مثل 'CLINIC01' أو 'HOSPITAL_A' يربط ببيانات "
        "وهوية تلك المنشأة."
    )
    pdf.body_text("يمكنك تصفح المنشآت المتاحة بالضغط على أيقونة البحث بجانب حقل رمز المنشأة.")

    pdf.section_title("التبديل بين الإنجليزية والعربية")
    pdf.body_text(
        "في صفحة تسجيل الدخول وفي جميع أنحاء التطبيق، ستجد زر تبديل اللغة. "
        "اضغط عليه للتبديل بين الإنجليزية والعربية. يتم تحديث الواجهة فورًا."
    )

    pdf.section_title("إظهار / إخفاء كلمة المرور")
    pdf.body_text(
        "عند كتابة كلمة المرور، اضغط على أيقونة العين بجانب حقل كلمة المرور "
        "لإظهار أو إخفاء الأحرف. هذا يساعد في تجنب أخطاء الكتابة."
    )

    pdf.section_title("تسجيل مستخدم جديد")
    pdf.body_text(
        "يمكن للمستخدمين الجدد التسجيل بالضغط على رابط 'تسجيل' في صفحة الدخول. "
        "املأ الاسم واسم المستخدم وكلمة المرور واختر الدور. بعد التسجيل، يجب "
        "أن يوافق المدير على الحساب قبل أن تتمكن من تسجيل الدخول."
    )

    # ── Chapter 4 ──
    pdf.add_page()
    pdf.chapter_title("4", "نظرة عامة على لوحة التحكم")
    pdf.body_text(
        "بعد تسجيل الدخول، ستظهر لوحة التحكم الرئيسية. هذه هي مركزك الرئيسي "
        "للتنقل في النظام. تعرض لوحة التحكم:"
    )
    pdf.bullet("إحصائيات سريعة: إجمالي المرضى، زيارات اليوم، الفحوصات المعلقة")
    pdf.bullet("شريط بحث للعثور على المرضى بسرعة")
    pdf.bullet("قائمة جانبية للتنقل مع روابط لجميع الأقسام")
    pdf.bullet("اسم المنشأة والهوية البصرية في الأعلى")
    pdf.bullet("زر تبديل اللغة (إنجليزي / عربي)")
    pdf.bullet("ملف المستخدم وزر تسجيل الخروج")
    pdf.body_text(
        "استخدم القائمة الجانبية للتنقل بين الأقسام: المرضى، فحص العيون، "
        "الفحوصات التشخيصية، الجراحات، الوصفات الطبية، المتابعة، والإدارة."
    )

    # ── Chapter 5 ──
    pdf.add_page()
    pdf.chapter_title("5", "إدارة المرضى")

    pdf.section_title("إضافة مريض جديد")
    pdf.step(1, "من القائمة الجانبية، اضغط 'المرضى' ثم 'إضافة مريض جديد'.")
    pdf.step(2, "املأ بيانات المريض:")
    pdf.bullet("الاسم الكامل (مطلوب)")
    pdf.bullet("تاريخ الميلاد")
    pdf.bullet("رقم الهاتف")
    pdf.bullet("العنوان")
    pdf.bullet("ملاحظات التاريخ المرضي (مثل السكري، الضغط، تاريخ العيون العائلي)")
    pdf.step(3, "اضغط 'حفظ' لتسجيل المريض.")
    pdf.body_text("سيظهر المريض في قائمة المرضى فورًا.")

    pdf.section_title("البحث عن مريض")
    pdf.body_text("استخدم شريط البحث في لوحة التحكم أو صفحة المرضى. يمكنك البحث بـ:")
    pdf.bullet("اسم المريض (يدعم البحث الجزئي)")
    pdf.bullet("رقم المريض")
    pdf.bullet("رقم الهاتف")
    pdf.body_text("يتم تحديث النتائج فورًا أثناء الكتابة.")

    pdf.section_title("ملف المريض")
    pdf.body_text(
        "اضغط على اسم المريض لفتح ملفه. تظهر صفحة الملف جميع معلومات المريض:"
    )
    pdf.bullet("البيانات الشخصية ومعلومات الاتصال")
    pdf.bullet("التاريخ المرضي وتاريخ العيون")
    pdf.bullet("سجلات فحص العيون")
    pdf.bullet("نتائج التصوير التشخيصي (OCT، مجال الإبصار، قاع العين)")
    pdf.bullet("سجلات الجراحات")
    pdf.bullet("الوصفات الطبية والأدوية")
    pdf.bullet("جدول المتابعة وملاحظات التذكير")

    # ── Chapter 6 ──
    pdf.add_page()
    pdf.chapter_title("6", "فحص العيون")

    pdf.section_title("تسجيل فحص عيون")
    pdf.step(1, "من القائمة الجانبية، اضغط 'فحص العيون'.")
    pdf.step(2, "اختر المريض من القائمة أو ابحث عنه.")
    pdf.step(3, "اضغط 'فحص جديد' لتسجيل فحص شامل للعيون.")
    pdf.step(4, "أدخل تفاصيل الفحص:")
    pdf.bullet("تاريخ الفحص")
    pdf.bullet("الشكوى الرئيسية وتاريخ المرض الحالي")
    pdf.bullet("حدة الإبصار (بدون تصحيح، ثقب، أفضل تصحيح)")
    pdf.bullet("قياس النظر (الاستدارة، الأسطوانة، المحور) لكل عين")
    pdf.bullet("نتائج فحص المصباح الشقي")
    pdf.bullet("نتائج فحص قاع العين بعد التوسيع")
    pdf.step(5, "اضغط 'حفظ الفحص' لتسجيل البيانات.")

    pdf.section_title("اختبار حدة الإبصار")
    pdf.body_text(
        "يدعم النظام تسجيل حدة الإبصار بمعايير سنيلين ولوجمار والأرقام العشرية. "
        "يمكن تسجيل الرؤية بدون تصحيح والرؤية بثقب الإبرة وأفضل رؤية مصححة لكل عين على حدة."
    )
    pdf.body_text(
        "تُسجل حدة الإبصار ككسر (مثل 20/20، 20/40، 20/200) أو معادلها العشري. "
        "يحسب النظام قيمة لوجمار تلقائيًا."
    )

    pdf.section_title("قياس ضغط العين وتقييم الجلوكوما")
    pdf.body_text(
        "سجل قياسات ضغط العين (IOP) لكل عين، مع طريقة القياس "
        "(تطبيقة غولدمان، مقياس التوتر اللاتلامسي، تونوبين). "
        "يتتبع النظام اتجاهات ضغط العين بمرور الوقت ويضع علامات على القراءات المرتفعة."
    )
    pdf.bullet("قيم ضغط العين للعين اليمنى (OD) والعين اليسرى (OS)")
    pdf.bullet("طريقة القياس والوقت")
    pdf.bullet("نتائج تنظير الزاوية (غونيوسكوبي)")
    pdf.bullet("قياس سمك القرنية (Pachymetry)")
    pdf.bullet("تقييم القرص البصري (نسبة الكأس إلى القرص، حافة العصب)")
    pdf.body_text(
        "يتم حساب تقييم خطر الجلوكوما بناءً على ضغط العين وسمك القرنية "
        "ونسبة الكأس إلى القرص والتاريخ العائلي والعمر."
    )

    # ── Chapter 7 ──
    pdf.add_page()
    pdf.chapter_title("7", "الفحوصات التشخيصية")

    pdf.section_title("فحص التصوير المقطعي البصري (OCT)")
    pdf.step(1, "من القائمة الجانبية، اضغط 'الفحوصات' ثم 'OCT'.")
    pdf.step(2, "اختر المريض.")
    pdf.step(3, "اضغط 'إضافة فحص OCT'.")
    pdf.step(4, "اختر نوع الفحص (مثل مكعب البقعة، مكعب القرص البصري، الجزء الأمامي).")
    pdf.step(5, "أدخل النتائج والقياسات:")
    pdf.bullet("سمك البقعة المركزي (CMT)")
    pdf.bullet("سمك طبقة الألياف العصبية الشبكية (RNFL)")
    pdf.bullet("مركب الخلايا العقدية (GCC)")
    pdf.bullet("نسبة الكأس إلى القرص")
    pdf.step(6, "ارفع صورة الفحص إن وجدت واضغط 'حفظ'.")

    pdf.section_title("اختبار مجال الإبصار")
    pdf.body_text(
        "وحدة مجال الإبصار تسجل نتائج قياس المحيط (بيريمتري) لكل عين. "
        "يدعم النظام تنسيقات همفري وأوكتوبوس وغولدمان."
    )
    pdf.step(1, "اذهب إلى 'الفحوصات' ← 'مجال الإبصار'.")
    pdf.step(2, "اختر المريض.")
    pdf.step(3, "أدخل معايير الاختبار:")
    pdf.bullet("استراتيجية الاختبار (SITA Standard، SITA Fast، Full Threshold)")
    pdf.bullet("متوسط الانحراف (MD)")
    pdf.bullet("الانحراف المعياري للنمط (PSD)")
    pdf.bullet("مؤشر مجال الإبصار (VFI)")
    pdf.bullet("مؤشرات الموثوقية (فقدان التثبيت، الإيجابيات الكاذبة، السلبيات الكاذبة)")
    pdf.step(4, "اضغط 'حفظ'.")

    pdf.section_title("تصوير قاع العين وتصوير الأوعية")
    pdf.body_text(
        "سجل نتائج تصوير قاع العين وتصوير الأوعية بالفلوريسين (FA). "
        "يخزن النظام الصور ويسمح بتعليق النتائج المرضية."
    )
    pdf.bullet("صور قاع العين — القرص، البقعة، الأوعية، المحيط")
    pdf.bullet("تصوير الأوعية بالفلوريسين — مراحل الامتلاء، التسريب، التصبغ")
    pdf.bullet("تصوير الأوعية بـ ICG لأمراض المشيمية")
    pdf.bullet("التصوير الذاتي الفلوريسنت (Autofluorescence)")

    # ── Chapter 8 ──
    pdf.add_page()
    pdf.chapter_title("8", "إدارة الجراحات")

    pdf.section_title("جراحة المياه البيضاء (الكاتاراكت)")
    pdf.body_text(
        "وحدة جراحة المياه البيضاء تتبع جميع جوانب التخطيط الجراحي "
        "والرعاية بعد العملية لمرضى الكاتاراكت."
    )
    pdf.step(1, "من القائمة الجانبية، اضغط 'الجراحات' ← 'المياه البيضاء'.")
    pdf.step(2, "اختر المريض.")
    pdf.step(3, "سجل التقييم قبل الجراحة:")
    pdf.bullet("قياسات البيومتري (طول العين، قراءات القرنية، عمق الغرفة الأمامية)")
    pdf.bullet("حساب قوة العدسة واختيار العدسة")
    pdf.bullet("الحالات العينية الموجودة مسبقًا")
    pdf.step(4, "سجل تفاصيل العملية:")
    pdf.bullet("تاريخ الجراحة والجراح")
    pdf.bullet("نوع العملية (استحلاب العدسة، استخراج خارج المحفظة)")
    pdf.bullet("نوع العدسة وقوتها المزروعة")
    pdf.bullet("المضاعفات (إن وجدت)")
    pdf.step(5, "سجل زيارات المتابعة والنتائج:")
    pdf.bullet("متابعة اليوم الأول والأسبوع الأول والشهر الأول")
    pdf.bullet("أفضل رؤية مصححة وضغط العين وحالة القرنية والالتهاب")
    pdf.bullet("حالة المحفظة الخلفية (تقييم العتامة)")
    pdf.step(6, "اضغط 'حفظ سجل الجراحة'.")

    pdf.section_title("الليزك وجراحات تصحيح النظر")
    pdf.body_text(
        "وحدة جراحات تصحيح النظر تدعم الليزك وPRK وSMILE وزراعة العدسات (ICL). "
        "تتابع الفحوصات قبل العملية والتفاصيل الجراحية والنتائج بعد العملية."
    )
    pdf.step(1, "اذهب إلى 'الجراحات' ← 'جراحات تصحيح النظر'.")
    pdf.step(2, "اختر المريض.")
    pdf.step(3, "سجل التقييم قبل العملية:")
    pdf.bullet("قياس النظر بالمنظار وبعد التوسيع")
    pdf.bullet("تخطيط / تموج القرنية (Pentacam، Orbscan)")
    pdf.bullet("قياس سمك القرنية")
    pdf.bullet("حجم الحدقة (في الضوء الخافت والضوء الساطع)")
    pdf.step(4, "أدخل خطة الجراحة والنتائج بعد العملية:")
    pdf.bullet("هدف تصحيح النظر")
    pdf.bullet("سمك الطبقة (لـ LASIK) / سمك الغطاء (لـ SMILE)")
    pdf.bullet("عمق الكشط")
    pdf.bullet("الرؤية غير المصححة وقياس النظر بعد العملية في كل متابعة")
    pdf.step(5, "اضغط 'حفظ'.")

    pdf.section_title("جراحة الجلوكوما")
    pdf.body_text(
        "وحدة جراحة الجلوكوما تشمل عملية التربيق (Trabeculectomy) وأجهزة تصريف الجلوكوما "
        "(أحمد، بايرفيلدت) وجراحات الجلوكوما طفيفة التوغل (MIGS)."
    )
    pdf.bullet("تاريخ الأدوية قبل الجراحة واتجاهات ضغط العين")
    pdf.bullet("تقنية الجراحة واستخدام الميتومايسين-سي أثناء العملية")
    pdf.bullet("ضغط العين بعد العملية وشكل الفقاعة الترشيحية والمضاعفات")
    pdf.bullet("الإبر وتعديلات الأدوية")

    # ── Chapter 9 ──
    pdf.add_page()
    pdf.chapter_title("9", "الوصفات الطبية والأدوية")
    pdf.body_text(
        "وحدة الوصفات الطبية تدير قطرات العيون والأدوية الفموية "
        "ووصفات النظارات الطبية والعدسات اللاصقة."
    )
    pdf.step(1, "من القائمة الجانبية، اضغط 'الوصفات الطبية'.")
    pdf.step(2, "اختر المريض.")
    pdf.step(3, "اختر نوع الوصفة:")
    pdf.bullet("وصفة نظر: الاستدارة، الأسطوانة، المحور، الإضافة (add)، المنشور")
    pdf.bullet("عدسات لاصقة: نصف القطر القاعدي، القطر، القوة، المادة")
    pdf.bullet("أدوية: اسم الدواء، التركيز، التكرار، المدة")
    pdf.step(4, "أدخل التفاصيل واضغط 'حفظ الوصفة'.")
    pdf.body_text(
        "يتتبع النظام إعادة صرف الأدوية وتواريخ انتهاء الصلاحية ويرسل تذكيرات "
        "للمرضى الذين يتلقون علاجًا مزمنًا (مثل قطرات الجلوكوما)."
    )

    # ── Chapter 10 ──
    pdf.add_page()
    pdf.chapter_title("10", "جدولة المتابعة والتذكير")
    pdf.body_text(
        "وحدة المتابعة تساعد في جدولة وتتبع زيارات عودة المرضى. "
        "هذا ضروري لأمراض العيون المزمنة التي تتطلب مراقبة طويلة المدى."
    )
    pdf.step(1, "من القائمة الجانبية، اضغط 'المتابعة'.")
    pdf.step(2, "اختر المريض.")
    pdf.step(3, "حدد فترة المتابعة:")
    pdf.bullet("الجلوكوما: 3-6 أشهر (حسب تصنيف المخاطر)")
    pdf.bullet("اعتلال الشبكية السكري: 6-12 شهرًا")
    pdf.bullet("الضمور البقعي: شهريًا أو حسب الحاجة للعلاج بمضادات VEGF")
    pdf.bullet("بعد العملية: يوم واحد، أسبوع، شهر، 3 أشهر")
    pdf.step(4, "تعرض لوحة التحكم المواعيد القادمة والمرضى المتأخرين.")
    pdf.body_text(
        "يمكن إنشاء إشعارات تذكير تلقائية للمرضى الذين فاتتهم مواعيد المتابعة."
    )

    # ── Chapter 11 ──
    pdf.add_page()
    pdf.chapter_title("11", "لوحة الإدارة")
    pdf.body_text("لوحة الإدارة متاحة للمستخدمين بدور المدير.")

    pdf.section_title("إدارة المستخدمين")
    pdf.body_text("يمكن للمديرين إدارة حسابات المستخدمين:")
    pdf.bullet("عرض جميع المستخدمين المسجلين")
    pdf.bullet("الموافقة على تسجيلات المستخدمين الجدد أو رفضها")
    pdf.bullet("تعديل أدوار المستخدمين (مدير، طبيب، ممرضة، استقبال)")
    pdf.bullet("إلغاء تنشيط أو حذف حسابات المستخدمين")
    pdf.step(1, "من القائمة الجانبية، اضغط 'الإدارة' ثم 'إدارة المستخدمين'.")
    pdf.step(2, "يظهر المستخدمون المعلقون مع زر 'موافقة'.")
    pdf.step(3, "اضغط 'موافقة' لمنح الوصول أو 'رفض' للحرمان.")

    pdf.section_title("إدارة المنشأة والهوية البصرية")
    pdf.body_text("يمكن لكل منشأة تخصيص هويتها البصرية. هذا يتحكم في ما يراه المستخدمون:")
    pdf.bullet("اسم العيادة: يظهر في شاشة الدخول والقائمة الجانبية والتذييل")
    pdf.bullet("رقم الدعم: يظهر في شاشة الدخول والتذييل")
    pdf.bullet("شعار العيادة: يمكن رفع صورة مخصصة (JPG/PNG) تظهر في شاشة الدخول والقائمة الجانبية")
    pdf.step(1, "اذهب إلى الإدارة ← إدارة المنشآت ← الهوية البصرية للعيادة.")
    pdf.step(2, "أدخل اسم العيادة ورقم الدعم.")
    pdf.step(3, "اضغط 'اختيار ملف' لرفع شعار.")
    pdf.step(4, "اضغط 'حفظ' لتحديث الهوية.")
    pdf.body_text("تصبح التغييرات سارية المفعول فورًا. كل منشأة ترى هويتها فقط.")

    # ── Chapter 12 ──
    pdf.add_page()
    pdf.chapter_title("12", "حل المشكلات")

    pdf.section_title("التطبيق لا يعمل")
    pdf.bullet("تأكد من تثبيت بايثون 3.8+ (إذا كان التشغيل من المصدر)")
    pdf.bullet("تأكد أن المنفذ 5000 غير مستخدم من تطبيق آخر")
    pdf.bullet("في ويندوز، شغّل start.bat كمسؤول")
    pdf.bullet("في لينكس/ماك، تأكد من صلاحيات التنفيذ لـ start.sh (chmod +x start.sh)")

    pdf.section_title("المتصفح لا يفتح تلقائيًا")
    pdf.body_text("افتح المتصفح يدويًا واذهب إلى http://localhost:5000/dashboard")

    pdf.section_title("لا يمكن تسجيل الدخول")
    pdf.bullet("تأكد أن Caps Lock غير مفعل")
    pdf.bullet("استخدم بيانات الدخول الافتراضية: admin / admin123")
    pdf.bullet("إذا سجلت حسابًا جديدًا، اطلب من المدير الموافقة عليه")
    pdf.bullet("تأكد من صحة رمز المنشأة")

    pdf.section_title("اللغة لا تعمل بشكل صحيح")
    pdf.body_text("اضغط على زر تبديل اللغة مرة أخرى. إذا استمرت المشكلة، حدّث الصفحة (F5).")

    # ── Chapter 13 ──
    pdf.add_page()
    pdf.chapter_title("13", "الدعم الفني")
    pdf.body_text("للدعم الفني والاستفسارات:")
    pdf.bullet("المطور: كريم عبد العزيز")
    pdf.bullet("الهاتف: 00201029927276")
    pdf.body_text("نرحب بملاحظاتكم للمساعدة في تطوير النظام.")

    out_path = os.path.join(OUT_DIR, "ECMS_User_Manual_AR.pdf")
    pdf.output(out_path)
    return out_path


if __name__ == "__main__":
    en_path = build_english()
    ar_path = build_arabic()
    print(f"English: {en_path}")
    print(f"Arabic:  {ar_path}")
