# Data Dictionary — `heart_disease_large.csv`

62,000 records &middot; 20 input features &middot; 1 binary target &middot; no missing values &middot; no duplicate rows.

**Provenance note:** this file was supplied directly by the project owner as the dataset
of record for this project. Based on its characteristics — zero missing values, zero
duplicate rows, smoothly distributed feature ranges, and no external documentation
bundled with it — it appears to be a **synthetically generated / simulated** dataset
rather than a direct extract of real patient records. It is used here strictly as an
academic/portfolio dataset. If you know the exact generator or original source, add it
here; until then, do not present it, or any model trained on it, as based on real
patient data.

| Column | Type | Description | Observed range / values |
|---|---|---|---|
| `age` | numeric | Patient age | 20 – 80 years |
| `sex` | binary | 0 = Female, 1 = Male | {0, 1} |
| `chest_pain_type` | nominal | 0 = Typical angina, 1 = Atypical angina, 2 = Non-anginal pain, 3 = Asymptomatic | {0, 1, 2, 3} |
| `resting_bp` | numeric | Resting blood pressure | 85 – 198 mm Hg |
| `cholesterol` | numeric | Serum cholesterol | 100 – 409 mg/dl |
| `fasting_blood_sugar` | binary | 1 if fasting blood sugar > 120 mg/dl, else 0 | {0, 1} |
| `rest_ecg` | nominal | 0 = Normal, 1 = ST-T wave abnormality, 2 = Left ventricular hypertrophy | {0, 1, 2} |
| `max_heart_rate` | numeric | Maximum heart rate achieved | 50 – 220 bpm |
| `exercise_induced_angina` | binary | 1 = Yes, 0 = No | {0, 1} |
| `st_depression` | numeric | ST depression induced by exercise relative to rest | 0.0 – 6.0 |
| `st_slope` | nominal | 0 = Upsloping, 1 = Flat, 2 = Downsloping | {0, 1, 2} |
| `bmi` | numeric | Body Mass Index | 16.0 – 48.3 kg/m² |
| `smoking` | binary | Current smoker | {0, 1} |
| `alcohol_consumption` | binary | Regular alcohol consumption | {0, 1} |
| `physical_activity` | numeric | Physical activity | 0 – 350 min/week |
| `stress_level` | numeric | Self-reported stress level | 1 – 10 |
| `family_history` | binary | Family history of heart disease | {0, 1} |
| `diabetes` | binary | Diagnosed diabetes | {0, 1} |
| `hypertension` | binary | Diagnosed hypertension | {0, 1} |
| `previous_mi` | binary | Previous myocardial infarction | {0, 1} |
| `heart_disease` | binary (**target**) | 1 = heart disease present, 0 = absent | {0: 65.2%, 1: 34.8%} |

## Data quality summary (measured, not assumed)

- **Rows:** 62,000
- **Missing values:** none in any column
- **Duplicate rows:** 0
- **Invalid / out-of-range values:** none found — every binary column contains only
  {0, 1}, every nominal column contains only its documented category codes, and every
  numeric column falls within a clinically plausible range.
- **Class balance:** mildly imbalanced (65.2% / 34.8%), handled in training by choosing the decision threshold on training data
  (no resampling, no class weighting).
- **Leakage check:** no single feature is near-perfectly correlated with the target;
  the strongest correlate (`exercise_induced_angina`) has a Pearson correlation of
  ≈0.34 with `heart_disease`, which is consistent with a genuine multi-factor
  classification problem rather than a leaked identifier.
