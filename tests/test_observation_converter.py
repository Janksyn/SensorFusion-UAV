import json
import math
import sys
import time

from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT))

from fusion.observation_converter import convert_message

DATA = ROOT / "data/raw/calibration/20261225-131437_baseline"

with (ROOT / "calibration/observation_schema.json").open() as f:
    schema = json.load(f)

expected_fields = set(schema["observation_fields"])

messages = Counter()
observations = Counter()
states = defaultdict(Counter)

minimum_ranges = {}
maximum_ranges = {}

total_messages = 0
total_observations = 0

conversion_cpu_ns = 0
conversion_wall_ns = 0

max_geometry_error_m = 0.0

print("===== OBSERVATION CONVERTER VALIDATION =====")

for source in ("stereo", "radar"):

    with (DATA / f"{source}.jsonl").open() as f:

        for line in f:

            record = json.loads(line)
            message = record["message"]

            t0 = time.perf_counter_ns()
            c0 = time.process_time_ns()

            converted = convert_message(message)

            conversion_cpu_ns += (
                time.process_time_ns() - c0
            )

            conversion_wall_ns += (
                time.perf_counter_ns() - t0
            )

            total_messages += 1

            assert converted["original_message"] == message

            assert converted["spatial_transform_applied"] is False

            items = converted["observations"]

            assert converted["observation_count"] == len(items)

            if source == "stereo":

                stream = "stereo_scan"
                expected_count = len(message["angles_deg"])

            elif message["kind"] == "avoidance":

                stream = message["msg_id"]
                expected_count = len(message["data"]["sectors"])

            else:

                stream = (
                    message["msg_id"] + ":" +
                    message["data"]["subtype_name"]
                )

                expected_count = message["data"]["entry_count"]

            assert len(items) == expected_count

            messages[stream] += 1
            observations[stream] += len(items)

            total_observations += len(items)

            for obs in items:

                assert set(obs) == expected_fields

                assert obs["frame_id"] == message["frame_id"]

                assert obs["stream"] == stream

                states[stream][obs["measurement_status"]] += 1

                distance = None

                if source == "stereo":

                    if obs["measurement_status"] == "REPORTED":

                        position = obs["position_m"]

                        assert position["y"] is None

                        depth = obs["axial_depth_m"]

                        angle = math.radians(
                            obs["azimuth_deg"]
                        )

                        expected = depth / math.cos(angle)

                        distance = obs["horizontal_range_m"]

                        error = abs(distance - expected)

                        max_geometry_error_m = max(
                            max_geometry_error_m,
                            error
                        )

                        assert error < 1e-10

                    else:

                        assert obs["position_m"] is None

                        assert obs["horizontal_range_m"] is None

                elif message["kind"] == "avoidance":

                    assert obs["position_m"] is None

                    if obs["raw_measurement"]["is_default"]:

                        assert obs["measurement_status"] == "UNKNOWN"

                    elif obs["measurement_status"] == "REPORTED":

                        distance = obs["reported_distance_m"]

                else:

                    raw = obs["raw_measurement"]
                    position = obs["position_m"]

                    assert position["x"] == raw["x_m"]
                    assert position["y"] == raw["y_m"]
                    assert position["z"] == raw["z_m"]

                    assert obs["raw_metric"] == raw["metric"]

                    assert obs["sensor_id"] == raw["id"]

                    if obs["measurement_status"] == "CANDIDATE":

                        expected = math.sqrt(
                            position["x"] ** 2 +
                            position["y"] ** 2 +
                            position["z"] ** 2
                        )

                        distance = obs["range_3d_m"]

                        error = abs(distance - expected)

                        max_geometry_error_m = max(
                            max_geometry_error_m,
                            error
                        )

                        assert error < 1e-10

                if distance is not None:

                    minimum_ranges[stream] = min(
                        minimum_ranges.get(stream, distance),
                        distance
                    )

                    maximum_ranges[stream] = max(
                        maximum_ranges.get(stream, distance),
                        distance
                    )

results = {
    "total_messages": total_messages,
    "total_observations": total_observations,
    "message_preservation_test": "PASS",
    "observation_count_test": "PASS",
    "schema_test": "PASS",
    "coordinate_preservation_test": "PASS",
    "unknown_measurement_test": "PASS",
    "geometry_consistency_test": "PASS",
    "max_geometry_error_m": max_geometry_error_m,
    "mean_conversion_cpu_ms":
        conversion_cpu_ns / total_messages / 1e6,
    "mean_conversion_wall_ms":
        conversion_wall_ns / total_messages / 1e6,
    "streams": {}
}

for stream in sorted(messages):

    result = {
        "messages": messages[stream],
        "observations": observations[stream],
        "reported": states[stream]["REPORTED"],
        "candidates": states[stream]["CANDIDATE"],
        "unknown": states[stream]["UNKNOWN"],
        "minimum_range_m": minimum_ranges.get(stream),
        "maximum_range_m": maximum_ranges.get(stream)
    }

    results["streams"][stream] = result

print(json.dumps(results, indent=2))

output = DATA / "observation_conversion_results.json"

output.write_text(
    json.dumps(results, indent=2, allow_nan=False),
    encoding="utf-8"
)

print(f"\nSaved: {output}")
