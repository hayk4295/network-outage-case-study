"""Analyze a fictional or operator-supplied outage evidence file offline."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path


def stamp(value):
    try:
        at = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if at.utcoffset() is None:
            raise ValueError
    except (AttributeError, ValueError):
        raise ValueError("timestamps must be ISO 8601 with a timezone") from None
    return at.astimezone(timezone.utc)


def utc(at):
    return at.isoformat().replace("+00:00", "Z")


def seconds(start, end):
    return (end - start).total_seconds()


def union_seconds(intervals):
    if not intervals:
        return 0
    pairs = sorted(intervals)
    start, end = pairs[0]
    total = 0
    for next_start, next_end in pairs[1:]:
        if next_start > end:
            total += seconds(start, end)
            start, end = next_start, next_end
        else:
            end = max(end, next_end)
    return total + seconds(start, end)


def analyze(data):
    if not isinstance(data, dict):
        raise ValueError("case file must contain an object")
    start, end = stamp(data.get("window_start")), stamp(data.get("window_end"))
    if start >= end:
        raise ValueError("window_start must precede window_end")
    services, rows = data.get("services"), data.get("events")
    if (not isinstance(services, list) or not services
            or not all(isinstance(s, str) and s.strip() for s in services)
            or len(set(services)) != len(services)):
        raise ValueError("services must be a nonempty list of unique strings")
    if not isinstance(rows, list):
        raise ValueError("events must contain a list")
    timeline, seen, observations = [], set(), {}
    by_service = defaultdict(list)
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"event {number}: expected an object")
        ident, kind = row.get("id"), row.get("kind")
        source, detail = row.get("source"), row.get("detail")
        if not all(isinstance(item, str) and item.strip() for item in (ident, source, detail)):
            raise ValueError(f"event {number}: id, source and detail are required")
        if ident in seen:
            raise ValueError(f"event {number}: duplicate evidence id")
        seen.add(ident)
        at = stamp(row.get("time"))
        if not start <= at <= end:
            raise ValueError(f"event {number}: timestamp is outside the analysis window")
        service = row.get("service")
        if kind in ("down", "up"):
            if not isinstance(service, str) or service not in services:
                raise ValueError(f"event {number}: observation needs a listed service")
            key = (service, at)
            if key in observations and observations[key] != kind:
                raise ValueError(f"event {number}: conflicting observations at the same time")
            observations[key] = kind
        elif kind != "note" or service is not None and service not in services:
            raise ValueError(f"event {number}: invalid kind or service")
        timeline.append((at, ident, kind, service, source, detail))
    for (service, at), kind in observations.items():
        by_service[service].append((at, kind))
    summaries, all_intervals = {}, []
    for service in services:
        changes = sorted(by_service[service])
        first = changes[0][0] if changes else end
        intervals, down_at = [], None
        for at, kind in changes:
            if kind == "down" and down_at is None:
                down_at = at
            elif kind == "up" and down_at is not None:
                intervals.append((down_at, at, False))
                down_at = None
        if down_at is not None:
            intervals.append((down_at, end, True))
        summaries[service] = {
            "unknown_before_first_check_seconds": seconds(start, first),
            "modeled_down_seconds": sum(seconds(a, b) for a, b, _ in intervals),
            "intervals": [{"start": utc(a), "end": utc(b), "still_down_at_window_end": open_}
                          for a, b, open_ in intervals],
        }
        all_intervals.extend((a, b) for a, b, _ in intervals)
    return {
        "services": summaries,
        "any_service_modeled_down_seconds": union_seconds(all_intervals),
        "timeline": [dict(time=utc(at), id=ident, kind=kind, service=service,
                          source=source, detail=detail)
                     for at, ident, kind, service, source, detail in sorted(timeline)],
        "interpretation": "States carry forward between observations; exact impact and root cause are not established.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--json", action="store_true", help="emit structured output")
    args = parser.parse_args()
    try:
        report = analyze(json.loads(args.case.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        parser.exit(2, f"Error: {error}\n")
    if args.json:
        print(json.dumps(report, indent=2))
        return
    for event in report["timeline"]:
        target = event["service"] or "case"
        print(f'{event["time"]} [{event["id"]}] {target}: {event["kind"]} '
              f'({event["source"]}) {event["detail"]}')
    print("\nModeled impact:")
    for service, metrics in report["services"].items():
        unresolved = any(i["still_down_at_window_end"] for i in metrics["intervals"])
        print(f'{service}: {metrics["modeled_down_seconds"]:g}s down, '
              f'{metrics["unknown_before_first_check_seconds"]:g}s initially unknown'
              + ("; recovery not observed" if unresolved else ""))
    print(f'Any service down: {report["any_service_modeled_down_seconds"]:g}s (overlaps counted once).')
    print(report["interpretation"])


if __name__ == "__main__":
    main()
