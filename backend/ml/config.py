"""Central ML configuration: paths, feature schema and constants.

Shared by the training pipeline, the API and the tests so everything agrees on
a single feature schema. Numeric limits follow the observed training range
(rounded outward); the API rejects inputs outside them instead of extrapolating.
"""
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ML_DIR.parent
DATA_PATH = BACKEND_DIR / "data" / "heart_disease_large.csv"
ARTIFACTS_DIR = ML_DIR / "artifacts"
BASELINE_DIR = ARTIFACTS_DIR / "baseline"
REGISTRY_PATH = ARTIFACTS_DIR / "registry.json"

TARGET_COLUMN = "heart_disease"
POSITIVE_CLASS = 1
RANDOM_STATE = 42
TEST_SIZE = 0.2
MIN_RECORDS_REQUIRED = 50_000

BINARY_FEATURES = ["sex", "fasting_blood_sugar", "exercise_induced_angina", "smoking",
                   "alcohol_consumption", "family_history", "diabetes", "hypertension", "previous_mi"]
NOMINAL_FEATURES = ["chest_pain_type", "rest_ecg", "st_slope"]
NUMERIC_FEATURES = ["age", "resting_bp", "cholesterol", "max_heart_rate", "st_depression",
                    "bmi", "physical_activity", "stress_level"]
# Order matters: the saved baseline pipeline expects exactly this column order.
ALL_FEATURES = BINARY_FEATURES + NOMINAL_FEATURES + NUMERIC_FEATURES

YN = {0: "No", 1: "Yes"}
FEATURE_METADATA = {
    "age": {"label": "Age", "unit": "years", "type": "numeric", "min": 20, "max": 80, "step": 1,
            "help": "Your age in completed years."},
    "sex": {"label": "Sex", "type": "binary", "values": {0: "Female", 1: "Male"},
            "help": "Sex recorded in the training data."},
    "chest_pain_type": {"label": "Chest pain type", "type": "nominal",
                        "values": {0: "Typical angina", 1: "Atypical angina", 2: "Non-anginal pain", 3: "Asymptomatic"},
                        "help": "Type of chest discomfort, as described by a clinician."},
    "resting_bp": {"label": "Resting blood pressure", "unit": "mm Hg", "type": "numeric", "min": 80, "max": 200, "step": 1,
                   "help": "Systolic blood pressure measured at rest."},
    "cholesterol": {"label": "Serum cholesterol", "unit": "mg/dL", "type": "numeric", "min": 100, "max": 410, "step": 1,
                    "help": "Total cholesterol from a blood test."},
    "fasting_blood_sugar": {"label": "Fasting blood sugar above 120 mg/dL", "type": "binary", "values": YN,
                            "help": "Whether a fasting blood sugar test was above 120 mg/dL."},
    "rest_ecg": {"label": "Resting ECG result", "type": "nominal",
                 "values": {0: "Normal", 1: "ST-T wave abnormality", 2: "Left ventricular hypertrophy"},
                 "help": "Result of a resting electrocardiogram."},
    "max_heart_rate": {"label": "Maximum heart rate achieved", "unit": "bpm", "type": "numeric", "min": 50, "max": 220, "step": 1,
                       "help": "Highest heart rate reached during an exercise test."},
    "exercise_induced_angina": {"label": "Exercise-induced angina", "type": "binary", "values": YN,
                                "help": "Chest pain brought on by exercise."},
    "st_depression": {"label": "ST depression", "unit": "mm", "type": "numeric", "min": 0, "max": 6, "step": 0.1,
                      "help": "ST segment depression during exercise relative to rest (ECG finding)."},
    "st_slope": {"label": "Slope of peak-exercise ST segment", "type": "nominal",
                 "values": {0: "Upsloping", 1: "Flat", 2: "Downsloping"},
                 "help": "Shape of the ST segment at peak exercise (ECG finding)."},
    "bmi": {"label": "Body mass index", "unit": "kg/m\u00b2", "type": "numeric", "min": 15, "max": 50, "step": 0.1,
            "help": "Weight in kg divided by height in metres squared."},
    "smoking": {"label": "Current smoker", "type": "binary", "values": YN, "help": "Whether you currently smoke."},
    "alcohol_consumption": {"label": "Regular alcohol consumption", "type": "binary", "values": YN,
                            "help": "Whether you drink alcohol regularly."},
    "physical_activity": {"label": "Physical activity", "unit": "min/week", "type": "numeric", "min": 0, "max": 350, "step": 1,
                          "help": "Minutes of physical activity in a typical week."},
    "stress_level": {"label": "Self-reported stress level", "unit": "1\u201310", "type": "numeric", "min": 1, "max": 10, "step": 1,
                     "help": "1 = very low stress, 10 = very high stress."},
    "family_history": {"label": "Family history of heart disease", "type": "binary", "values": YN,
                       "help": "Heart disease in close blood relatives."},
    "diabetes": {"label": "Diabetes", "type": "binary", "values": YN, "help": "Diagnosed diabetes."},
    "hypertension": {"label": "Hypertension", "type": "binary", "values": YN, "help": "Diagnosed high blood pressure."},
    "previous_mi": {"label": "Previous heart attack", "type": "binary", "values": YN,
                    "help": "Previous myocardial infarction (heart attack)."},
}

FORM_STEPS = [
    {"id": "personal", "title": "Personal information", "fields": ["age", "sex", "bmi"]},
    {"id": "vitals", "title": "Vital signs & laboratory", "fields": ["resting_bp", "cholesterol", "fasting_blood_sugar", "max_heart_rate"]},
    {"id": "cardiac", "title": "Cardiac symptoms & examination",
     "fields": ["chest_pain_type", "exercise_induced_angina", "rest_ecg", "st_depression", "st_slope"]},
    {"id": "lifestyle", "title": "Lifestyle & medical history",
     "fields": ["smoking", "alcohol_consumption", "physical_activity", "stress_level",
                "family_history", "diabetes", "hypertension", "previous_mi"]},
]
assert sorted(f for s in FORM_STEPS for f in s["fields"]) == sorted(ALL_FEATURES)

DATASET_NOTE = ("Dataset provenance is unverified and the data appear to be synthetic "
                "(no missing values or duplicates, smooth distributions). Results describe fit to this "
                "dataset only and are not clinical validation.")
