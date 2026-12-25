import json
import math
import time

from pathlib import Path
from collections import defaultdict, Counter

ROOT = Path(__file__).resolve().parent.parent

DATA = (
    ROOT / "data/raw/calibration/"
    "20261225-144201_baseline_radar_v7_recovered"
)

CONFIG = json.loads(
    (ROOT / "calibration/temporal_config.json").read_text()
)

PCLA = "0x1E61:pcla_obstacle_candidates"
WIRE = "0x1E61:wire_candidates"

RADAR_STREAMS = (PCLA, WIRE)

DISTANCE_GATES = (0.10, 0.25, 0.50, 1.00)
ANGLE_GATES = (2.5, 5.0, 10.0)

frames = defaultdict(list)
events = []

for source in ("stereo", "radar"):

    with (DATA / f"{source}.jsonl").open() as f:

        for line in f:

            record = json.loads(line)
            message = record["message"]

            if source == "stereo":
                stream = "stereo_scan"
            else:
                stream = message["msg_id"]

                if message["kind"] == "perception":
                    stream += ":" + message["data"]["subtype_name"]

            events.append({
                "source": source,
                "stream": stream,
                "sequence": message["sequence"],
                "frame_ns":
                    message["frame_received_monotonic_ns"],
                "receiver_ns":
                    record["receiver_monotonic_ns"]
            })

with (
    DATA / "spatial_observations_preliminary.jsonl"
).open() as f:

    for line in f:

        obs = json.loads(line)

        if obs["reference_position_m"] is not None:

            key = (
                obs["source"],
                obs["sequence"]
            )

            frames[key].append(obs)

events.sort(key=lambda e: e["receiver_ns"])

assert len(events) == 1480

latest = {}
statistics = defaultdict(Counter)
nearest = defaultdict(list)
gate_counts = Counter()

stereo_frames = 0
stereo_observations = 0
candidate_comparisons = 0

start = time.perf_counter()
cpu_start = time.process_time()

output = DATA / "association_candidates.jsonl"

with output.open("x", encoding="utf-8") as destination:

    for event in events:

        stream = event["stream"]

        if stream in RADAR_STREAMS:

            latest[stream] = event
            continue

        if stream != "stereo_scan":
            continue

        stereo_frames += 1

        stereo_points = frames[
            ("stereo", event["sequence"])
        ]

        stereo_observations += len(stereo_points)

        now = event["receiver_ns"]

        for radar_stream in RADAR_STREAMS:

            radar_event = latest.get(radar_stream)

            if radar_event is None:

                statistics[radar_stream]["missing"] += 1
                continue

            age_ms = (
                now - radar_event["frame_ns"]
            ) / 1e6

            maximum_age = CONFIG["streams"][
                radar_stream
            ]["provisional_max_age_ms"]

            assert radar_event["receiver_ns"] <= now
            assert age_ms >= 0

            if age_ms > maximum_age:

                statistics[radar_stream]["stale"] += 1
                continue

            statistics[radar_stream]["valid_frames"] += 1

            radar_points = frames[
                ("radar", radar_event["sequence"])
            ]

            for stereo in stereo_points:

                statistics[radar_stream][
                    "stereo_observations_evaluated"
                ] += 1

                sp = stereo["reference_position_m"]
                sa = stereo["reference_azimuth_deg"]

                candidates = []

                for radar in radar_points:

                    rp = radar["reference_position_m"]
                    ra = radar["reference_azimuth_deg"]

                    if ra is None:
                        continue

                    distance = math.hypot(
                        sp["x"] - rp["x"],
                        sp["y"] - rp["y"]
                    )

                    angular_difference = abs(
                        (sa - ra + 180) % 360 - 180
                    )

                    candidate_comparisons += 1

                    candidates.append((
                        distance,
                        angular_difference,
                        radar
                    ))

                if not candidates:

                    statistics[radar_stream][
                        "no_candidates"
                    ] += 1

                    continue

                closest = min(
                    candidates,
                    key=lambda item: item[0]
                )

                nearest[radar_stream].append(
                    closest[0]
                )

                statistics[radar_stream][
                    "nearest_available"
                ] += 1

                for distance_gate in DISTANCE_GATES:

                    for angle_gate in ANGLE_GATES:

                        eligible = [
                            item for item in candidates
                            if item[0] <= distance_gate
                            and item[1] <= angle_gate
                        ]

                        if eligible:

                            gate_counts[(
                                radar_stream,
                                distance_gate,
                                angle_gate
                            )] += 1

                distance, angle, radar = closest

                result = {
                    "stereo_sequence": stereo["sequence"],
                    "stereo_index": stereo["index"],
                    "radar_stream": radar_stream,
                    "radar_sequence": radar["sequence"],
                    "radar_index": radar["index"],
                    "radar_age_ms": age_ms,
                    "horizontal_separation_m": distance,
                    "angular_difference_deg": angle,
                    "stereo_position_m": sp,
                    "radar_position_m":
                        radar["reference_position_m"],
                    "radar_range_3d_m":
                        radar["reference_range_3d_m"],
                    "association_confirmed": False,
                    "physical_calibration_verified": False
                }

                destination.write(
                    json.dumps(
                        result,
                        separators=(",", ":"),
                        allow_nan=False
                    ) + "\n"
                )

wall_seconds = time.perf_counter() - start
cpu_seconds = time.process_time() - cpu_start

summary = {
    "dataset": DATA.name,
    "input_messages": len(events),
    "stereo_frames": stereo_frames,
    "stereo_observations": stereo_observations,
    "candidate_comparisons": candidate_comparisons,
    "wall_seconds": wall_seconds,
    "cpu_seconds": cpu_seconds,
    "physical_calibration_verified": False,
    "production_fusion_enabled": False,
    "streams": {}
}

for stream in RADAR_STREAMS:

    values = nearest[stream]

    result = dict(statistics[stream])

    if values:

        result["nearest_min_m"] = min(values)

        result["nearest_mean_m"] = (
            sum(values) / len(values)
        )

        result["nearest_max_m"] = max(values)

    result["association_gate_sweep"] = []

    denominator = statistics[stream][
        "stereo_observations_evaluated"
    ]

    for distance_gate in DISTANCE_GATES:

        for angle_gate in ANGLE_GATES:

            count = gate_counts[(
                stream,
                distance_gate,
                angle_gate
            )]

            result["association_gate_sweep"].append({
                "distance_gate_m": distance_gate,
                "angle_gate_deg": angle_gate,
                "observations_with_candidate": count,
                "candidate_availability_percent": (
                    100 * count / denominator
                    if denominator else None
                )
            })

    summary["streams"][stream] = result

assert stereo_frames == 301
assert stereo_observations == 3010

summary["execution_status"] = "PASS"

print("===== ASSOCIATION ANALYSIS =====")
print(json.dumps(summary, indent=2))

result_path = DATA / "association_analysis.json"

with result_path.open("x", encoding="utf-8") as f:

    json.dump(
        summary,
        f,
        indent=2,
        allow_nan=False
    )

print(f"\nCandidates saved: {output}")
print(f"Summary saved: {result_path}")
