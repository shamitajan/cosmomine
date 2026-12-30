from __future__ import annotations

from pathlib import Path

import pytest

from cosmomine.astro.mapping import MappingConfig, Selection
from cosmomine.crypto.keys import SecretKey, generate_key
from cosmomine.service import Cosmomine

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def app(tmp_path: Path) -> Cosmomine:
    return Cosmomine(tmp_path / "home")


@pytest.fixture
def key() -> SecretKey:
    return generate_key()


@pytest.fixture
def config(app: Cosmomine) -> MappingConfig:
    """Uses the SYNTHETIC catalogue, so these tests need no astronomical data."""
    return MappingConfig.for_catalogue(app.catalogue("synthetic-fixture-400"), "2026.5", selection=Selection(count=32))
