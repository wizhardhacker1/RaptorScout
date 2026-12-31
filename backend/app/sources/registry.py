from app.sources.ashby import AshbySource
from app.sources.fixture import FixtureSource
from app.sources.greenhouse import GreenhouseSource
from app.sources.lever import LeverSource


def all_sources():
    return [FixtureSource(), GreenhouseSource(), LeverSource(), AshbySource()]
