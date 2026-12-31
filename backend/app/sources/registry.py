from app.sources.ashby import AshbySource
from app.sources.boards import (
    AdzunaSource,
    CareerjetSource,
    JoobleSource,
    MuseSource,
    RemotiveSource,
    SmartRecruitersSource,
    UsaJobsSource,
)
from app.sources.fixture import FixtureSource
from app.sources.greenhouse import GreenhouseSource
from app.sources.lever import LeverSource


def all_sources():
    return [
        FixtureSource(),
        GreenhouseSource(),
        LeverSource(),
        AshbySource(),
        RemotiveSource(),
        MuseSource(),
        AdzunaSource(),
        UsaJobsSource(),
        JoobleSource(),
        CareerjetSource(),
        SmartRecruitersSource(),
    ]
