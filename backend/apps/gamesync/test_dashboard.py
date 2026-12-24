"""Régressions de l'accueil et du calcul préparé par le scheduler."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone

from apps.events.models import Event, Signup
from apps.events.tests import make_character
from apps.polls.models import Proposal, Vote
from apps.polls.tests import make_poll

from . import dashboard, progress, rankings
from .models import WeeklyReport, WeeklyTitle
from .test_bounties import bounty, hunt, pk
from .test_rankings import NOW, gamedata, import_for, thrall  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("path", ["/api/events/upcoming/", "/api/polls/active/", "/api/sync/highlights/"])
def test_private_home(path, api_client):
    assert api_client.get(path).status_code in (401, 403)


def test_upcoming_filters_before_limiting_and_only_returns_my_signup(
    as_user, member, other_member, django_assert_num_queries
):
    now = timezone.now()

    def create(hours, **kwargs):
        return Event.objects.create(
            title="Raid", kind="raid", starts_at=now + timedelta(hours=hours), organizer=member, **kwargs
        )

    create(-9)
    create(-3, ends_at=now - timedelta(hours=1))
    create(-1, status="cancelled")
    running = create(-4, ends_at=now + timedelta(hours=1))
    events = [create(i) for i in range(1, 6)]
    Signup.objects.create(
        user=member,
        character=make_character(member, "Thrall"),
        event=running,
        role="tank",
        placement="confirmed",
        comment="Personnel",
    )
    client = as_user(member)
    with django_assert_num_queries(2):
        rows = client.get("/api/events/upcoming/").json()
    assert [e["id"] for e in rows] == [running.pk, *(e.pk for e in events[:3])]
    assert rows[0]["pending_count"] == 5
    events[-1].signup_deadline = now - timedelta(minutes=2)
    events[-1].save()
    Signup.objects.create(
        user=member, event=events[0], role="tank", character=running.signups.get().character
    )
    assert client.get("/api/events/upcoming/").json()[0]["pending_count"] == 3
    assert rows[0]["confirmed"]["tank"] == 1
    assert rows[0]["my_signup"] == {"status": "present", "placement": "confirmed"}
    assert not rows[0]["signups_open"] and rows[1]["signups_open"]
    assert "signups" not in rows[0] and "description" not in rows[0]
    assert as_user(other_member).get("/api/events/upcoming/").json()[0]["my_signup"] is None


def test_active_polls_do_not_load_votes_or_proposals(
    as_user, member, other_member, django_assert_num_queries
):
    make_poll(member, cancelled_at=timezone.now())
    make_poll(member, votes_in=timedelta(days=-1))
    make_poll(member)
    voting = make_poll(member, proposals_in=timedelta(hours=-1))
    proposal = Proposal.objects.create(poll=voting, author=other_member, text="Un choix")
    Vote.objects.create(proposal=proposal, user=member)
    client = as_user(member)
    with django_assert_num_queries(1):
        rows = client.get("/api/polls/active/").json()
    assert [r["status"] for r in rows] == ["votes", "proposals"]
    assert rows[0]["my_vote_count"] == 1 and "proposals" not in rows[0]
    assert as_user(other_member).get("/api/polls/active/").json()[0]["my_vote_count"] == 0


def test_highlights_never_read_snapshots_and_follow_bounty_changes(
    member, other_member, as_user, django_assert_num_queries
):
    hunt(other_member, "Player-1-J", "Jaina", pk(20, "Garrosh"))
    a = bounty(member, max_kills=2)
    b = bounty(member, max_kills=1)
    for i in range(5):
        WeeklyTitle.objects.create(
            week_start=NOW.date(),
            key=f"k{i}",
            label="Titre",
            user=other_member,
            character=other_member.characters.first(),
            value=i,
        )
    dashboard.refresh_dashboard()
    a.refresh_from_db()
    b.refresh_from_db()
    assert a.recorded_kills == b.recorded_kills == 1
    cache.clear()
    progress.reset_latest_snapshots()
    client = as_user(member)
    url = "/api/sync/highlights/"
    with patch.object(progress, "_merge_latest_snapshots", side_effect=AssertionError):
        with django_assert_num_queries(3):
            preview = client.get(url).json()
        assert len(preview["titles"]) == 5
        assert (
            preview["titles"][0]["character"]["color"] == other_member.characters.first().player_class.color
        )
        assert preview["bounty"]["id"] == a.pk and preview["bounty"]["kill_count"] == 1
        assert "dues" not in preview["bounty"] and "kills" not in preview["bounty"]
        recent = bounty(member, target="Voljin", max_kills=2)
        recent.created_at += timedelta(minutes=1)
        recent.save(update_fields=["created_at"])
        assert client.get(url).json()["bounty"]["id"] == recent.pk
        recent.cancelled_at = timezone.now()
        recent.save()
        assert client.get(url).json()["bounty"]["id"] == a.pk


def test_prepared_report_survives_worker_restart_and_expires(as_user, member):
    import_for(member, thrall())
    call_command("scan_reminders", dashboard=True)
    saved = WeeklyReport.objects.get()
    cache.clear()
    progress.reset_latest_snapshots()
    with patch.object(rankings, "compute_rankings", side_effect=AssertionError):
        assert as_user(member).get("/api/sync/rankings/").json() == saved.data
    assert dashboard.weekly_report(saved.computed_at + timedelta(minutes=6)) is None
    WeeklyReport.objects.update(computed_at=NOW - timedelta(hours=20, seconds=1))
    assert dashboard.weekly_report(NOW - timedelta(hours=20)) is None
    with patch.object(rankings, "compute_rankings", side_effect=RuntimeError), pytest.raises(RuntimeError):
        dashboard.refresh_dashboard()
    assert WeeklyReport.objects.get().data == saved.data


def test_mobs_share_journal_boundaries_and_weekly_top(member):
    data = thrall()
    data["counters"]["mobs"] = {str(i): i for i in range(1, 1001)}
    import_for(member, data)
    with patch.object(progress, "counters_at", wraps=progress.counters_at) as at:
        report = rankings.compute_rankings(now=NOW)
    assert at.call_count <= 8
    assert report["mob_of_week"]["current"] == report["mobs"][0]
    assert report["mobs"][0]["kills"] == 1000
