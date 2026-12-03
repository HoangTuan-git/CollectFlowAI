"""Test CỤM (docs/09 §0): chạy trong container `cluster-tests` của project `collectflow-ct`, gọi qua api-gateway.
Dữ liệu = seed demo của cụm test (không phải cụm dev). Mật khẩu demo đọc từ biến môi trường, không in ra."""
import os

import httpx
import pytest

BASE = os.environ.get("GATEWAY_URL", "http://gateway:8080/api")


@pytest.fixture(scope="session")
def api():
    with httpx.Client(base_url=BASE, timeout=120.0) as c:
        yield c


def _login(api, email):
    r = api.post("/auth/login", json={"email": email, "password": os.environ["DEMO_PASSWORD"]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def staff(api):
    return _login(api, "staff@demo.local")


@pytest.fixture(scope="session")
def staff2(api):
    return _login(api, "staff2@demo.local")


@pytest.fixture(scope="session")
def admin(api):
    return _login(api, "admin@demo.local")


@pytest.fixture(scope="session")
def manager(api):
    """K15: Kế toán trưởng — mọi thao tác NGHIỆP VỤ cấp cao (duyệt vượt hạn mức nhân viên, duyệt văn bản)."""
    return _login(api, "manager@demo.local")
