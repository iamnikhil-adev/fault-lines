"""Event clustering (PLAN 3.4) and shock bins (PLAN 8.2). Times are minutes since the Unix epoch."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

CLUSTER_MINUTES = 30
SHOCK_BIN_MINUTES = 60
SHOCK_UPSTREAMS = 5
IMPACTS = ("none", "minor", "major", "critical")


@dataclass(frozen=True)
class Incident:
    service: str
    start: int  # first-post time
    end: int  # resolved time
    impact: str  # one of IMPACTS
    components: frozenset[str] = frozenset()  # listed in the first update; empty = unknown


@dataclass(frozen=True)
class Event:
    service: str
    start: int
    impact: str  # highest among members
    members: tuple[Incident, ...]


def cluster_events(incidents: Iterable[Incident]) -> list[Event]:
    """One service's incidents starting within 30 minutes of a cluster's first start are one
    event; if both sides list components they must also share one. Sorted by (start, service)."""
    clusters: dict[str, list[list[Incident]]] = {}
    for incident in sorted(incidents, key=lambda i: (i.start, i.service, i.end)):
        open_clusters = clusters.setdefault(incident.service, [])
        for members in reversed(open_clusters):
            if incident.start - members[0].start > CLUSTER_MINUTES:
                continue
            seen = frozenset().union(*(m.components for m in members))
            if not seen or not incident.components or seen & incident.components:
                members.append(incident)
                break
        else:
            open_clusters.append([incident])
    events = [
        Event(
            service,
            members[0].start,
            max((m.impact for m in members), key=IMPACTS.index),
            tuple(members),
        )
        for service, groups in clusters.items()
        for members in groups
    ]
    return sorted(events, key=lambda e: (e.start, e.service))


def busy_bins(incidents: Iterable[Incident]) -> dict[int, set[str]]:
    """Hour bin -> services in incident during it."""
    bins: dict[int, set[str]] = {}
    for incident in incidents:
        last = max(incident.end, incident.start)
        for b in range(incident.start // SHOCK_BIN_MINUTES, last // SHOCK_BIN_MINUTES + 1):
            bins.setdefault(b, set()).add(incident.service)
    return bins


def is_shock(time: int, upstream_busy: Mapping[int, set[str]], pair: Sequence[str]) -> bool:
    """True if at least 5 distinct upstreams outside the pair are in incident in this hour."""
    others = upstream_busy.get(time // SHOCK_BIN_MINUTES, set()) - set(pair)
    return len(others) >= SHOCK_UPSTREAMS
