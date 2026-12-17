from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SortField = Literal["name", "fee", "experience"]
SortOrder = Literal["asc", "desc"]

_SORT_FIELD_ALIASES = {
    "name": "name",
    "fee": "fee",
    "consultation_fee": "fee",
    "experience": "experience",
    "years_of_experience": "experience",
}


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


class DoctorSearchParams(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=255)
    search: str | None = Field(default=None, min_length=1, max_length=255)
    specialization: str | None = Field(default=None, min_length=1, max_length=150)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    min_fee: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
        allow_inf_nan=False,
    )
    max_fee: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
        allow_inf_nan=False,
    )
    min_consultation_fee: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
        allow_inf_nan=False,
    )
    max_consultation_fee: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
        allow_inf_nan=False,
    )
    min_experience: int | None = Field(default=None, ge=0, le=100)
    sort_by: SortField | None = None
    sort_order: SortOrder | None = None
    order: SortOrder | None = None
    limit: int = Field(default=100, ge=1, le=100)
    offset: int = Field(default=0, ge=0)

    @field_validator("sort_by", mode="before")
    @classmethod
    def normalize_sort_by(cls, value: object) -> object:
        if isinstance(value, str):
            normalized = value.strip().lower()
            return _SORT_FIELD_ALIASES.get(normalized, normalized)
        return value

    @field_validator("sort_order", "order", mode="before")
    @classmethod
    def normalize_sort_order(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @model_validator(mode="after")
    def validate_search_ranges(self) -> "DoctorSearchParams":
        if (
            self.sort_order is not None
            and self.order is not None
            and self.sort_order != self.order
        ):
            raise ValueError("order and sort_order must match when both are provided")

        min_fee = self.effective_min_fee
        max_fee = self.effective_max_fee
        if min_fee is not None and max_fee is not None and min_fee > max_fee:
            raise ValueError("min_fee must be less than or equal to max_fee")
        return self

    @property
    def name_query(self) -> str | None:
        return self.name if self.name is not None else self.search

    @property
    def effective_min_fee(self) -> Decimal | None:
        values = [
            value
            for value in (self.min_fee, self.min_consultation_fee)
            if value is not None
        ]
        return max(values) if values else None

    @property
    def effective_max_fee(self) -> Decimal | None:
        values = [
            value
            for value in (self.max_fee, self.max_consultation_fee)
            if value is not None
        ]
        return min(values) if values else None

    @property
    def effective_sort_order(self) -> SortOrder:
        return self.sort_order or self.order or "asc"
