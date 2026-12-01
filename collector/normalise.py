"""Source payloads -> canonical incidents (PLAN 3.4, 7).

The Worker (TypeScript) must produce byte-identical canonical JSON for the same fixtures, so:
keys sorted, no spaces, non-ASCII literal, times as UTC "YYYY-MM-DDTHH:MM:SS.sssZ", strings
sorted by Unicode code point, "\\r\\n" -> "\\n", NUL removed, lone surrogates -> U+FFFD.
"""

import hashlib
import json
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ValidationError

NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/fault-lines")
LATE_POST = timedelta(minutes=5)
SURROGATE = re.compile("[\ud800-\udfff]")

ZONED = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:?\d\d)", re.ASCII)
DIGITS = re.compile(r"-?\d+", re.ASCII)

Canonical = dict[str, Any]


@dataclass
class Result:
    incidents: list[Canonical] = field(default_factory=list)
    quarantine: list[dict[str, str]] = field(default_factory=list)


# --- inbound shapes (validation at the boundary) ------------------------------


# The same inputs must pass here and in the Worker, so pydantic's looser coercions are refused.
def _zoned_text(value: object) -> object:
    if not (isinstance(value, str) and ZONED.fullmatch(value)):
        raise ValueError("not a zoned timestamp")
    return value


def _integer(value: object) -> object:
    if type(value) is int or (isinstance(value, str) and DIGITS.fullmatch(value)):
        return value
    raise ValueError("not an integer")


Time = Annotated[AwareDatetime, BeforeValidator(_zoned_text)]
Int = Annotated[int, BeforeValidator(_integer)]


class _Component(BaseModel):
    name: str


class _SpUpdate(BaseModel):
    id: str
    status: str
    body: str | None = None
    created_at: Time
    affected_components: list[_Component] | dict[str, str] | None = None


class _SpIncident(BaseModel):
    id: str
    name: str
    impact: str
    created_at: Time
    resolved_at: Time | None = None
    scheduled_for: Time | None = None
    incident_updates: list[_SpUpdate]


class _GcpUpdate(BaseModel):
    when: Time
    created: Time
    text: str
    status: str


class _GcpIncident(BaseModel):
    id: str
    begin: Time
    created: Time
    end: Time | None = None
    external_desc: str
    severity: str
    status_impact: str
    updates: list[_GcpUpdate]


class _AwsLog(BaseModel):
    message: str
    status: Int
    timestamp: Int


class _AwsEvent(BaseModel):
    arn: str
    summary: str
    status: Int
    date: Int
    event_log: list[_AwsLog]


