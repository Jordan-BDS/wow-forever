"""Calculs partagés entre toutes les visites, effectués par le scheduler."""

from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from . import bounties, progress, rankings
from .models import Bounty, WeeklyReport
from .services import PARIS

REPORT_ID = 1


def refresh_dashboard(now: datetime | None = None) -> None:
    """Une seule fusion pour le classement et toutes les primes. Publication atomique après calcul."""
    now = now or timezone.now()
    snapshots = progress.latest_snapshots()
    report = rankings.compute_rankings(now=now, snapshots=snapshots)
    active = list(Bounty.objects.filter(cancelled_at=None))
    changed = []
    if active:
        kills = bounties.kills_from_snapshots(snapshots)
        for bounty in active:
            count = len(bounties.bounty_kills(bounty, kills))
            if count != bounty.recorded_kills:
                bounty.recorded_kills = count
                changed.append(bounty)

    with transaction.atomic():
        if changed:
            Bounty.objects.bulk_update(changed, ["recorded_kills"])
        WeeklyReport.objects.update_or_create(pk=REPORT_ID, defaults={"computed_at": now, "data": report})


def weekly_report(now: datetime) -> dict | None:
    """Repli sur le calcul normal de la page détaillée si le scheduler manque plusieurs passages."""
    row = WeeklyReport.objects.filter(
        pk=REPORT_ID, computed_at__gte=now - timedelta(minutes=5), computed_at__lte=now
    ).first()
    if not row or row.computed_at.astimezone(PARIS).date() != now.astimezone(PARIS).date():
        return None
    return row.data
