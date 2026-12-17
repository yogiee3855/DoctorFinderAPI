from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

DOCTOR_PAYLOAD = {
    "full_name": "Dr. Jane Doe",
    "specialization": "Cardiology",
    "clinic_name": "City Heart Clinic",
    "city": "Lisbon",
    "consultation_fee": "120.50",
    "years_of_experience": 12,
}


def create_doctor(client: TestClient, **overrides):
    payload = {**DOCTOR_PAYLOAD, **overrides}
    response = client.post("/doctors", json=payload)
    assert response.status_code == 201
    return response.json()


def test_create_doctor_returns_created_doctor(client: TestClient):
    response = client.post("/doctors", json=DOCTOR_PAYLOAD)

    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], int)
    assert body["full_name"] == "Dr. Jane Doe"
    assert body["specialization"] == "Cardiology"
    assert body["clinic_name"] == "City Heart Clinic"
    assert body["city"] == "Lisbon"
    assert Decimal(str(body["consultation_fee"])) == Decimal("120.50")
    assert body["years_of_experience"] == 12
    assert body["created_at"]


def test_create_doctor_trims_string_fields(client: TestClient):
    response = client.post(
        "/doctors",
        json={
            **DOCTOR_PAYLOAD,
            "full_name": "  Dr. Trimmed  ",
            "city": "  Porto  ",
        },
    )

    assert response.status_code == 201
    assert response.json()["full_name"] == "Dr. Trimmed"
    assert response.json()["city"] == "Porto"


def test_list_doctors_returns_empty_list(client: TestClient):
    response = client.get("/doctors")

    assert response.status_code == 200
    assert response.json() == []


def test_list_doctors_returns_all_doctors_ordered_by_id(client: TestClient):
    first = create_doctor(client, full_name="Dr. First")
    second = create_doctor(client, full_name="Dr. Second")

    response = client.get("/doctors")

    assert response.status_code == 200
    body = response.json()
    assert [doctor["id"] for doctor in body] == [first["id"], second["id"]]
    assert [doctor["full_name"] for doctor in body] == ["Dr. First", "Dr. Second"]


def test_get_doctor_by_id(client: TestClient):
    created = create_doctor(client)

    response = client.get(f"/doctors/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_get_missing_doctor_returns_404(client: TestClient):
    response = client.get("/doctors/999999")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == 404
    assert body["error"]["message"] == "Doctor not found"
    assert body["error"]["path"] == "/doctors/999999"


def test_update_doctor(client: TestClient):
    created = create_doctor(client)
    update_payload = {
        "full_name": "Dr. Updated",
        "specialization": "Dermatology",
        "clinic_name": "New Skin Clinic",
        "city": "Madrid",
        "consultation_fee": "95.00",
        "years_of_experience": 15,
    }

    response = client.put(f"/doctors/{created['id']}", json=update_payload)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == created["id"]
    assert body["full_name"] == "Dr. Updated"
    assert body["specialization"] == "Dermatology"
    assert body["clinic_name"] == "New Skin Clinic"
    assert body["city"] == "Madrid"
    assert Decimal(str(body["consultation_fee"])) == Decimal("95.00")
    assert body["years_of_experience"] == 15
    assert body["created_at"] == created["created_at"]

    persisted = client.get(f"/doctors/{created['id']}")
    assert persisted.status_code == 200
    assert persisted.json() == body


def test_update_missing_doctor_returns_404(client: TestClient):
    response = client.put("/doctors/999999", json=DOCTOR_PAYLOAD)

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Doctor not found"


def test_delete_doctor(client: TestClient):
    created = create_doctor(client)

    response = client.delete(f"/doctors/{created['id']}")

    assert response.status_code == 204
    assert response.content == b""

    assert client.get(f"/doctors/{created['id']}").status_code == 404
    assert client.get("/doctors").json() == []


def test_delete_missing_doctor_returns_404(client: TestClient):
    response = client.delete("/doctors/999999")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Doctor not found"


@pytest.mark.parametrize(
    "invalid_payload",
    [
        pytest.param({k: v for k, v in DOCTOR_PAYLOAD.items() if k != "full_name"}, id="missing-field"),
        pytest.param({**DOCTOR_PAYLOAD, "full_name": "   "}, id="blank-full-name"),
        pytest.param({**DOCTOR_PAYLOAD, "specialization": ""}, id="empty-specialization"),
        pytest.param({**DOCTOR_PAYLOAD, "clinic_name": "   "}, id="blank-clinic-name"),
        pytest.param({**DOCTOR_PAYLOAD, "city": ""}, id="empty-city"),
        pytest.param({**DOCTOR_PAYLOAD, "consultation_fee": "-1.00"}, id="negative-fee"),
        pytest.param({**DOCTOR_PAYLOAD, "consultation_fee": "120.999"}, id="too-many-decimals"),
        pytest.param({**DOCTOR_PAYLOAD, "years_of_experience": -1}, id="negative-experience"),
        pytest.param({**DOCTOR_PAYLOAD, "years_of_experience": 101}, id="excessive-experience"),
        pytest.param({**DOCTOR_PAYLOAD, "extra_field": "unexpected"}, id="extra-field"),
    ],
)
def test_create_doctor_validation_errors(client: TestClient, invalid_payload):
    response = client.post("/doctors", json=invalid_payload)

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == 422
    assert body["error"]["message"] == "Request validation failed"
    assert isinstance(body["error"]["details"], list)


def test_update_doctor_validation_error(client: TestClient):
    created = create_doctor(client)

    response = client.put(
        f"/doctors/{created['id']}",
        json={**DOCTOR_PAYLOAD, "consultation_fee": "-5.00"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == 422


def test_create_doctor_rolls_back_on_database_error(monkeypatch, client: TestClient):
    rolled_back: list[bool] = []
    original_rollback = Session.rollback

    def failing_commit(self):
        raise SQLAlchemyError("simulated commit failure")

    def tracking_rollback(self):
        rolled_back.append(True)
        return original_rollback(self)

    monkeypatch.setattr(Session, "commit", failing_commit)
    monkeypatch.setattr(Session, "rollback", tracking_rollback)

    response = client.post("/doctors", json=DOCTOR_PAYLOAD)

    assert response.status_code == 500
    assert response.json()["error"]["message"] == "Database transaction failed"
    assert rolled_back == [True]
