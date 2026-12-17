import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import Select, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Doctor
from app.schemas.doctor import (
    DoctorCreate,
    DoctorProfileResponse,
    DoctorResponse,
    DoctorSearchParams,
    DoctorUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/doctors", tags=["doctors"])


def _save_or_raise(db: Session, doctor: Doctor, action: str) -> None:
    try:
        db.commit()
        db.refresh(doctor)
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error while trying to %s doctor", action)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database transaction failed",
        ) from None


def _get_doctor_or_404(db: Session, doctor_id: int) -> Doctor:
    try:
        doctor = db.get(Doctor, doctor_id)
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error while fetching doctor %s", doctor_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database query failed",
        ) from None

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found",
        )
    return doctor


@router.post(
    "",
    response_model=DoctorResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a doctor",
)
def create_doctor(
    payload: DoctorCreate,
    db: Session = Depends(get_db),
) -> Doctor:
    doctor = Doctor(**payload.model_dump())
    db.add(doctor)
    _save_or_raise(db, doctor, "create")
    return doctor


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_doctor_search_statement(params: DoctorSearchParams) -> Select[tuple[Doctor]]:
    statement = select(Doctor)

    name_query = params.name_query
    if name_query is not None:
        statement = statement.where(
            Doctor.full_name.ilike(f"%{_escape_like(name_query)}%", escape="\\")
        )
    if params.specialization is not None:
        statement = statement.where(
            func.lower(Doctor.specialization) == params.specialization.lower()
        )
    if params.city is not None:
        statement = statement.where(func.lower(Doctor.city) == params.city.lower())
    if params.effective_min_fee is not None:
        statement = statement.where(Doctor.consultation_fee >= params.effective_min_fee)
    if params.effective_max_fee is not None:
        statement = statement.where(Doctor.consultation_fee <= params.effective_max_fee)
    if params.min_experience is not None:
        statement = statement.where(
            Doctor.years_of_experience >= params.min_experience
        )

    sort_columns = {
        "name": Doctor.full_name,
        "fee": Doctor.consultation_fee,
        "experience": Doctor.years_of_experience,
    }
    if params.sort_by is not None:
        column = sort_columns[params.sort_by]
        if params.effective_sort_order == "desc":
            statement = statement.order_by(column.desc(), Doctor.id.asc())
        else:
            statement = statement.order_by(column.asc(), Doctor.id.asc())
    else:
        statement = statement.order_by(Doctor.id.asc())

    return statement.limit(params.limit).offset(params.offset)


@router.get(
    "",
    response_model=list[DoctorResponse],
    summary="List, filter, sort, and paginate doctors",
)
def list_doctors(
    params: Annotated[DoctorSearchParams, Query()],
    db: Session = Depends(get_db),
) -> list[Doctor]:
    try:
        statement = _build_doctor_search_statement(params)
        return list(db.scalars(statement).all())
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error while listing doctors")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database query failed",
        ) from None


@router.get(
    "/{doctor_id}",
    response_model=DoctorResponse,
    summary="Get a doctor by ID",
)
def get_doctor(doctor_id: int, db: Session = Depends(get_db)) -> Doctor:
    return _get_doctor_or_404(db, doctor_id)


@router.get(
    "/{doctor_id}/profile",
    response_model=DoctorProfileResponse,
    summary="Get a doctor profile by ID",
)
def get_doctor_profile(doctor_id: int, db: Session = Depends(get_db)) -> Doctor:
    return _get_doctor_or_404(db, doctor_id)


@router.put(
    "/{doctor_id}",
    response_model=DoctorResponse,
    summary="Update a doctor",
)
def update_doctor(
    doctor_id: int,
    payload: DoctorUpdate,
    db: Session = Depends(get_db),
) -> Doctor:
    doctor = _get_doctor_or_404(db, doctor_id)

    for field_name, value in payload.model_dump(exclude_unset=True).items():
        setattr(doctor, field_name, value)

    _save_or_raise(db, doctor, "update")
    return doctor


@router.delete(
    "/{doctor_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete a doctor",
)
def delete_doctor(doctor_id: int, db: Session = Depends(get_db)) -> Response:
    doctor = _get_doctor_or_404(db, doctor_id)

    try:
        db.delete(doctor)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database error while deleting doctor %s", doctor_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database transaction failed",
        ) from None

    return Response(status_code=status.HTTP_204_NO_CONTENT)
