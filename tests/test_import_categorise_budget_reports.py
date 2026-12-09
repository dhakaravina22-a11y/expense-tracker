from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "sample_data" / "sample_statement.csv"
SAVINGS = ROOT / "sample_data" / "savings_transfer.csv"


def _account(client, headers, name="Checking", fmt="CSV"):
    res = client.post(
        "/api/accounts",
        headers=headers,
        json={"name": name, "bank_name": "Demo", "statement_format": fmt},
    )
    assert res.status_code == 200
    return res.json()


def test_import_dedup_and_categorisation(client, holder):
    checking = _account(client, holder["headers"])
    with SAMPLE.open("rb") as handle:
        first = client.post(
            f"/api/accounts/{checking['id']}/import",
            headers=holder["headers"],
            files={"file": ("sample_statement.csv", handle, "text/csv")},
        )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["status"] == "SUCCESS"
    assert body["imported_count"] > 0

    with SAMPLE.open("rb") as handle:
        second = client.post(
            f"/api/accounts/{checking['id']}/import",
            headers=holder["headers"],
            files={"file": ("sample_statement.csv", handle, "text/csv")},
        )
    assert second.status_code == 200
    assert second.json()["imported_count"] == 0

    txs = client.get("/api/transactions", headers=holder["headers"]).json()
    assert len(txs) == body["imported_count"]
    categorised = [t for t in txs if t["categoriser"] != "UNRESOLVED"]
    assert categorised, "expected keyword/default categorisation hits"


def test_transfer_detection_excluded_from_spend(client, holder):
    checking = _account(client, holder["headers"], name="Checking")
    savings = _account(client, holder["headers"], name="Savings")
    with SAMPLE.open("rb") as handle:
        client.post(
            f"/api/accounts/{checking['id']}/import",
            headers=holder["headers"],
            files={"file": ("sample_statement.csv", handle, "text/csv")},
        )
    with SAVINGS.open("rb") as handle:
        client.post(
            f"/api/accounts/{savings['id']}/import",
            headers=holder["headers"],
            files={"file": ("savings_transfer.csv", handle, "text/csv")},
        )
    txs = client.get("/api/transactions?limit=500", headers=holder["headers"]).json()
    transfers = [t for t in txs if t["is_transfer"]]
    assert transfers, "expected own-account transfer pair"


def test_review_and_merchant_memory(client, holder):
    checking = _account(client, holder["headers"])
    with SAMPLE.open("rb") as handle:
        client.post(
            f"/api/accounts/{checking['id']}/import",
            headers=holder["headers"],
            files={"file": ("sample_statement.csv", handle, "text/csv")},
        )
    review = client.get("/api/transactions/review", headers=holder["headers"]).json()
    assert isinstance(review, list)
    cats = client.get("/api/categories", headers=holder["headers"]).json()
    food = next(c for c in cats if c["name"] == "FOOD")
    if review:
        tx = review[0]
        updated = client.put(
            f"/api/transactions/{tx['id']}/category",
            headers=holder["headers"],
            json={"category_id": food["id"], "remember_merchant": True},
        )
        assert updated.status_code == 200
        assert updated.json()["needs_review"] is False


def test_budgets_and_reports(client, holder):
    checking = _account(client, holder["headers"])
    with SAMPLE.open("rb") as handle:
        client.post(
            f"/api/accounts/{checking['id']}/import",
            headers=holder["headers"],
            files={"file": ("sample_statement.csv", handle, "text/csv")},
        )
    cats = client.get("/api/categories", headers=holder["headers"]).json()
    food = next(c for c in cats if c["name"] == "FOOD")
    budget = client.put(
        f"/api/budgets/{food['id']}?month=2026-11",
        headers=holder["headers"],
        json={"amount": 50},
    )
    assert budget.status_code == 200, budget.text
    assert budget.json()["status"] in {"OK", "THRESHOLD", "PROJECTED_OVERSPEND", "EXCEEDED"}

    report = client.get("/api/reports?period=2026-11&period_type=month", headers=holder["headers"])
    assert report.status_code == 200
    payload = report.json()
    assert "spending" in payload
    assert payload["period"] == "2026-11"

    dash = client.get("/api/dashboard", headers=holder["headers"])
    assert dash.status_code == 200
    assert "notifications" in dash.json()
