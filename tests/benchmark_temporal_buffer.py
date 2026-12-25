import json
import sys
import math
import time
import statistics

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fusion.temporal_buffer import TemporalBuffer

DATA = ROOT / "data/raw/calibration/20261225-131437_baseline"
CONFIG = ROOT / "calibration/temporal_config.json"

REPETITIONS = 10

records = []

for source in ("stereo", "radar"):
    with (DATA / f"{source}.jsonl").open() as f:
        records.extend(json.loads(line) for line in f)

records.sort(key=lambda r: r["receiver_monotonic_ns"])

with (DATA / "metadata.json").open() as f:
    metadata = json.load(f)

input_rate = len(records) / metadata["elapsed_s"]

def percentile(values, p):
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100
    lo = math.floor(k)
    hi = math.ceil(k)

    return ordered[lo] + (
        ordered[hi] - ordered[lo]
    ) * (k - lo)

def describe(values):
    return {
        "count": len(values),
        "mean_ms": statistics.mean(values),
        "median_ms": statistics.median(values),
        "std_ms": statistics.pstdev(values),
        "min_ms": min(values),
        "p95_ms": percentile(values, 95),
        "p99_ms": percentile(values, 99),
        "max_ms": max(values)
    }

update_times = []
snapshot_times = []
total_times = []

cpu_times = []
wall_times = []

print("===== TEMPORAL BUFFER BENCHMARK =====")
print(f"Messages per repetition: {len(records)}")
print(f"Repetitions: {REPETITIONS}")
print(f"Measured input rate: {input_rate:.3f} Hz")

# Warm-up: excluded from benchmark.

buffer = TemporalBuffer(CONFIG)

for record in records:
    now = record["receiver_monotonic_ns"]
    buffer.update(record["message"], now)
    buffer.snapshot(now)

# Benchmark.

for repetition in range(REPETITIONS):

    buffer = TemporalBuffer(CONFIG)

    wall_start = time.perf_counter_ns()
    cpu_start = time.process_time_ns()

    for record in records:

        now = record["receiver_monotonic_ns"]

        t0 = time.perf_counter_ns()

        accepted = buffer.update(
            record["message"],
            now
        )

        t1 = time.perf_counter_ns()

        snapshot = buffer.snapshot(now)

        t2 = time.perf_counter_ns()

        if not accepted:
            raise RuntimeError("Unexpected rejected message")

        update_times.append((t1 - t0) / 1e6)
        snapshot_times.append((t2 - t1) / 1e6)
        total_times.append((t2 - t0) / 1e6)

    cpu_elapsed = (
        time.process_time_ns() - cpu_start
    ) / 1e9

    wall_elapsed = (
        time.perf_counter_ns() - wall_start
    ) / 1e9

    cpu_times.append(cpu_elapsed)
    wall_times.append(wall_elapsed)

    print(
        f"Repetition {repetition + 1:02d}: "
        f"wall={wall_elapsed:.4f}s | "
        f"CPU={cpu_elapsed:.4f}s | "
        f"throughput={len(records)/wall_elapsed:.2f} events/s",
        flush=True
    )

total_events = len(records) * REPETITIONS

cpu_per_event_ms = (
    sum(cpu_times) / total_events * 1000
)

estimated_cpu_percent = (
    cpu_per_event_ms * input_rate / 10
)

throughput = total_events / sum(wall_times)

results = {
    "messages_per_repetition": len(records),
    "repetitions": REPETITIONS,
    "total_events": total_events,
    "input_rate_hz": input_rate,
    "update": describe(update_times),
    "snapshot": describe(snapshot_times),
    "total": describe(total_times),
    "cpu_per_event_ms": cpu_per_event_ms,
    "estimated_cpu_single_core_percent": estimated_cpu_percent,
    "estimated_cpu_four_cores_percent": estimated_cpu_percent / 4,
    "benchmark_throughput_events_s": throughput,
    "throughput_to_input_rate_ratio": throughput / input_rate
}

print("\n===== BENCHMARK RESULTS =====")
print(json.dumps(results, indent=2))

output = DATA / "temporal_benchmark_results.json"

output.write_text(
    json.dumps(results, indent=2, allow_nan=False),
    encoding="utf-8"
)

print(f"\nSaved: {output}")
