"""Test case-service (D15 M4): case + ledger + customer THẬT cùng tiến trình (tests/core.py), dịch vụ khác giả."""
import pytest

from tests.core import CORE, RoutedClient, fakes, login  # noqa: F401  (core đặt biến môi trường trước khi import service)


@pytest.fixture()
def seeded():
    CORE.fresh()
    yield CORE.case_db
    CORE.close()


@pytest.fixture()
def db(seeded):
    return seeded


@pytest.fixture()
def client(seeded):
    return RoutedClient()


@pytest.fixture()
def admin_h(client):
    return login("admin@demo.local")


@pytest.fixture()
def manager_h(client):
    return login("manager@demo.local")


@pytest.fixture()
def staff_h(client):
    return login("staff@demo.local")


@pytest.fixture()
def staff2_h(client):
    return login("staff2@demo.local")
