# Network Outage Case Study

How long were two services affected, and what do we actually know? This offline Python CLI turns timestamped evidence into a handover timeline and calculates per-service and overlapping impact. The sample is entirely fictional. Nothing connects to a device or contacts a network.

Requires Python 3.10+.

```sh
python outage.py example-case.json
python outage.py example-case.json --json
python -m unittest -v
```

The office portal is modeled down for 420 seconds and guest sign-in for 480 seconds. The union is 600 seconds, not 900, because the outages overlap. Guest sign-in was unobserved for the first 360 seconds. The change note is contextual evidence, not a state transition or evidence of causation.

## Input and assumptions

Provide a window, listed services, and events. Every event needs a unique ID, timestamp with offset, kind, source, and detail. Only `up` and `down` events change a listed service's state. `note` events add evidence to the timeline. Contradictory simultaneous service states are rejected; fix the evidence instead of letting input order pick a winner. Invalid input exits 2.

The report carries the last observation forward until the next observation or the window end. A service has unknown status before its first check. If no recovery is recorded, the down interval is capped at the window end and marked as unresolved. The result is a model of observations, not exact outage duration, a count of affected users, or proof of why an outage occurred. Keep original evidence and redact private information before sharing a report.

## Try it

Copy the case file and remove E06 (the guest recovery). Rerun the report. Guest sign-in should show 720 modeled seconds down with recovery unobserved, and the combined outage should span 840 seconds. Ask what healthy evidence would justify closing that service and what evidence could independently validate the change hypothesis.
