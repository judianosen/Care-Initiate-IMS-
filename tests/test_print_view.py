import pytest
from fastapi.testclient import TestClient

import main


def test_print_view_renders_signature(monkeypatch):
    client = TestClient(main.app)

    dummy_request = {
        "id": 123,
        "title": "Test Purchase",
        "requested_by": "Alice",
        "total_estimated": 1000,
    }

    dummy_items = [
        {"description": "Item A", "quantity": 2, "unit_cost": 500, "total_cost": 1000}
    ]

    dummy_approvals = [
        {
            "stage": "procurement_officer",
            "action": "Signed",
            "status": "Signed",
            "user_name": "Alice PO",
            "action_date": "01/01/2026",
        }
    ]

    monkeypatch.setattr(main, "get_procurement_request", lambda _id: dummy_request)
    monkeypatch.setattr(main, "get_procurement_request_items", lambda _id: dummy_items)
    monkeypatch.setattr(main, "get_procurement_request_approvals", lambda _id: dummy_approvals)

    resp = client.get("/procurement/requests/123/print")
    assert resp.status_code == 200
    text = resp.text
    assert "Test Purchase" in text
    assert "Alice PO" in text
    assert "Prepared By" in text
    assert "Item A" in text
