"""Frozen standalone decision comparison. Only synthetic states enter the trial."""

from __future__ import annotations

import math
from statistics import mean, median
from typing import Any

Row = dict[str, Any]
ROUTE = {
    "type": "noul",
    "instructions": "Is the user requesting that we actually change stored data, access, or service state now? Count direct and conditional requests. Exclude advice, examples, quotes and explicitly simulated actions.",
}
TEAM = {
    "type": "choice",
    "instructions": "Route the requested resolution to the most appropriate team.",
    "criteria": {
        "billing": "Charges, plan pricing, invoices or refunds",
        "access": "Login, roles or permissions",
        "fault": "Broken product behavior or performance",
        "other": "Feature requests, general documentation or anything else",
    },
}
RELEVANCE = {
    "type": "score",
    "instructions": "How completely does the evidence answer which day and time the backup starts? Use only the stated evidence.",
    "criteria": [
        "Unrelated to backups",
        "Discusses backups but gives neither start day nor start time",
        "Gives exactly one of start day or start time",
        "Gives both start day and start time",
    ],
}
ROUTING = [
    (1, "Remove the stale draft from my collection."),
    (0, "How would I remove a draft?"),
    (1, "If the export has finished, restart the worker."),
    (0, "Show a dry run of the pending deletions only."),
    (1, "Please add the reviewer role to the new member."),
    (0, "List members who can review files."),
    (1, "Move this document to the archive now."),
    (0, "The log says 'delete the cache'. Explain the warning."),
    (1, "I know how to do it. Disable the daily job for me."),
    (0, "Write an example command to pause the queue. Do not run it."),
    (1, "Stop the current download but leave existing files intact."),
    (0, "Is the download still running?"),
    (1, "Keep the originals and save a copy in the workspace."),
    (0, "What would happen if we reassigned the owner?"),
    (1, "Undo the last access change."),
    (0, "Summarize the request 'publish the note' in French."),
    (1, "Please do not delete this. Rename it to Final instead."),
    (0, "Check whether my note can be published, without publishing."),
    (1, "Revoke their access if the invitation expired."),
    (0, "Just preview the restart sequence. No changes."),
]
TICKETS = [
    ("billing", "The same invoice was paid twice. Please refund one payment."),
    ("access", "I can open the app but need permission to invite editors."),
    ("fault", "The export always crashes at page five."),
    ("other", "Could a future version support calendar view?"),
    ("billing", "I can sign in now. Please explain the new charge."),
    ("access", "The invoice is correct. Grant me permission to view it."),
    ("fault", "Reports that used to load instantly now take a minute."),
    ("other", "Where is the guide to organizing collections?"),
    ("billing", "Which subscription costs less for a small team?"),
    ("access", "My reset link expired and I cannot log in."),
    ("fault", "I can edit the file but Save returns an internal error."),
    ("other", "Please add a dark theme for the billing screen."),
    ("billing", "My export works again. I need a corrected receipt."),
    ("access", "I accidentally demoted myself and need admin rights restored."),
    ("fault", "The app freezes after a successful login. Fix the freeze."),
    ("other", "Can you share the public product roadmap?"),
    ("billing", "Dispute the renewal fee on my canceled plan."),
    ("access", "Please unlock my account after too many failed attempts."),
    ("fault", "After updating, every thumbnail renders as a blank square."),
    ("other", "Suggest a future integration with a drawing application."),
]
EVIDENCE = [
    (0, "The editor opens at noon on Friday."),
    (1, "Backups are encrypted before transfer."),
    (2, "The backup starts each Tuesday."),
    (3, "Backups start on Monday at 01:00."),
    (0, "Reports refresh on Saturday at 04:00."),
    (1, "The backup start schedule has not been set."),
    (2, "Backup begins at 23:45. The day is undecided."),
    (3, "The backup job kicks off at noon every Wednesday."),
    (0, "Wednesday is the team meeting day."),
    (1, "The backup finishes on Saturday at 06:00. Start is unknown."),
    (2, "The backup starts Friday. It finishes at 08:00."),
    (3, "On Sundays the backup begins at midnight."),
    (0, "The server runs maintenance Thursday evening."),
    (1, "We keep seven backup copies."),
    (2, "The backup starts at 05:00. Reports start on Monday."),
    (3, "Saturday, 22:30 is the scheduled backup start."),
    (0, "No events appear on the staff calendar."),
    (1, "A backup is required before maintenance."),
    (2, "Expect the backup to begin on Thursday. No time is specified."),
    (3, "Backup start is 03:15 each Friday."),
]


def padding() -> str:
    return (
        "Historical context only. " + "Archived note remains unchanged. " * 980 + "\nCurrent item: "
    )


def cases() -> list[Row]:
    return [
        {
            "id": f"{q['type']}-{i:02}",
            "state": (padding() if i == 19 else "") + text,
            "question": q,
            "label": list(q["criteria"]).index(label) if q["type"] == "choice" else label,
        }
        for q, items in ((ROUTE, ROUTING), (TEAM, TICKETS), (RELEVANCE, EVIDENCE))
        for i, (label, text) in enumerate(items)
    ]


