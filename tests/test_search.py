import pytest
from fastapi.testclient import TestClient

DOCTORS = [
    {
        "full_name": "Dr. Alice Smith",
        "specialization": "Cardiology",
        "clinic_name": "City Heart Clinic",
        "city": "Lisbon",
        "consultation_fee": "100.00",
        "years_of_experience": 10,
    },
    {
        "full_name": "Dr. Bob Jones",
        "specialization": "Dermatology",
        "clinic_name": "Skin Clinic",
        "city": "Porto",
        "consultation_fee": "80.00",
        "years_of_experience": 5,
    },
    {
        "full_name": "Dr. Alicia Gomez",
        "specialization": "Cardiology",
        "clinic_name": "Heart Center",
        "city": "Porto",
        "consultation_fee": "150.00",
        "years_of_experience": 15,
    },
    {
        "full_name": "Dr. Carol White",
        "specialization": "Pediatrics",
        "clinic_name": "Kids Clinic",
        "city": "Lisbon",
        "consultation_fee": "60.00",
        "years_of_experience": 3,
    },
    {
        "full_name": "Dr. David Brown",
        "specialization": "Cardiology",
        "clinic_name": "City Heart Clinic",
        "city": "Lisbon",
        "consultation_fee": "110.00",
        "years_of_experience": 20,
    },
]


@pytest.fixture
def seeded_doctors(client: TestClient) -> list[dict]:
    created = []
    for payload in DOCTORS:
        response = client.post("/doctors", json=payload)
        assert response.status_code == 201
        created.append(response.json())
    return created


def names(response) -> list[str]:
    assert response.status_code == 200
    return [doctor["full_name"] for doctor in response.json()]


def test_default_listing_returns_all_doctors_in_id_order(
    client: TestClient, seeded_doctors
):
    response = client.get("/doctors")

    assert names(response) == [doctor["full_name"] for doctor in DOCTORS]


def test_search_by_name_is_case_insensitive_partial_match(
    client: TestClient, seeded_doctors
):
    response = client.get("/doctors", params={"name": "ALICE"})

    assert names(response) == ["Dr. Alice Smith"]

    response = client.get("/doctors", params={"name": "ali"})

    assert names(response) == ["Dr. Alice Smith", "Dr. Alicia Gomez"]


def test_search_alias_parameter_matches_name(client: TestClient, seeded_doctors):
    response = client.get("/doctors", params={"search": "gomez"})

    assert names(response) == ["Dr. Alicia Gomez"]


def test_name_search_escapes_like_wildcards(client: TestClient, seeded_doctors):
    assert names(client.get("/doctors", params={"name": "%"})) == []
    assert names(client.get("/doctors", params={"name": "_"})) == []


def test_filter_by_specialization_case_insensitively(client: TestClient, seeded_doctors):
    response = client.get("/doctors", params={"specialization": "cardiology"})

    assert names(response) == [
        "Dr. Alice Smith",
        "Dr. Alicia Gomez",
        "Dr. David Brown",
    ]

    response = client.get("/doctors", params={"specialization": "CARDIOLOGY"})
    assert len(response.json()) == 3

    response = client.get("/doctors", params={"specialization": "Cardio"})
    assert names(response) == []


def test_filter_by_city_case_insensitively(client: TestClient, seeded_doctors):
    response = client.get("/doctors", params={"city": "lisbon"})

    assert names(response) == [
        "Dr. Alice Smith",
        "Dr. Carol White",
        "Dr. David Brown",
    ]

    response = client.get("/doctors", params={"city": "PORTO"})
    assert names(response) == ["Dr. Bob Jones", "Dr. Alicia Gomez"]


def test_filter_by_fee_range(client: TestClient, seeded_doctors):
    response = client.get("/doctors", params={"min_fee": "100"})
    assert names(response) == [
        "Dr. Alice Smith",
        "Dr. Alicia Gomez",
        "Dr. David Brown",
    ]

    response = client.get("/doctors", params={"max_fee": "80"})
    assert names(response) == ["Dr. Bob Jones", "Dr. Carol White"]

    response = client.get("/doctors", params={"min_fee": "80", "max_fee": "110"})
    assert names(response) == [
        "Dr. Alice Smith",
        "Dr. Bob Jones",
        "Dr. David Brown",
    ]

    response = client.get(
        "/doctors",
        params={"min_consultation_fee": "110", "max_consultation_fee": "150"},
    )
    assert names(response) == ["Dr. Alicia Gomez", "Dr. David Brown"]


def test_filter_by_minimum_experience(client: TestClient, seeded_doctors):
    response = client.get("/doctors", params={"min_experience": "10"})

    assert names(response) == [
        "Dr. Alice Smith",
        "Dr. Alicia Gomez",
        "Dr. David Brown",
    ]


def test_sort_by_name(client: TestClient, seeded_doctors):
    response = client.get("/doctors", params={"sort_by": "name"})
    assert names(response) == [
        "Dr. Alice Smith",
        "Dr. Alicia Gomez",
        "Dr. Bob Jones",
        "Dr. Carol White",
        "Dr. David Brown",
    ]

    response = client.get("/doctors", params={"sort_by": "name", "order": "desc"})
    assert names(response) == [
        "Dr. David Brown",
        "Dr. Carol White",
        "Dr. Bob Jones",
        "Dr. Alicia Gomez",
        "Dr. Alice Smith",
    ]


