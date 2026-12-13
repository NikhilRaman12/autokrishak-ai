from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.core.security import hash_password, verify_password
from app.main import create_app


def _login(client: TestClient, username: str, password: str = "DemoPass@2026") -> dict:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_password_hashing_and_jwt_refresh_logout(temp_db: Path) -> None:
    hashed = hash_password("StrongPass#2026")
    assert verify_password("StrongPass#2026", hashed)
    assert not verify_password("WrongPass", hashed)

    app = create_app(db_path=temp_db)
    with TestClient(app) as client:
        # Unauthenticated rejected
        assert client.get("/api/v1/orders").status_code == 401

        auth = _login(client, "west.manager")
        headers = {"Authorization": f"Bearer {auth['access_token']}"}
        me = client.get("/api/v1/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["data"]["user"]["role_code"] == "DISTRIBUTOR_MANAGER"

        # Refresh token works
        ref = client.post("/api/v1/auth/refresh", json={"refresh_token": auth["refresh_token"]})
        assert ref.status_code == 200
        assert "access_token" in ref.json()["data"]

        # Logout revokes refresh session
        lo = client.post("/api/v1/auth/logout", json={"refresh_token": auth["refresh_token"]}, headers=headers)
        assert lo.status_code == 200
        ref_after = client.post("/api/v1/auth/refresh", json={"refresh_token": auth["refresh_token"]})
        assert ref_after.status_code == 401


def test_rbac_and_tenant_isolation(temp_db: Path) -> None:
    app = create_app(db_path=temp_db)
    with TestClient(app) as client:
        west_mgr = _login(client, "west.manager")
        west_staff = _login(client, "west.staff")
        south_mgr = _login(client, "south.manager")
        ret_ap = _login(client, "retailer.ap")
        ret_mh = _login(client, "retailer.mh")

        # 1. Cross-distributor isolation: west.manager cannot access DIST-SOUTH-01 dealers or orders
        cross_dlr = client.get(
            "/api/v1/dealers?distributor_id=DIST-SOUTH-01",
            headers={"Authorization": f"Bearer {west_mgr['access_token']}"},
        )
        assert cross_dlr.status_code == 403

        # 2. Cross-distributor order approval blocked
        cross_ord = client.post(
            "/api/v1/orders/ORD-2026-1003/approve",
            json={"decision": "APPROVED", "notes": "Cross tenant attempt"},
            headers={"Authorization": f"Bearer {west_mgr['access_token']}"},
        )
        assert cross_ord.status_code in {400, 403, 404}

        # 3. Unauthorized role (ORDER_STAFF & RETAILER) cannot approve orders
        staff_approve = client.post(
            "/api/v1/orders/ORD-2026-1003/approve",
            json={"decision": "APPROVED", "notes": "Staff attempt"},
            headers={"Authorization": f"Bearer {west_staff['access_token']}"},
        )
        assert staff_approve.status_code == 403

        ret_approve = client.post(
            "/api/v1/orders/ORD-2026-1003/approve",
            json={"decision": "APPROVED", "notes": "Retailer attempt"},
            headers={"Authorization": f"Bearer {ret_ap['access_token']}"},
        )
        assert ret_approve.status_code == 403

        # 4. Retailer isolation: retailer.ap only sees DLR-104 orders, not DLR-101 or DLR-107
        ap_orders = client.get(
            "/api/v1/orders",
            headers={"Authorization": f"Bearer {ret_ap['access_token']}"},
        ).json()["data"]["orders"]
        assert all(o["dealer_code"] == "DLR-104" for o in ap_orders)

        mh_orders = client.get(
            "/api/v1/orders",
            headers={"Authorization": f"Bearer {ret_mh['access_token']}"},
        ).json()["data"]["orders"]
        assert all(o["dealer_code"] == "DLR-101" for o in mh_orders)

        # Retailer AP cannot fetch Retailer TN's order detail
        tn_ord_detail = client.get(
            "/api/v1/orders/ORD-2026-1004",
            headers={"Authorization": f"Bearer {ret_ap['access_token']}"},
        )
        assert tn_ord_detail.status_code == 404

        # South manager can inspect ORD-2026-1003
        south_ord = client.get(
            "/api/v1/orders/ORD-2026-1003",
            headers={"Authorization": f"Bearer {south_mgr['access_token']}"},
        )
        assert south_ord.status_code == 200
