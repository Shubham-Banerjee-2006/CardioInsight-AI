"""Pydantic request/response schemas."""
import re
from datetime import date, datetime
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.security import password_problems

NAME_RE = re.compile(r"^[^\W\d_][\w .,'’\-]{0,99}$", re.UNICODE)


def _clean_name(v: str) -> str:
    v = re.sub(r"\s+", " ", v).strip()
    if not v or len(v) > 100 or not NAME_RE.match(v):
        raise ValueError("Name may contain letters, spaces and . , ' - only (max 100 characters)")
    return v


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ------------------------------------------------------------------ auth
class RegisterIn(Strict):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    full_name: str
    accept_terms: bool
    confirm_password: str | None = Field(default=None, max_length=128)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v):
        return _clean_name(v)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        return v.lower()

    @model_validator(mode="after")
    def _check(self):
        if not self.accept_terms:
            raise ValueError("You must accept the Terms and Privacy Policy to register")
        if self.confirm_password is not None and self.confirm_password != self.password:
            raise ValueError("Passwords do not match")
        problems = password_problems(self.password, self.email)
        if problems:
            raise ValueError("Password needs: " + ", ".join(problems))
        return self


class LoginIn(Strict):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        return v.lower()


class ForgotIn(Strict):
    email: EmailStr


class ResetIn(Strict):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=1, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _pw(cls, v):
        problems = password_problems(v)
        if problems:
            raise ValueError("Password needs: " + ", ".join(problems))
        return v


class ResendPublicIn(Strict):
    email: EmailStr


class VerifyIn(Strict):
    token: str = Field(min_length=10, max_length=200)


class ChangePasswordIn(Strict):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def _check(self):
        problems = password_problems(self.new_password)
        if problems:
            raise ValueError("Password needs: " + ", ".join(problems))
        if self.new_password == self.current_password:
            raise ValueError("New password must differ from the current password")
        return self


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    role: str
    email_verified: bool
    has_password: bool
    google_linked: bool
    store_assessments_consent: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None


class ProfileUpdateIn(Strict):
    full_name: str

    @field_validator("full_name")
    @classmethod
    def _name(cls, v):
        return _clean_name(v)


class ConsentIn(Strict):
    store_assessments: bool


class DeleteAccountIn(Strict):
    password: Optional[str] = Field(default=None, max_length=128)
    confirm: Literal["DELETE"]


class Message(BaseModel):
    detail: str


class RegisterOut(UserOut):
    """Registration result. ``verification_email`` states truthfully what happened to the verification message:
    sent (accepted by the email provider) | failed | not_configured | console (development: nothing was sent)."""
    verification_email: str = "failed"


class DeliveryOut(Message):
    """``delivery``: sent | console (development, nothing actually sent) | already_verified."""
    delivery: str


# ------------------------------------------------------------------ assessments
Bit = Annotated[int, Field(ge=0, le=1)]


class AssessmentInput(Strict):
    """The 20 model features. Ranges follow the training data; values outside are rejected."""
    age: int = Field(ge=20, le=80, description="Years")
    sex: Literal[0, 1] = Field(description="0 = female, 1 = male")
    chest_pain_type: Literal[0, 1, 2, 3] = Field(description="0 typical angina, 1 atypical, 2 non-anginal, 3 asymptomatic")
    resting_bp: int = Field(ge=80, le=200, description="Resting systolic blood pressure, mm Hg")
    cholesterol: int = Field(ge=100, le=410, description="Serum cholesterol, mg/dL")
    fasting_blood_sugar: Literal[0, 1] = Field(description="Fasting blood sugar > 120 mg/dL")
    rest_ecg: Literal[0, 1, 2] = Field(description="0 normal, 1 ST-T abnormality, 2 LV hypertrophy")
    max_heart_rate: int = Field(ge=50, le=220, description="bpm")
    exercise_induced_angina: Literal[0, 1]
    st_depression: float = Field(ge=0, le=6, description="mm")
    st_slope: Literal[0, 1, 2] = Field(description="0 upsloping, 1 flat, 2 downsloping")
    bmi: float = Field(ge=15, le=50, description="kg/m²")
    smoking: Literal[0, 1]
    alcohol_consumption: Literal[0, 1]
    physical_activity: int = Field(ge=0, le=350, description="minutes per week")
    stress_level: int = Field(ge=1, le=10)
    family_history: Literal[0, 1]
    diabetes: Literal[0, 1]
    hypertension: Literal[0, 1]
    previous_mi: Literal[0, 1]

    @field_validator("*", mode="before")
    @classmethod
    def _numbers_only(cls, v):
        # Reject strings and booleans outright (no silent coercion of "30" or true into numbers).
        if isinstance(v, (bool, str)):
            raise ValueError("Must be a number")
        return v


class PredictionRequest(Strict):
    inputs: AssessmentInput
    save: bool = Field(default=False, description="Store this assessment in your private history")
    consent_to_store: bool = Field(default=False, description="Explicit consent to store health information")

    @model_validator(mode="after")
    def _consent(self):
        if self.save and not self.consent_to_store:
            raise ValueError("Explicit consent is required to store an assessment")
        return self


class Contribution(BaseModel):
    feature: str
    label: str
    value_display: str
    shap: float
    direction: Literal["increases", "decreases", "neutral"]
    sentence: str


class Explanation(BaseModel):
    method: str
    units: str
    base_value: float
    contributions: list[Contribution]
    note: str


class PredictionOut(BaseModel):
    id: Optional[str] = None
    saved: bool
    created_at: datetime
    probability: float
    probability_display: str
    prediction: int
    prediction_label: str
    threshold: float
    model_version: str
    model_name: str
    inputs: dict
    explanation: Explanation
    disclaimer: str
    emergency_notice: str


class AssessmentSummary(BaseModel):
    id: str
    created_at: datetime
    probability: float
    prediction: int
    prediction_label: str
    model_version: str


class Page(BaseModel):
    items: list[AssessmentSummary]
    total: int
    page: int
    page_size: int


# ------------------------------------------------------------------ admin
class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    email_verified: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None
    assessment_count: int = 0


class AdminUserUpdate(Strict):
    is_active: Optional[bool] = None
    role: Optional[Literal["USER", "ADMIN"]] = None
