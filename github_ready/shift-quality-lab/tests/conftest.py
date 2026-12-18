"""Function-scoped deterministic fixtures, never a shared mutable result."""
from copy import deepcopy
import pytest

_BASE = {
    "sites": [
        {"site_id": "SITE-A", "employees": ["E001", "E001"],
         "rows": [{"shift_id": "A1", "employee_id": "E001", "site_id": "SITE-A", "minutes": 60, "status": "completed"},
                  {"shift_id": "A2", "employee_id": "E001", "site_id": "SITE-A", "minutes": -1, "status": "completed"}]},
        {"site_id": "SITE-B", "employees": ["E002", "E002"],
         "rows": [{"shift_id": "B1", "employee_id": "E002", "site_id": "SITE-B", "minutes": 30, "status": "completed"},
                  {"shift_id": "B2", "employee_id": "E002", "site_id": "SITE-B", "minutes": 15, "status": "unknown"}]}
    ], "review": {"rejected": []}
}


@pytest.fixture
def bundle_factory():
    return lambda: deepcopy(_BASE)


@pytest.fixture
def site_bundle(bundle_factory):
    return bundle_factory()


def pytest_addoption(parser):
    parser.addoption("--reverse-order", action="store_true", help="reverse collected test order deterministically")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--reverse-order"):
        items.reverse()
