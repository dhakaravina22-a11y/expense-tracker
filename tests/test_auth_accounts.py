def test_register_login_and_viewer(client, holder):
    me = client.get("/api/auth/me", headers=holder["headers"])
    assert me.status_code == 200
    assert me.json()["role"] == "ACCOUNT_HOLDER"

    viewer = client.post(
        "/api/auth/register",
        json={
            "email": "viewer@example.com",
            "full_name": "Family Viewer",
            "password": "secret12",
            "role": "HOUSEHOLD_VIEWER",
            "household_owner_email": "holder@example.com",
        },
    )
    assert viewer.status_code == 200
    assert viewer.json()["user"]["role"] == "HOUSEHOLD_VIEWER"

    login = client.post("/api/auth/login", json={"email": "holder@example.com", "password": "secret12"})
    assert login.status_code == 200


def test_create_account_and_category(client, holder):
    acc = client.post(
        "/api/accounts",
        headers=holder["headers"],
        json={"name": "Checking", "bank_name": "Demo Bank", "statement_format": "CSV"},
    )
    assert acc.status_code == 200
    cats = client.get("/api/categories", headers=holder["headers"])
    assert cats.status_code == 200
    names = {c["name"] for c in cats.json()}
    assert "FOOD" in names
    created = client.post("/api/categories", headers=holder["headers"], json={"name": "pets"})
    assert created.status_code == 200
    assert created.json()["name"] == "PETS"
