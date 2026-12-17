from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class DoctorBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str = Field(min_length=1, max_length=255)
    specialization: str = Field(min_length=1, max_length=150)
    clinic_name: str = Field(min_length=1, max_length=255)
    city: str = Field(min_length=1, max_length=120)
    consultation_fee: Decimal = Field(
        ge=0,
        max_digits=10,
        decimal_places=2,
        allow_inf_nan=False,
    )
    years_of_experience: int = Field(ge=0, le=100)


class DoctorCreate(DoctorBase):
    pass


class DoctorUpdate(DoctorBase):
    pass


class DoctorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    specialization: str
    clinic_name: str
    city: str
    consultation_fee: Decimal
    years_of_experience: int
    created_at: datetime
