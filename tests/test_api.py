"""Integration tests for FastAPI backend endpoints, validation, and error handling."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["service"] == "NEXCHAIN AI"
    assert "database_connected" in data


def test_invalid_view_rejected() -> None:
    resp = client.get("/api/v1/views/invalid_view_name")
    assert resp.status_code == 400


def test_predict_validation_rejects_bad_input() -> None:
    resp = client.post(
        "/api/v1/predict",
        json={
            "shipping_mode": "Teleport",
            "market": "Europe",
            "order_region": "Western Europe",
            "customer_segment": "Consumer",
            "payment_type": "DEBIT",
            "department_name": "Fan Shop",
            "category_name": "Cleats",
            "unit_price": -10,
            "quantity": 0,
        },
    )
    assert resp.status_code == 422


def test_predict_and_copilot_live() -> None:
    health = client.get("/health").json()
    if not health.get("database_connected"):
        pytest.skip("SQLite DB not initialized.")

    kpi_resp = client.get("/api/v1/kpis")
    assert kpi_resp.status_code == 200
    assert kpi_resp.json()["total_orders"] > 0

    cop_resp = client.post("/api/v1/copilot/ask", json={"question": "Which shipping mode performs best?"})
    assert cop_resp.status_code == 200
    assert cop_resp.json()["data_backed"] is True

    if health.get("model_artifact_ready"):
        pred_resp = client.post(
            "/api/v1/predict",
            json={
                "shipping_mode": "First Class",
                "market": "Europe",
                "order_region": "Western Europe",
                "customer_segment": "Consumer",
                "payment_type": "DEBIT",
                "department_name": "Fan Shop",
                "category_name": "Cleats",
                "customer_country": "United States",
                "customer_state_clean": "CA",
                "unit_price": 199.99,
                "quantity": 1,
                "discount_rate": 0.1,
                "order_date": "2017-10-15 14:00:00",
            },
        )
        assert pred_resp.status_code == 200
        assert 0 <= pred_resp.json()["late_delivery_probability_pct"] <= 100


def test_web_app_and_analytics_bundle_endpoints() -> None:
    r_index = client.get("/")
    assert r_index.status_code == 200
    assert "NEXCHAIN" in r_index.text
    assert "cdn.jsdelivr.net" in r_index.headers.get("content-security-policy", "")

    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/logo.svg").status_code == 200

    health = client.get("/health").json()
    if health.get("database_connected"):
        assert client.get("/api/v1/analytics/filter-options").status_code == 200
        assert client.get("/api/v1/analytics/profitability").status_code == 200
        assert client.get("/api/v1/analytics/regional").status_code == 200

        ord_resp = client.get("/api/v1/orders/explorer?loss_only=true&limit=10&sort=profit_asc")
        assert ord_resp.status_code == 200
        assert ord_resp.json()["total_rows"] > 0
        assert len(ord_resp.json()["rows"]) <= 10

        # Invalid sort / SQL-injection search attempt stays safe and parameterized
        inj_resp = client.get("/api/v1/orders/explorer?search=' OR 1=1;--&sort=DROP_TABLE")
        assert inj_resp.status_code == 200
        assert inj_resp.json()["total_rows"] == 0

    if health.get("model_artifact_ready"):
        cmp_resp = client.post(
            "/api/v1/predict/compare-modes",
            json={
                "shipping_mode": "First Class",
                "market": "Europe",
                "order_region": "Western Europe",
                "customer_segment": "Consumer",
                "payment_type": "DEBIT",
                "department_name": "Fan Shop",
                "category_name": "Cleats",
                "customer_country": "United States",
                "customer_state_clean": "CA",
                "unit_price": 199.99,
                "quantity": 1,
                "discount_rate": 0.1,
                "order_date": "2017-10-15 14:00:00",
            },
        )
        assert cmp_resp.status_code == 200
        cmp_data = cmp_resp.json()
        assert len(cmp_data["comparisons"]) == 4
        assert cmp_data["max_risk_reduction_pct"] >= 0
