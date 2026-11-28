from datetime import datetime, time
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from app.models import Role, AppointmentStatus

class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    privacy_consent: bool
    phone: str | None = Field(default=None, max_length=30)

class LoginIn(BaseModel):
    email: EmailStr
    password: str
    otp: str | None = Field(default=None, min_length=6, max_length=6)

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    mfa_required: bool = False

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    full_name: str
    email: EmailStr
    role: Role
    phone: str | None
    is_active: bool

class DoctorCreate(BaseModel):
    # Required only when an administrator creates a profile for an existing doctor account.
    user_id: str | None = None
    specialty_id: str | None = None
    city: str = Field(min_length=2, max_length=100)
    clinic_address: str = Field(min_length=4, max_length=255)
    consultation_fee: float = Field(ge=0, le=100000)
    bio: str | None = None
    languages: str = "French,Arabic"
    diplomas: str | None = None
    photo: str | None = Field(default=None, max_length=500)
    sector: str | None = None
    teleconsultation_available: bool = False
    @field_validator("sector")
    @classmethod
    def valid_sector(cls, value):
        if value is not None and value not in {"sector_1", "sector_2", "conventionne", "non_conventionne"}:
            raise ValueError("sector must be sector_1, sector_2, conventionne or non_conventionne")
        return value

class DoctorUpdate(BaseModel):
    specialty_id: str | None = None
    city: str | None = Field(default=None, min_length=2, max_length=100)
    clinic_address: str | None = Field(default=None, min_length=4, max_length=255)
    consultation_fee: float | None = Field(default=None, ge=0, le=100000)
    bio: str | None = None
    languages: str | None = None
    diplomas: str | None = None
    photo: str | None = Field(default=None, max_length=500)
    sector: str | None = None
    teleconsultation_available: bool | None = None
    @field_validator("sector")
    @classmethod
    def valid_sector(cls, value):
        if value is not None and value not in {"sector_1", "sector_2", "conventionne", "non_conventionne"}:
            raise ValueError("sector must be sector_1, sector_2, conventionne or non_conventionne")
        return value

class DoctorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    user_id: str
    full_name: str
    specialty_name: str | None
    specialty_id: str | None
    city: str
    clinic_address: str
    consultation_fee: float
    bio: str | None
    languages: str
    diplomas: str | None
    photo: str | None
    sector: str | None
    teleconsultation_available: bool
    verified: bool

class PharmacyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    address: str
    city: str
    phone: str | None = None
    opening_hours: str | None = None
    services: str | None = None
    itinerary: str | None = None
    photo: str | None = Field(default=None, max_length=500)
    is_on_duty: bool = False
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

class PharmacyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    address: str
    city: str
    phone: str | None
    opening_hours: str | None
    services: str | None
    itinerary: str | None
    photo: str | None
    is_on_duty: bool
    latitude: float | None
    longitude: float | None

class AvailabilityCreate(BaseModel):
    starts_at: datetime
    ends_at: datetime
    @field_validator("ends_at")
    @classmethod
    def end_after_start(cls, v, info):
        start = info.data.get("starts_at")
        if start and v <= start:
            raise ValueError("ends_at must be after starts_at")
        return v

class AppointmentCreate(BaseModel):
    doctor_id: str
    starts_at: datetime
    ends_at: datetime
    reason: str | None = Field(default=None, max_length=500)
    @field_validator("ends_at")
    @classmethod
    def end_after_start(cls, v, info):
        start = info.data.get("starts_at")
        if start and v <= start:
            raise ValueError("ends_at must be after starts_at")
        return v

class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    patient_id: str
    doctor_id: str
    starts_at: datetime
    ends_at: datetime
    status: AppointmentStatus
    reason: str | None


class PharmacyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    address: str | None = None
    city: str | None = None
    phone: str | None = None
    opening_hours: str | None = None
    services: str | None = None
    itinerary: str | None = None
    photo: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

class PharmacyDutyCreate(BaseModel):
    pharmacy_id: str
    region: str = Field(min_length=2, max_length=100)
    duty_date: datetime
    starts_at: datetime
    ends_at: datetime
    @field_validator("ends_at")
    @classmethod
    def end_after_start(cls, v, info):
        start = info.data.get("starts_at")
        if start and v <= start:
            raise ValueError("ends_at must be after starts_at")
        return v

class ReviewCreate(BaseModel):
    doctor_id: str
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=3000)

class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    patient_id: str
    doctor_id: str
    rating: int
    comment: str | None
    status: str
    created_at: datetime


class WeeklyScheduleItem(BaseModel):
    weekday: int = Field(ge=0, le=6)
    is_closed: bool = False
    opens_at: time | None = None
    closes_at: time | None = None
    @model_validator(mode="after")
    def validate_hours(self):
        if not self.is_closed and (self.opens_at is None or self.closes_at is None or self.closes_at <= self.opens_at):
            raise ValueError("Opening and closing times are required and closing must be later")
        if self.is_closed and (self.opens_at is not None or self.closes_at is not None):
            raise ValueError("Closed days must not specify opening or closing times")
        return self

class WeeklyScheduleReplace(BaseModel):
    days: list[WeeklyScheduleItem] = Field(min_length=7, max_length=7)

class PrivacyConsentIn(BaseModel):
    consent_type: str = Field(min_length=2, max_length=80)
    granted: bool
    policy_version: str = Field(min_length=1, max_length=40)

class MfaVerifyIn(BaseModel):
    otp: str = Field(min_length=6, max_length=6, pattern="^[0-9]{6}$")


class AccountEraseIn(BaseModel):
    confirm: bool
    password: str = Field(min_length=1, max_length=128)
    otp: str | None = Field(default=None, min_length=6, max_length=6, pattern="^[0-9]{6}$")
