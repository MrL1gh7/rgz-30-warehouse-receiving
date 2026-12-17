from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
path = "/api/v1/supplies"


def headers(role):
    return {"X-Role": role, "X-Actor": "Test"}


def create(**changes):
    body = {
        "supplier_name": "Поставка-Сервис",
        "waybill_number": "ТН-15",
        "product_name": "Коробка",
        "expected_quantity": 20,
        "documents_complete": True,
    }
    return client.post(path, headers=headers("supplier"), json=body | changes)


def act(id, action, role, **body):
    return client.post(f"{path}/{id}/actions/{action}", headers=headers(role), json=body)


def history(id):
    return client.get(f"{path}/{id}/history").json()


def test_health():
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "ok", "db": "ok"}


def test_create_and_get():
    response = create()
    assert response.status_code == 201
    supply = response.json()
    assert supply["number"].startswith("SUP-")
    assert supply["status"] == "draft"
    assert supply["actual_quantity"] is None
    id = supply["id"]
    assert client.get(f"{path}/{id}").json() == supply
    record, = history(id)
    assert (record["action"], record["from_status"], record["to_status"]) == ("create", None, "draft")


def test_return_for_revision_and_resubmit():
    id = create(documents_complete=False).json()["id"]
    assert act(id, "submit", "supplier").json()["status"] == "review"
    available = client.get(f"{path}/{id}/actions", headers=headers("storekeeper")).json()
    assert set(available) == {"reject", "return_for_revision", "start_checks"}
    assert act(id, "start_checks", "storekeeper", actual_quantity=19).status_code == 422
    response = act(id, "return_for_revision", "storekeeper", actual_quantity=19,
                   comment="Уточните накладную")
    assert response.json()["status"] == "draft"
    assert response.json()["actual_quantity"] == 19
    assert act(id, "submit", "supplier", documents_complete=True, expected_quantity=19).status_code == 200
    assert act(id, "start_checks", "storekeeper", actual_quantity=19).json()["status"] == "checks"
    assert [entry["action"] for entry in history(id)] == [
        "create", "submit", "return_for_revision", "submit", "start_checks",
    ]


def test_invalid_action_and_role():
    id = create().json()["id"]
    response = act(id, "approve", "storekeeper")
    assert response.status_code == 409
    assert response.json()["error"] == "invalid_action"
    assert act(id, "submit", "storekeeper").status_code == 403
    assert [entry["action"] for entry in history(id)] == ["create"]


@pytest.mark.parametrize("first,second", [
    (("record_quality", "quality_control"), ("record_accounting", "accounting")),
    (("record_accounting", "accounting"), ("record_quality", "quality_control")),
])
def test_parallel_checks_and_receipt(first, second):
    id = create().json()["id"]
    assert act(id, "submit", "supplier").status_code == 200
    assert act(id, "start_checks", "storekeeper", actual_quantity=20).status_code == 200
    assert act(id, *first, result=True).json()["status"] == "checks"
    assert act(id, *first, result=True).status_code == 422
    assert act(id, *second, result=True).json()["status"] == "decision"
    assert act(id, "approve", "storekeeper").json()["status"] == "approved"
    assert act(id, "receive", "storekeeper").json()["status"] == "received"
    assert act(id, "expire", "system").status_code == 409


def test_empty_delivery_and_negative_check():
    id = create().json()["id"]
    assert act(id, "submit", "supplier").status_code == 200
    assert act(id, "reject", "storekeeper", actual_quantity=0).json()["status"] == "rejected"

    id = create().json()["id"]
    assert act(id, "submit", "supplier").status_code == 200
    assert act(id, "start_checks", "storekeeper", actual_quantity=20).status_code == 200
    assert act(id, "record_quality", "quality_control", result=False).status_code == 200
    assert act(id, "record_accounting", "accounting", result=True).json()["status"] == "decision"
    assert act(id, "approve", "storekeeper").status_code == 422
    assert act(id, "reject", "storekeeper").json()["status"] == "rejected"


def test_expiry_by_system():
    id = create().json()["id"]
    assert act(id, "submit", "supplier").status_code == 200
    assert act(id, "start_checks", "storekeeper", actual_quantity=20).status_code == 200
    assert act(id, "record_accounting", "accounting", result=True).status_code == 200
    assert act(id, "record_quality", "quality_control", result=True).status_code == 200
    assert act(id, "approve", "storekeeper").status_code == 200
    assert act(id, "expire", "storekeeper").status_code == 403
    assert act(id, "expire", "system").json()["status"] == "expired"


def test_filters_pagination_and_validation():
    supplier = str(uuid4())
    first = create(supplier_name=supplier).json()
    second = create(supplier_name=supplier).json()
    assert act(second["id"], "submit", "supplier").status_code == 200
    response = client.get(path, params={
        "supplier_name": supplier,
        "status": ["draft", "review"],
        "created_from": first["created_at"],
        "created_to": second["created_at"],
        "limit": 1,
        "offset": 1,
    })
    assert response.json() == {"items": [first], "total": 2}
    response = client.get(path, params={"limit": 101})
    assert response.status_code == 422
    assert set(response.json()) == {"error", "detail"}
    assert create(expected_quantity=0).status_code == 422
    assert client.get(f"{path}/{uuid4()}").status_code == 404