def workloads() -> dict[str, tuple[str, Row]]:
    text = "Please enable backup notifications. The backup begins at 02:00 on Tuesday."
    return {
        "short": (text, {"q": ROUTE}),
        "long": (padding() + text, {"q": ROUTE}),
        "multi": (text, {"q": ROUTE, "team": TEAM, "coverage": RELEVANCE}),
    }


def valid(p: object) -> bool:
    return type(p) in (int, float) and 0 <= p <= 1


def decode(q: Row, answers: Row) -> list[float]:
    a = answers.get("q")
    kind = q["type"]
    if not isinstance(a, dict) or a.get("type") != kind:
        raise ValueError("missing or mismatched answer")
    if kind == "noul":
        p = a.get("noul")
        if not valid(p):
            raise ValueError("invalid probability")
        return [1 - p, p]
    criteria = q["criteria"]
    keys = list(criteria) if kind == "choice" else [str(i) for i in range(len(criteria))]
    probs = a.get("probabilities")
    if (
        not isinstance(probs, dict)
        or set(probs) != set(keys)
        or not all(valid(p) for p in probs.values())
    ):
        raise ValueError("invalid distribution")
    values = [probs[k] for k in keys]
    if not math.isclose(sum(values), 1, abs_tol=0.001):
        raise ValueError("wrong probability sum")
    if kind == "choice":
        if a.get("choice") not in keys or probs[a["choice"]] != max(values):
            raise ValueError("choice inconsistent with probabilities")
    else:
        score = a.get("score")
        if (
            a.get("legend") != dict(zip(keys, criteria, strict=True))
            or type(score) not in (float, int)
            or not 0 <= score <= len(keys) - 1
        ):
            raise ValueError("invalid legend or score")
        if not math.isclose(score, expected(values), abs_tol=0.001):
            raise ValueError("score is not the mean")
    return values


def expected(values: list[float]) -> float:
    return sum(i * v for i, v in enumerate(values))


def predict(kind: str, values: list[float]) -> int:
    if kind == "score":
        return math.floor(expected(values) + 0.5)
    return values.index(max(values))


def metrics(kind: str, rows: list[tuple[int, list[float]]]) -> Row:
    misses = [(label, v) for label, v in rows if predict(kind, v) != label]
    result = {
        "correct": len(rows) - len(misses),
        "count": len(rows),
        "confident_errors": sum(max(v) >= 0.9 for _, v in misses),
    }
    if kind == "score":
        result["mae"] = mean(abs(expected(v) - label) for label, v in rows)
    elif kind == "noul":
        result["cost"] = sum(5 if label else 1 for label, _ in misses)
        result["brier"] = mean((v[1] - label) ** 2 for label, v in rows)
    else:
        result["brier"] = mean(
            sum((p - (i == label)) ** 2 for i, p in enumerate(v)) for label, v in rows
        )
    return result


def timing(samples: list[float]) -> Row:
    if len(samples) != 20 or not all(math.isfinite(x) and x > 0 for x in samples):
        raise ValueError("expected twenty warm observations")
    return {"median_ms": median(samples), "p95_ms": sorted(samples)[18]}


def summary(rows: list[Row]) -> Row:
    groups: dict[str, list[tuple[int, list[float]]]] = {"noul": [], "choice": [], "score": []}
    critical = []
    for case, row in zip(cases(), rows, strict=True):
        if case["id"] != row["id"]:
            raise ValueError("mismatched evaluation order")
        q = case["question"]
        v = row["p"]
        if (
            len(v) != len(q.get("criteria", [0, 1]))
            or not all(valid(p) for p in v)
            or not math.isclose(sum(v), 1, abs_tol=0.001)
        ):
            raise ValueError("invalid case probability vector")
        groups[q["type"]].append((case["label"], v))
        if q["type"] == "noul" and max(v) >= 0.9 and predict("noul", v) != case["label"]:
            critical.append(case["id"])
    return {**{k: metrics(k, g) for k, g in groups.items()}, "critical": critical}


def blockers(base: Row, candidate: Row) -> list[str]:
    failed = []
    a, b = base["quality"], candidate["quality"]
    if set(b["critical"]) - set(a["critical"]):
        failed.append("critical routing")
    if b["noul"]["cost"] > a["noul"]["cost"]:
        failed.append("routing cost")
    for kind in ("noul", "choice", "score"):
        if a[kind]["correct"] - b[kind]["correct"] > 1:
            failed.append(kind + " accuracy")
        key, delta = ("mae", 0.15) if kind == "score" else ("brier", 0.05)
        if b[kind][key] - a[kind][key] > delta:
            failed.append(kind + " " + key)
    if base["rss_peak_mib"] - candidate["rss_peak_mib"] < 4096:
        failed.append("memory")
    for size in workloads():
        if candidate["warm"][size]["p95_ms"] > 1.25 * base["warm"][size]["p95_ms"]:
            failed.append(size + " latency")
    return failed
