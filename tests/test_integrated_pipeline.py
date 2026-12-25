import sys
import json
import math
import time
import statistics

from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fusion.integrated_pipeline import IntegratedPipeline
from fusion.obstacle_fusion import ObstacleFusion
from fusion.risk_assessment import assess, stopping_distance
from interfaces.mavlink_dry_run import (
    prepare_obstacle_payload,
    transmit
)


DATA = (
    ROOT / "data/raw/calibration/"
    "20261225-144201_baseline_radar_v7_recovered"
)

checks = {}


def check(name, condition):

    assert condition, name

    checks[name] = "PASS"

    print(f"[PASS] {name}", flush=True)


def synthetic(
    source="stereo",
    angle=0,
    distance=2,
    kind="angular_sector",
    status="REPORTED"
):

    radians = math.radians(angle)

    return {
        "source": source,
        "observation_type": kind,
        "measurement_status": status,
        "reference_frame":
            "stereo_midpoint_frd_preliminary",
        "reference_horizontal_range_m": distance,
        "reference_azimuth_deg": angle,
        "reference_position_m": {
            "x": distance * math.cos(radians),
            "y": distance * math.sin(radians),
            "z": None
        },
        "age_ms": 0
    }


fusion = ObstacleFusion(2.5)

check("sector_count", fusion.sector_count == 144)

check(
    "angular_wrap",
    fusion.sector_index(180)
    == fusion.sector_index(-180)
)

empty = fusion.fuse([])

check(
    "empty_map_unknown",
    all(s["status"] == "UNKNOWN"
        for s in empty["sectors"])
)

stereo = synthetic(distance=0.8)

radar = synthetic(
    source="radar",
    distance=3.5,
    kind="obstacle_candidate",
    status="CANDIDATE"
)

result = fusion.fuse([stereo, radar])

check(
    "multiple_sensor_evidence",
    result["sectors"][0]["evidence_count"] == 2
)

check(
    "conservative_minimum",
    result["sectors"][0][
        "minimum_horizontal_range_m"
    ] == 0.8
)

check(
    "no_false_association_confirmation",
    not result["sectors"][0]["association_confirmed"]
)

check(
    "stereo_only_preserved",
    fusion.fuse([stereo])[
        "mapped_observation_count"
    ] == 1
)

check(
    "radar_only_preserved",
    fusion.fuse([radar])[
        "mapped_observation_count"
    ] == 1
)

ground = synthetic(
    source="radar",
    kind="ground_point",
    status="CANDIDATE"
)

check(
    "ground_separated",
    len(fusion.fuse([ground])[
        "auxiliary"
    ]["ground"]) == 1
)

wire = synthetic(
    source="radar",
    kind="wire_candidate",
    status="CANDIDATE"
)

check(
    "wire_preserved",
    "wire_candidate" in fusion.fuse([wire])[
        "sectors"
    ][0]["observation_types"]
)

check(
    "unknown_preserved",
    len(fusion.fuse([
        synthetic(status="UNKNOWN")
    ])["auxiliary"]["unknown"]) == 1
)

check(
    "braking_equation",
    math.isclose(
        stopping_distance(2, 2, 0.1, 0.5),
        1.7
    )
)

risk = assess(result, 2, 0, 2, 0.1, 0.5, 1)

check(
    "potential_collision",
    risk["status"] == "POTENTIAL_COLLISION"
)

check(
    "empty_risk_unknown",
    assess(empty, 2, 0, 2, 0.1, 0.5, 1)[
        "status"
    ] == "UNKNOWN"
)

check(
    "transmission_disabled",
    not prepare_obstacle_payload(result)[
        "transmission_enabled"
    ]
)

blocked = False

try:
    transmit(result)

except RuntimeError:
    blocked = True

check("transmission_block", blocked)

# ------------------------------------------------------------
# Real dataset replay
# ------------------------------------------------------------

records = []

for source in ("stereo", "radar"):

    with (DATA / f"{source}.jsonl").open() as f:

        records.extend(
            json.loads(line) for line in f
        )

records.sort(
    key=lambda r: r["receiver_monotonic_ns"]
)

check("dataset_message_count", len(records) == 1480)

pipeline = IntegratedPipeline()