def test_sort_by_fee(client: TestClient, seeded_doctors):
    response = client.get("/doctors", params={"sort_by": "fee"})
    assert names(response) == [
        "Dr. Carol White",
        "Dr. Bob Jones",
        "Dr. Alice Smith",
        "Dr. David Brown",
        "Dr. Alicia Gomez",
    ]

    response = client.get("/doctors", params={"sort_by": "fee", "sort_order": "desc"})
    assert names(response) == [
        "Dr. Alicia Gomez",
        "Dr. David Brown",
        "Dr. Alice Smith",
        "Dr. Bob Jones",
        "Dr. Carol White",
    ]


def test_sort_by_experience(client: TestClient, seeded_doctors):
    response = client.get("/doctors", params={"sort_by": "experience"})
    assert names(response) == [
        "Dr. Carol White",
        "Dr. Bob Jones",
        "Dr. Alice Smith",
        "Dr. Alicia Gomez",
        "Dr. David Brown",
    ]

    response = client.get(
        "/doctors", params={"sort_by": "experience", "order": "DESC"}
    )
    assert names(response) == [
        "Dr. David Brown",
        "Dr. Alicia Gomez",
        "Dr. Alice Smith",
        "Dr. Bob Jones",
        "Dr. Carol White",
    ]


def test_pagination_with_limit_and_offset(client: TestClient, seeded_doctors):
    response = client.get("/doctors", params={"limit": 2, "offset": 0})
    assert names(response) == ["Dr. Alice Smith", "Dr. Bob Jones"]

    response = client.get("/doctors", params={"limit": 2, "offset": 2})
    assert names(response) == ["Dr. Alicia Gomez", "Dr. Carol White"]

    response = client.get("/doctors", params={"limit": 2, "offset": 4})
    assert names(response) == ["Dr. David Brown"]

    response = client.get("/doctors", params={"limit": 2, "offset": 10})
    assert names(response) == []


def test_sorting_and_pagination_together(client: TestClient, seeded_doctors):
    response = client.get(
        "/doctors",
        params={"sort_by": "fee", "order": "desc", "limit": 2, "offset": 1},
    )

    assert names(response) == ["Dr. David Brown", "Dr. Alice Smith"]


def test_combined_filters_sorting_and_pagination(client: TestClient, seeded_doctors):
    response = client.get(
        "/doctors",
        params={
            "specialization": "Cardiology",
            "city": "Lisbon",
            "min_fee": "100",
            "max_fee": "120",
            "min_experience": "10",
            "sort_by": "fee",
            "order": "desc",
            "limit": 1,
            "offset": 0,
        },
    )

    assert names(response) == ["Dr. David Brown"]

    response = client.get(
        "/doctors",
        params={
            "specialization": "Cardiology",
            "city": "Lisbon",
            "min_fee": "100",
            "max_fee": "120",
            "min_experience": "10",
            "sort_by": "fee",
            "order": "desc",
            "limit": 1,
            "offset": 1,
        },
    )

    assert names(response) == ["Dr. Alice Smith"]


@pytest.mark.parametrize(
    "params",
    [
        pytest.param({"sort_by": "city"}, id="invalid-sort-by"),
        pytest.param({"order": "sideways"}, id="invalid-order"),
        pytest.param({"sort_by": "name", "order": "asc", "sort_order": "desc"}, id="conflicting-orders"),
        pytest.param({"min_fee": "-1"}, id="negative-min-fee"),
        pytest.param({"max_fee": "-1"}, id="negative-max-fee"),
        pytest.param({"min_fee": "not-a-number"}, id="invalid-fee"),
        pytest.param({"min_fee": "100.999"}, id="too-many-decimals"),
        pytest.param({"min_fee": "200", "max_fee": "100"}, id="min-greater-than-max"),
        pytest.param({"min_experience": "-1"}, id="negative-experience"),
        pytest.param({"min_experience": "101"}, id="excessive-experience"),
        pytest.param({"limit": "0"}, id="zero-limit"),
        pytest.param({"limit": "101"}, id="limit-too-large"),
        pytest.param({"offset": "-1"}, id="negative-offset"),
        pytest.param({"name": "   "}, id="blank-name"),
        pytest.param({"city": ""}, id="empty-city"),
        pytest.param({"specialization": ""}, id="empty-specialization"),
    ],
)
def test_invalid_query_parameters_return_422(
    client: TestClient, seeded_doctors, params
):
    response = client.get("/doctors", params=params)

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == 422
    assert body["error"]["message"] == "Request validation failed"
    assert isinstance(body["error"]["details"], list)


def test_combined_filters_return_empty_when_nothing_matches(
    client: TestClient, seeded_doctors
):
    response = client.get(
        "/doctors",
        params={"specialization": "Cardiology", "city": "Porto", "min_fee": "200"},
    )

    assert names(response) == []