# --- canonical form -----------------------------------------------------------


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def content_hash(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def clean(text: str) -> str:
    return SURROGATE.sub("�", text.replace("\r\n", "\n").replace("\x00", ""))


def to_millis(moment: datetime) -> datetime:
    """UTC with anything finer than a millisecond dropped, as the Worker sees it."""
    moment = moment.astimezone(UTC)
    return moment.replace(microsecond=moment.microsecond // 1000 * 1000)


def iso(moment: datetime) -> str:
    moment = moment.astimezone(UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def uid(*parts: str) -> str:
    return str(uuid.uuid5(NAMESPACE, ":".join(parts)))


@dataclass(frozen=True)
class _Update:
    external_id: str
    status: str
    body: str
    created_at: datetime


def _build(
    service: str,
    external_id: str,
    title: str,
    impact_raw: str,
    impact: str,
    created_at: datetime,
    resolved_at: datetime | None,
    updates: list[_Update],
    first_components: Callable[[str], list[str]] | None = None,
) -> Canonical:
    ordered = sorted(updates, key=lambda u: (to_millis(u.created_at), u.external_id))
    rows = []
    for update in ordered:
        row = {
            "external_id": clean(update.external_id),
            "status": clean(update.status),
            "body": clean(update.body),
            "created_at": iso(update.created_at),
        }
        row["content_hash"] = content_hash(row)
        row["uid"] = uid("update", service, external_id, update.external_id)
        rows.append(row)
    components: list[str] = []
    if first_components and ordered:
        components = sorted({clean(name) for name in first_components(ordered[0].external_id)})
    first_post = ordered[0].created_at if ordered else created_at
    incident: Canonical = {
        "service": service,
        "external_id": clean(external_id),
        "title": clean(title),
        "impact_raw": clean(impact_raw),
        "impact": impact,
        "created_at": iso(created_at),
        "resolved_at": iso(resolved_at) if resolved_at else None,
        # PLAN 3.4: no platform flag, so late-posted = first update after, or <=5 min before, end
        "backfilled": resolved_at is not None
        and to_millis(first_post) >= to_millis(resolved_at) - LATE_POST,
        "components": components,
    }
    incident["content_hash"] = content_hash(incident)
    incident["uid"] = uid("incident", service, external_id)
    incident["updates"] = rows
    return incident


def _quarantined(result: Result, source: str, service: str, reason: str, payload: object) -> None:
    result.quarantine.append(
        {
            "source": source,
            "service_slug": service,
            "reason": reason[:500],
            "payload": clean(canonical_json(payload))[:100_000],
        }
    )


# --- adapters ------------------------------------------------------------------


NO_COMPONENT = "No components were affected by this update."


def component_names(listed: list[_Component] | dict[str, str] | None) -> list[str]:
    """Old Statuspage records give a list of {name}, some give {component id: name}; a few use a
    placeholder sentence for "none". Both shapes are read, the placeholder is dropped."""
    names = list(listed.values()) if isinstance(listed, dict) else [c.name for c in listed or []]
    return [name for name in names if name != NO_COMPONENT]


def statuspage(service: str, payloads: list[object]) -> Result:
    """Statuspage `incidents/{id}.json` bodies, or entries of a compatible `incidents.json`."""
    result = Result()
    for payload in payloads:
        try:
            raw = _SpIncident.model_validate(payload)
        except ValidationError as error:
            _quarantined(result, "statuspage", service, str(error), payload)
            continue
        if raw.scheduled_for or raw.impact == "maintenance":
            continue  # scheduled maintenance is excluded (PLAN 3.1)
        if raw.impact not in ("none", "minor", "major", "critical"):
            _quarantined(result, "statuspage", service, f"impact {raw.impact!r}", payload)
            continue
        components = {u.id: component_names(u.affected_components) for u in raw.incident_updates}
        result.incidents.append(
            _build(
                service,
                raw.id,
                raw.name,
                raw.impact,
                raw.impact,
                raw.created_at,
                raw.resolved_at,
                [_Update(u.id, u.status, u.body or "", u.created_at) for u in raw.incident_updates],
                components.__getitem__,
            )
        )
    return result


GCP_IMPACT = {"low": "minor", "medium": "major", "high": "critical"}


def gcp(service: str, payloads: list[object]) -> Result:
    """Entries of Google Cloud `incidents.json`. Affected products are the final list, so no
    first-update components are taken from them."""
    result = Result()
    for payload in payloads:
        try:
            raw = _GcpIncident.model_validate(payload)
        except ValidationError as error:
            _quarantined(result, "gcp", service, str(error), payload)
            continue
        if raw.severity not in GCP_IMPACT:
            _quarantined(result, "gcp", service, f"severity {raw.severity!r}", payload)
            continue
        result.incidents.append(
            _build(
                service,
                raw.id,
                raw.external_desc,
                f"{raw.severity}/{raw.status_impact}",
                GCP_IMPACT[raw.severity],
                raw.created,
                raw.end,
                [_Update(iso(u.created), u.status, u.text, u.when) for u in raw.updates],
            )
        )
    return result


AWS_IMPACT = ("none", "minor", "major", "critical")  # status codes 0-3


def aws(service: str, payloads: list[object]) -> Result:
    """Events of the AWS public history feed (the values of its top-level object, flattened).
    An event counts as resolved when its summary starts with "[RESOLVED]"."""
    result = Result()
    for payload in payloads:
        try:
            raw = _AwsEvent.model_validate(payload)
            codes = [raw.status, *(log.status for log in raw.event_log)]
            if not raw.event_log or not all(0 <= c < len(AWS_IMPACT) for c in codes):
                raise ValueError("empty event log or unknown status code")
            logs = sorted(raw.event_log, key=lambda log: log.timestamp)
            times = [datetime.fromtimestamp(log.timestamp, UTC) for log in logs]
            started = datetime.fromtimestamp(raw.date, UTC)
        except (ValidationError, ValueError, OverflowError, OSError) as error:
            _quarantined(result, "aws", service, str(error), payload)
            continue
        resolved = raw.summary.startswith("[RESOLVED]")
        result.incidents.append(
            _build(
                service,
                raw.arn,
                raw.summary.removeprefix("[RESOLVED]").strip(),
                str(max(codes)),
                AWS_IMPACT[max(codes)],
                started,
                times[-1] if resolved else None,
                [
                    _Update(str(log.timestamp), str(log.status), log.message, when)
                    for log, when in zip(logs, times, strict=True)
                ],
            )
        )
    return result


ADAPTERS = {"statuspage": statuspage, "gcp": gcp, "aws": aws}
