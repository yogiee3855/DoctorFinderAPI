import pytest
from fastapi.testclient import TestClient

DOCTOR_PAYLOAD = {
    "full_name": "Dr. Jane Doe",
    "specialization": "Cardiology",
    "clinic_name": "City Heart Clinic",
    "city": "Lisbon",
    "consultation_fee": "120.50",
    "years_of_experience": 12,
}

PROFILE_PAYLOAD = {
    "clinic_address": "123 Main Street, Lisbon",
    "clinic_phone": "+351 21 123 4567",
    "clinic_email": "clinic@example.com",
    "clinic_website": "https://example.com/clinic",
    "biography": "Board-certified cardiologist focused on preventive care.",
    "languages": "English, Portuguese",
}

PROFILE_FIELDS = tuple(PROFILE_PAYLOAD)


def create_doctor(client: TestClient, **overrides):
    response = client.post("/doctors", json={**DOCTOR_PAYLOAD, **overrides})
    assert response.status_code == 201
    return response.json()


def test_get_doctor_profile_returns_complete_profile(client: TestClient):
    created = create_doctor(client, **PROFILE_PAYLOAD)

    response = client.get(f"/doctors/{created['id']}/profile")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == created["id"]
    assert body["full_name"] == DOCTOR_PAYLOAD["full_name"]
    assert body["specialization"] == DOCTOR_PAYLOAD["specialization"]
    assert body["clinic_name"] == DOCTOR_PAYLOAD["clinic_name"]
    assert body["city"] == DOCTOR_PAYLOAD["city"]
    assert body["years_of_experience"] == DOCTOR_PAYLOAD["years_of_experience"]
    assert body["created_at"] == created["created_at"]
    for field in PROFILE_FIELDS:
        assert body[field] == PROFILE_PAYLOAD[field]
    assert body == created


def test_profile_fields_are_visible_in_crud_and_search_responses(client: TestClient):
    created = create_doctor(client, **PROFILE_PAYLOAD)

    get_response = client.get(f"/doctors/{created['id']}")
    assert get_response.status_code == 200
    assert get_response.json() == created

    list_response = client.get("/doctors", params={"city": "Lisbon"})
    assert list_response.status_code == 200
    assert list_response.json() == [created]


def test_profile_fields_are_optional_for_backward_compatibility(client: TestClient):
    created = create_doctor(client)

    assert all(created[field] is None for field in PROFILE_FIELDS)

    response = client.get(f"/doctors/{created['id']}/profile")

    assert response.status_code == 200
    body = response.json()
    for field in PROFILE_FIELDS:
        assert field in body
        assert body[field] is None


def test_update_doctor_profile_fields(client: TestClient):
    created = create_doctor(client)
    updates = {
        **DOCTOR_PAYLOAD,
        **PROFILE_PAYLOAD,
        "full_name": "Dr. Jane Updated",
        "clinic_phone": "+351 22 987 6543",
        "clinic_email": "updated@example.com",
    }

    response = client.put(f"/doctors/{created['id']}", json=updates)

    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Dr. Jane Updated"
    assert body["clinic_phone"] == "+351 22 987 6543"
    assert body["clinic_email"] == "updated@example.com"
    assert body["clinic_address"] == PROFILE_PAYLOAD["clinic_address"]

    profile = client.get(f"/doctors/{created['id']}/profile")
    assert profile.status_code == 200
    assert profile.json() == body


def test_update_without_profile_fields_preserves_existing_profile(client: TestClient):
    created = create_doctor(client, **PROFILE_PAYLOAD)

    response = client.put(
        f"/doctors/{created['id']}",
        json={**DOCTOR_PAYLOAD, "full_name": "Dr. Jane Renamed"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Dr. Jane Renamed"
    for field in PROFILE_FIELDS:
        assert body[field] == PROFILE_PAYLOAD[field]


def test_get_missing_doctor_profile_returns_404(client: TestClient):
    response = client.get("/doctors/999999/profile")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == 404
    assert body["error"]["message"] == "Doctor not found"
    assert body["error"]["path"] == "/doctors/999999/profile"


def test_blank_optional_profile_fields_are_normalized_to_none(client: TestClient):
    created = create_doctor(
        client,
        clinic_address="   ",
        clinic_phone="",
        clinic_email="  ",
        clinic_website="",
        biography="   ",
        languages=" ",
    )

    for field in PROFILE_FIELDS:
        assert created[field] is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("clinic_email", "not-an-email", id="invalid-email"),
        pytest.param("clinic_email", "missing-domain@", id="email-without-domain"),
        pytest.param("clinic_phone", "call-me", id="invalid-phone"),
        pytest.param("clinic_phone", "1234", id="too-short-phone"),
        pytest.param("clinic_website", "not-a-url", id="invalid-website"),
        pytest.param("clinic_website", "ftp://example.com", id="unsupported-website-scheme"),
        pytest.param("clinic_address", "a" * 256, id="address-too-long"),
        pytest.param("biography", "a" * 5001, id="biography-too-long"),
        pytest.param("languages", "a" * 256, id="languages-too-long"),
    ],
)
def test_profile_field_validation_errors(client: TestClient, field: str, value: str):
    response = client.post("/doctors", json={**DOCTOR_PAYLOAD, field: value})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == 422
    assert body["error"]["message"] == "Request validation failed"


def test_update_profile_field_validation_errors(client: TestClient):
    created = create_doctor(client)

    response = client.put(
        f"/doctors/{created['id']}",
        json={**DOCTOR_PAYLOAD, "clinic_email": "invalid"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == 422
