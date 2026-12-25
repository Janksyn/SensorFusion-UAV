import sys
import json
import math
import time
import hashlib
import statistics

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fusion.fast_copy import fast_copy

from fusion.integrated_pipeline import (
    IntegratedPipeline as PipelineV1
)

from fusion.integrated_pipeline_v2 import (
    IntegratedPipeline as PipelineV2
)

from fusion.risk_assessment import assess

from interfaces.mavlink_dry_run import (
    prepare_obstacle_payload
)


DATA = (
    ROOT / "data/raw/calibration/"
    "20261225-144201_baseline_radar_v7_recovered"
)

OUTPUT = (
    ROOT / "data/processed/"
    "optimized_pipeline_results.json"
)

assert not OUTPUT.exists()

protected = [
    ROOT / "fusion/obstacle_fusion.py",
    ROOT / "fusion/temporal_buffer.py",
    ROOT / "fusion/integrated_pipeline.py",
    ROOT / "fusion/observation_converter.py",
    ROOT / "fusion/spatial_transform.py",
    ROOT / "fusion/risk_assessment.py",
    ROOT / "interfaces/mavlink_dry_run.py",
    DATA / "stereo.jsonl",
    DATA / "radar.jsonl",
    DATA / "metadata.json"
]


def hashes():

    return {
        str(path.relative_to(ROOT)):
            hashlib.sha256(path.read_bytes()).hexdigest()
        for path in protected
    }


before = hashes()

records = []

for source in ("stereo", "radar"):

    with (DATA / f"{source}.jsonl").open() as f:

        records.extend(
            json.loads(line) for line in f
        )

records.sort(
    key=lambda item:
        item["receiver_monotonic_ns"]
)

assert len(records) == 1480


def risk_result(fused):

    return assess(
        fused,
        speed_m_s=2,
        heading_deg=0,
        deceleration_m_s2=2,
        latency_s=0.1,
        margin_m=0.5,
        corridor_half_width_m=1
    )


def process(pipeline, record):

    now = record["receiver_monotonic_ns"]

    assert pipeline.update(
        record["message"], now
    )

    fused = pipeline.snapshot(now)

    risk = risk_result(fused)

    payload = prepare_obstacle_payload(fused)

    assert not payload["transmission_enabled"]

    return fused, risk, payload


print("\n===== COPY ISOLATION TEST =====", flush=True)

original = {
    "nested": {
        "items": [1, 2, {"value": 3}]
    }
}

copied = fast_copy(original)

assert copied == original

copied["nested"]["items"][2]["value"] = 99

assert original["nested"]["items"][2]["value"] == 3

print("[PASS] Nested copy isolation", flush=True)


print("\n===== COMPLETE EQUIVALENCE TEST =====", flush=True)

v1 = PipelineV1()
v2 = PipelineV2()

for index, record in enumerate(records, 1):

    result1 = process(v1, record)
    result2 = process(v2, record)

    assert result1[0] == result2[0], (
        "Fusion mismatch", index
    )

    assert result1[1] == result2[1], (
        "Risk mismatch", index
    )

    assert result1[2] == result2[2], (
        "Payload mismatch", index
    )

    if index % 100 == 0 or index == len(records):

        print(
            f"[PASS] Equivalent events: "
            f"{index}/{len(records)}",
            flush=True
        )

assert v1.buffer.counters() == v2.buffer.counters()

last_ns = records[-1]["receiver_monotonic_ns"]

expired1 = v1.snapshot(last_ns + 1_000_000_000)
expired2 = v2.snapshot(last_ns + 1_000_000_000)

assert expired1 == expired2

assert expired2["mapped_observation_count"] == 0

assert all(
    sector["status"] == "UNKNOWN"
    for sector in expired2["sectors"]
)

print("[PASS] Temporal expiration", flush=True)

# Verify that modifying a returned observation
# does not modify the pipeline cache.

pipeline = PipelineV2()

for record in records[:100]:
    process(pipeline, record)

now = records[99]["receiver_monotonic_ns"]

snapshot1 = pipeline.snapshot(now)

sector = next(
    item for item in snapshot1["sectors"]
    if item["evidence"]
)

sector["evidence"][0]["source"] = "MODIFIED"

snapshot2 = pipeline.snapshot(now)

assert all(
    obs["source"] != "MODIFIED"
    for item in snapshot2["sectors"]
    for obs in item["evidence"]
)

print("[PASS] Snapshot isolation", flush=True)


def benchmark(cls, name):

    pipeline = cls()

    wall = []
    cpu = []

    for index, record in enumerate(records, 1):

        t0 = time.perf_counter_ns()
        c0 = time.process_time_ns()

        result = process(pipeline, record)

        cpu.append(
            (time.process_time_ns() - c0) / 1e6
        )

        wall.append(
            (time.perf_counter_ns() - t0) / 1e6
        )

        if index % 250 == 0 or index == len(records):

            print(
                f"[{name}] {index}/{len(records)}",
                flush=True
            )

    ordered = sorted(wall)

    mean = statistics.mean(wall)

    return {
        "events": len(records),
        "mean_ms": mean,
        "median_ms": statistics.median(wall),
        "p95_ms": ordered[
            math.ceil(len(ordered) * 0.95) - 1
        ],
        "p99_ms": ordered[
            math.ceil(len(ordered) * 0.99) - 1
        ],
        "maximum_ms": max(wall),
        "mean_cpu_ms": statistics.mean(cpu),
        "throughput_events_s": 1000 / mean
    }


print("\n===== BENCHMARK V1 =====", flush=True)

old = benchmark(PipelineV1, "V1")

print("\n===== BENCHMARK V2 =====", flush=True)

new = benchmark(PipelineV2, "V2")

metadata = json.loads(
    (DATA / "metadata.json").read_text()
)

rate = len(records) / metadata["elapsed_s"]

for result in (old, new):

    result["throughput_to_input_ratio"] = (
        result["throughput_events_s"] / rate
    )

    result["estimated_cpu_single_core_percent"] = (
        result["mean_cpu_ms"] * rate / 10
    )

    result["estimated_cpu_four_cores_percent"] = (
        result["mean_cpu_ms"] * rate / 40
    )

after = hashes()

assert before == after

summary = {
    "status": "PASS",
    "equivalent_events": len(records),
    "fusion_equivalence": "PASS",
    "risk_equivalence": "PASS",
    "payload_equivalence": "PASS",
    "temporal_expiration": "PASS",
    "copy_isolation": "PASS",
    "snapshot_isolation": "PASS",
    "protected_files_unchanged": True,
    "protected_sha256": before,
    "input_rate_hz": rate,
    "v1": old,
    "v2": new,
    "speedup": old["mean_ms"] / new["mean_ms"],
    "processing_time_reduction_percent": (
        100 * (1 - new["mean_ms"] / old["mean_ms"])
    ),
    "optimization_improved_mean_time": (
        new["mean_ms"] < old["mean_ms"]
    ),
    "physical_calibration_verified": False,
    "mavlink_transmission_enabled": False
}

with OUTPUT.open("x") as f:

    json.dump(
        summary,
        f,
        indent=2,
        allow_nan=False
    )

print("\n===== OPTIMIZATION SUMMARY =====")

print(json.dumps(summary, indent=2))

print("\nOVERALL VALIDATION: PASS")
