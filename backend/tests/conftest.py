import pytest
from app.core.config import settings


@pytest.fixture(autouse=True)
def disable_agency_pin_by_default(monkeypatch):
    monkeypatch.setattr(settings, "AGENCY_ACCESS_PIN", "")
