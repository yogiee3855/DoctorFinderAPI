import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Doctor
from app.schemas.doctor import DoctorCreate, DoctorResponse, DoctorUpdate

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


@router.get(
    "",
    response_model=list[DoctorResponse],
    summary="List all doctors",
)
def list_doctors(db: Session = Depends(get_db)) -> list[Doctor]:
    try:
        return list(db.scalars(select(Doctor).order_by(Doctor.id)).all())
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

    for field_name, value in payload.model_dump().items():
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
