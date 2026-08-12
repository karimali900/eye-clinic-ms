# Eye Examination Data Collection Layer

import os
import json
import glob
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict


@dataclass
class EyeExamData:
    patient_id: str
    age: int
    visual_acuity_right: float
    visual_acuity_left: float
    intraocular_pressure_right: float
    intraocular_pressure_left: float
    corneal_thickness_right: float
    corneal_thickness_left: float
    cup_disc_ratio_right: float
    cup_disc_ratio_left: float
    axial_length_right: float
    axial_length_left: float
    blood_glucose: float
    blood_pressure_systolic: int
    blood_pressure_diastolic: int
    family_history_glaucoma: bool = False
    family_history_macular_degeneration: bool = False
    smoking_status: int = 0
    diagnosed_glaucoma: bool = False
    diagnosed_cataract: bool = False
    diagnosed_diabetic_retinopathy: bool = False
    diagnosed_macular_degeneration: bool = False
    notes: str = ""
    recorded_at: Optional[str] = None

    def __post_init__(self):
        if self.recorded_at is None:
            self.recorded_at = datetime.now().isoformat()


@dataclass
class SurgeryData:
    patient_id: str
    surgery_type: str
    eye_side: str
    preop_visual_acuity: float
    preop_intraocular_pressure: float
    corneal_thickness: float
    axial_length: float
    diabetes: bool = False
    hypertension: bool = False
    smoking_status: int = 0
    prior_eye_surgery: bool = False
    glaucoma_history: bool = False
    macular_degeneration_history: bool = False
    complications: str = ""
    outcome: str = ""
    notes: str = ""
    performed_at: Optional[str] = None
    recorded_at: Optional[str] = None

    def __post_init__(self):
        if self.recorded_at is None:
            self.recorded_at = datetime.now().isoformat()


@dataclass
class VisualFieldData:
    patient_id: str
    eye_side: str
    mean_deviation: float
    pattern_standard_deviation: float
    visual_field_index: float
    glaucoma_hemifield_test: str
    test_duration_seconds: int = 0
    fixation_losses: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    reliability: str = "good"
    notes: str = ""
    recorded_at: Optional[str] = None

    def __post_init__(self):
        if self.recorded_at is None:
            self.recorded_at = datetime.now().isoformat()


@dataclass
class OCTScanData:
    patient_id: str
    eye_side: str
    scan_type: str
    rnfl_thickness_global: float
    rnfl_thickness_superior: float
    rnfl_thickness_inferior: float
    rnfl_thickness_nasal: float
    rnfl_thickness_temporal: float
    ganglion_cell_complex: float
    cup_volume: float = 0.0
    rim_area: float = 0.0
    disc_area: float = 0.0
    signal_strength: int = 10
    notes: str = ""
    recorded_at: Optional[str] = None

    def __post_init__(self):
        if self.recorded_at is None:
            self.recorded_at = datetime.now().isoformat()


class DataCollector:
    def __init__(self, base_dir: str = "data"):
        self.base_dir = base_dir
        os.makedirs(f"{base_dir}/exams", exist_ok=True)
        os.makedirs(f"{base_dir}/surgeries", exist_ok=True)
        os.makedirs(f"{base_dir}/visual_fields", exist_ok=True)
        os.makedirs(f"{base_dir}/oct_scans", exist_ok=True)

    def save_exam(self, data: EyeExamData) -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"{self.base_dir}/exams/exam_{data.patient_id}_{ts}.json"
        with open(path, 'w') as f:
            json.dump(asdict(data), f, default=str, indent=2)
        return path

    def save_surgery(self, data: SurgeryData) -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"{self.base_dir}/surgeries/surgery_{data.patient_id}_{ts}.json"
        with open(path, 'w') as f:
            json.dump(asdict(data), f, default=str, indent=2)
        return path

    def save_visual_field(self, data: VisualFieldData) -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"{self.base_dir}/visual_fields/vf_{data.patient_id}_{ts}.json"
        with open(path, 'w') as f:
            json.dump(asdict(data), f, default=str, indent=2)
        return path

    def save_oct_scan(self, data: OCTScanData) -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = f"{self.base_dir}/oct_scans/oct_{data.patient_id}_{ts}.json"
        with open(path, 'w') as f:
            json.dump(asdict(data), f, default=str, indent=2)
        return path

    def get_patient_exams(self, patient_id: str) -> pd.DataFrame:
        records = []
        for f in glob.glob(f"{self.base_dir}/exams/exam_{patient_id}_*.json"):
            with open(f) as fp:
                records.append(json.load(fp))
        return pd.DataFrame(records) if records else pd.DataFrame()

    def get_patient_surgeries(self, patient_id: str) -> pd.DataFrame:
        records = []
        for f in glob.glob(f"{self.base_dir}/surgeries/surgery_{patient_id}_*.json"):
            with open(f) as fp:
                records.append(json.load(fp))
        return pd.DataFrame(records) if records else pd.DataFrame()

    def get_patient_visual_fields(self, patient_id: str) -> pd.DataFrame:
        records = []
        for f in glob.glob(f"{self.base_dir}/visual_fields/vf_{patient_id}_*.json"):
            with open(f) as fp:
                records.append(json.load(fp))
        return pd.DataFrame(records) if records else pd.DataFrame()

    def get_patient_oct_scans(self, patient_id: str) -> pd.DataFrame:
        records = []
        for f in glob.glob(f"{self.base_dir}/oct_scans/oct_{patient_id}_*.json"):
            with open(f) as fp:
                records.append(json.load(fp))
        return pd.DataFrame(records) if records else pd.DataFrame()
