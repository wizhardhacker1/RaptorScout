from app.sources.remote_boards import RemoteOkSource, WeWorkRemotelySource
from app.services.resolve import resolve_job, source_label


def test_remote_ok_and_wwr_use_recorded_fixtures():
    remote = RemoteOkSource().fetch({})
    assert remote
    assert remote[0].source == "remoteok"
    assert remote[0].raw["attribution"] == "Remote OK"
    assert "remoteok.com" in remote[0].url
    resolved = resolve_job(
        {
            "source": remote[0].source,
            "external_id": remote[0].external_id,
            "company": remote[0].company,
            "title": remote[0].title,
            "url": remote[0].url,
            "apply_url": remote[0].apply_url,
            "description": remote[0].description,
        }
    )
    assert resolved["ats_type"] == "greenhouse"

    wwr = WeWorkRemotelySource().fetch({})
    assert wwr
    assert wwr[0].company == "Northline Systems"
    assert wwr[0].raw["attribution"] == "We Work Remotely"
    assert source_label("remoteok") == "via Remote OK"
    assert source_label("adzuna") == "via Adzuna"
    unresolved = resolve_job(
        {
            "source": "remoteok",
            "external_id": "no-ats",
            "company": "Northline Systems",
            "title": "Remote Support",
            "url": "https://remoteok.com/remote-jobs/remote-support-northline-9",
            "apply_url": "https://remoteok.com/remote-jobs/remote-support-northline-9",
            "description": "customer support",
        }
    )
    assert unresolved["needs_login"] is False
    assert unresolved["ats_type"] == ""
