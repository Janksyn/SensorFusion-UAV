import json
import sys
import statistics

from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT))

from fusion.temporal_buffer import TemporalBuffer

DATA = (
    ROOT / "data/raw/calibration/"
    "20261225-131437_baseline"
)

CONFIG = ROOT / "calibration/temporal_config.json"

buffer = TemporalBuffer(CONFIG)

records = []

for source in ("stereo", "radar"):

    with (DATA / f"{source}.jsonl").open() as f:
        records.extend(json.loads(line) for line in f)

records.sort(
    key=lambda r: r["receiver_monotonic_ns"]
)

states = defaultdict(Counter)
ages = defaultdict(list)

all_valid = 0
snapshots = 0

print("===== TEMPORAL BUFFER REPLAY =====")
print(f"Input messages: {len(records)}")

for record in records:

    now_ns = record["receiver_monotonic_ns"]

    buffer.update(
        record["message"],
        now_ns
    )

    snapshot = buffer.snapshot(now_ns)

    snapshots += 1

    if all(
        item["status"] == "VALID"
        for item in snapshot.values()
    ):
        all_valid += 1

    for stream, item in snapshot.items():

        states[stream][item["status"]] += 1

        if item["status"] == "VALID":
            ages[stream].append(item["age_ms"])

        if item["status"] == "VALID":

            assert item["receiver_ns"] <= now_ns
            assert item["frame_ns"] <= now_ns
            assert item["age_ms"] >= 0
            assert item["age_ms"] <= item["max_age_ms"]

        else:
            assert item["message"] is None

results = {
    "input_messages": len(records),
    "snapshots": snapshots,
    "buffer_counters": buffer.counters(),
    "all_streams_valid_snapshots": all_valid,
    "all_streams_valid_percent": (
        100 * all_valid / snapshots
    ),
    "streams": {}
}

for stream in buffer.streams:

    counts = states[stream]

    result = {
        "valid": counts["VALID"],
        "stale": counts["STALE"],
        "missing": counts["MISSING"],
        "valid_percent": (
            100 * counts["VALID"] / snapshots
        ),
        "mean_valid_age_ms": (
            statistics.mean(ages[stream])
            if ages[stream] else None
        ),
        "max_valid_age_ms": (
            max(ages[stream])
            if ages[stream] else None
        )
    }

    results["streams"][stream] = result

    print(f"\n===== {stream} =====")

    for key, value in result.items():
        print(f"{key}: {value}")

# Simulate interruption of all sensor streams.

future_ns = (
    records[-1]["receiver_monotonic_ns"]
    + 1_000_000_000
)

expired = buffer.snapshot(future_ns)

assert all(
    item["status"] == "STALE"
    for item in expired.values()
)

assert all(
    item["message"] is None
    for item in expired.values()
)

results["expiration_test"] = "PASS"
results["causality_test"] = "PASS"

print("\n===== SUMMARY =====")
print(json.dumps(results, indent=2))

output = DATA / "temporal_replay_results.json"

output.write_text(
    json.dumps(results, indent=2, allow_nan=False),
    encoding="utf-8"
)

print(f"\nSaved: {output}")