times = []
cpu_times = []

status_counts = Counter()
risk_counts = Counter()

mapped_counts = []
output_count = 0

output = (
    ROOT / "data/processed/"
    "integrated_replay.jsonl"
)

with output.open("w", encoding="utf-8") as destination:

    for record in records:

        wall_start = time.perf_counter_ns()
        cpu_start = time.process_time_ns()

        now = record["receiver_monotonic_ns"]

        accepted = pipeline.update(
            record["message"],
            now
        )

        assert accepted

        fused = pipeline.snapshot(now)

        risk = assess(
            fused,
            speed_m_s=2,
            heading_deg=0,
            deceleration_m_s2=2,
            latency_s=0.1,
            margin_m=0.5,
            corridor_half_width_m=1
        )

        payload = prepare_obstacle_payload(fused)

        assert not payload["transmission_enabled"]

        assert fused["input_observation_count"] == (
            fused["mapped_observation_count"]
            + fused["auxiliary_observation_count"]
        )

        for sector in fused["sectors"]:

            status_counts[sector["status"]] += 1

            for obs in sector["evidence"]:

                assert obs["age_ms"] >= 0

                assert (
                    obs["frame_received_monotonic_ns"]
                    <= now
                )

        risk_counts[risk["status"]] += 1

        mapped_counts.append(
            fused["mapped_observation_count"]
        )

        times.append(
            (time.perf_counter_ns() - wall_start) / 1e6
        )

        cpu_times.append(
            (time.process_time_ns() - cpu_start) / 1e6
        )

        destination.write(json.dumps({
            "timestamp_ns": now,
            "stream_status": fused["stream_status"],
            "mapped":
                fused["mapped_observation_count"],
            "risk": risk,
            "payload": payload
        }, allow_nan=False) + "\n")

        output_count += 1

check("all_events_processed", output_count == 1480)

check(
    "no_rejected_messages",
    pipeline.buffer.counters()["rejected"] == 0
)

check(
    "no_out_of_order_messages",
    pipeline.buffer.counters()["out_of_order"] == 0
)

expired = pipeline.snapshot(
    records[-1]["receiver_monotonic_ns"]
    + 1_000_000_000
)

check(
    "expired_observations_removed",
    expired["mapped_observation_count"] == 0
)

check(
    "expired_map_unknown",
    all(
        s["status"] == "UNKNOWN"
        for s in expired["sectors"]
    )
)

metadata = json.loads(
    (DATA / "metadata.json").read_text()
)

input_rate = len(records) / metadata["elapsed_s"]

ordered = sorted(times)

mean_ms = statistics.mean(times)
mean_cpu_ms = statistics.mean(cpu_times)

summary = {
    "status": "PASS",
    "checks": checks,
    "events": output_count,
    "buffer_counters": pipeline.buffer.counters(),
    "input_rate_hz": input_rate,
    "mean_processing_ms": mean_ms,
    "median_processing_ms": statistics.median(times),
    "p95_processing_ms":
        ordered[math.ceil(0.95 * len(ordered)) - 1],
    "p99_processing_ms":
        ordered[math.ceil(0.99 * len(ordered)) - 1],
    "max_processing_ms": max(times),
    "mean_cpu_ms": mean_cpu_ms,
    "estimated_cpu_single_core_percent":
        mean_cpu_ms * input_rate / 10,
    "estimated_cpu_four_cores_percent":
        mean_cpu_ms * input_rate / 40,
    "throughput_events_s": 1000 / mean_ms,
    "throughput_to_input_ratio":
        1000 / mean_ms / input_rate,
    "mean_mapped_observations":
        statistics.mean(mapped_counts),
    "sector_status_counts": dict(status_counts),
    "risk_scenario_counts": dict(risk_counts),
    "benchmark_excludes_disk_output": True,
    "physical_calibration_verified": False,
    "risk_parameters_are_synthetic": True,
    "mavlink_transmission_enabled": False
}

print("\n===== INTEGRATED VALIDATION =====")
print(json.dumps(summary, indent=2))

(
    ROOT / "data/processed/"
    "integrated_validation_summary.json"
).write_text(
    json.dumps(summary, indent=2),
    encoding="utf-8"
)
