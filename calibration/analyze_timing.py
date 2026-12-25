import json
import math
import statistics
import argparse
from pathlib import Path
from collections import defaultdict
from bisect import bisect_left

parser = argparse.ArgumentParser()
parser.add_argument("directory", type=Path)
args = parser.parse_args()

def percentile(values, p):
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100
    lo = math.floor(k)
    hi = math.ceil(k)
    return ordered[lo] + (
        ordered[hi] - ordered[lo]
    ) * (k - lo)

def describe(values):
    if not values:
        return None

    return {
        "count": len(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "std": statistics.pstdev(values),
        "min": min(values),
        "p95": percentile(values, 95),
        "p99": percentile(values, 99),
        "max": max(values)
    }

def load_records(source):
    path = args.directory / f"{source}.jsonl"

    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def message_type(record):
    message = record["message"]

    if message["source"] == "stereo":
        return "stereo_scan"

    kind = message["msg_id"]

    if message["kind"] == "perception":
        kind += ":" + message["data"]["subtype_name"]

    return kind

def frame_time(record):
    return record["message"]["frame_received_monotonic_ns"]

def analyze(records):
    processing = []
    transmission = []
    total = []

    timestamps = sorted(frame_time(r) for r in records)

    intervals = [
        (b - a) / 1e6
        for a, b in zip(timestamps, timestamps[1:])
    ]

    for record in records:
        message = record["message"]

        t_frame = message["frame_received_monotonic_ns"]
        t_publish = message["publish_monotonic_ns"]
        t_receiver = record["receiver_monotonic_ns"]

        if not t_frame <= t_publish <= t_receiver:
            raise ValueError("Invalid timestamp order")

        processing.append((t_publish - t_frame) / 1e6)
        transmission.append((t_receiver - t_publish) / 1e6)
        total.append((t_receiver - t_frame) / 1e6)

    elapsed = (
        (timestamps[-1] - timestamps[0]) / 1e9
        if len(timestamps) > 1 else 0
    )

    return {
        "messages": len(records),
        "frequency_hz": (
            (len(records) - 1) / elapsed
            if elapsed > 0 else None
        ),
        "processing_ms": describe(processing),
        "transmission_ms": describe(transmission),
        "total_latency_ms": describe(total),
        "interval_ms": describe(intervals)
    }

def print_stats(name, result):
    print(f"\n===== {name} =====")
    print(f"Messages: {result['messages']}")

    frequency = result["frequency_hz"]

    if frequency is not None:
        print(f"Frequency: {frequency:.3f} Hz")

    for metric in (
        "processing_ms",
        "transmission_ms",
        "total_latency_ms",
        "interval_ms"
    ):
        values = result[metric]

        if values is None:
            continue

        print(f"\n{metric}")

        for key, value in values.items():
            print(f"  {key:8s}: {value:.4f}")

stereo = load_records("stereo")
radar = load_records("radar")

groups = defaultdict(list)

for record in radar:
    groups[message_type(record)].append(record)

results = {
    "stereo": analyze(stereo),
    "radar": analyze(radar),
    "radar_message_types": {},
    "temporal_alignment": {}
}

print_stats("STEREO", results["stereo"])
print_stats("RADAR - ALL MESSAGES", results["radar"])

for kind, records in sorted(groups.items()):
    result = analyze(records)
    results["radar_message_types"][kind] = result
    print_stats(kind, result)

stereo_times = sorted(frame_time(r) for r in stereo)

print("\n===== TEMPORAL ALIGNMENT =====")

for kind, records in sorted(groups.items()):

    radar_times = sorted(frame_time(r) for r in records)

    signed = []
    absolute = []
    causal_age = []

    for t in stereo_times:

        i = bisect_left(radar_times, t)

        candidates = radar_times[max(0, i - 1):i + 1]

        if candidates:
            nearest = min(
                candidates,
                key=lambda x: abs(x - t)
            )

            delta = (nearest - t) / 1e6

            signed.append(delta)
            absolute.append(abs(delta))

        if i < len(radar_times) and radar_times[i] == t:
            causal_age.append(0.0)
        elif i > 0:
            causal_age.append(
                (t - radar_times[i - 1]) / 1e6
            )

    result = {
        "signed_offset_ms": describe(signed),
        "absolute_offset_ms": describe(absolute),
        "causal_radar_age_ms": describe(causal_age)
    }

    results["temporal_alignment"][kind] = result

    print(f"\n--- Stereo versus {kind} ---")

    for metric, values in result.items():

        print(metric)

        if values is not None:
            for key, value in values.items():
                print(f"  {key:8s}: {value:.4f}")

output = args.directory / "timing_analysis.json"

output.write_text(
    json.dumps(results, indent=2, allow_nan=False),
    encoding="utf-8"
)

print(f"\nSaved: {output}")
