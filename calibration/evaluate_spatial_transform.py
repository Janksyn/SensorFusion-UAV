import sys
import json
import math
import time

from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fusion.observation_converter import convert_message
from fusion.spatial_transform import (
    SpatialTransform,
    IDENTITY
)

DATA = (
    ROOT / "data/raw/calibration/"
    "20261225-144201_baseline_radar_v7_recovered"
)

geometry = json.loads(
    (ROOT / "calibration/sensor_geometry.json").read_text()
)

# Preliminary radar coordinate convention.
# X forward, Y right, Z up.
# Physical calibration remains unverified.

RADAR_CONVENTION = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, -1.0)
)

translation = geometry["radar"][
    "mechanical_position_estimate_m"
]

transform = SpatialTransform(
    RADAR_CONVENTION,
    IDENTITY,
    translation
)

counts = defaultdict(Counter)
ranges = defaultdict(list)
angles = defaultdict(list)

messages = 0
observations = 0

maximum_inverse_error = 0.0

output = DATA / "spatial_observations_preliminary.jsonl"

start_wall = time.perf_counter()
start_cpu = time.process_time()

with output.open("x", encoding="utf-8") as destination:

    for source in ("stereo", "radar"):

        with (DATA / f"{source}.jsonl").open() as f:

            for line in f:

                record = json.loads(line)

                converted = convert_message(
                    record["message"]
                )

                messages += 1

                for obs in converted["observations"]:

                    observations += 1

                    stream = obs["stream"]

                    counts[stream]["total"] += 1

                    status = obs["measurement_status"]

                    counts[stream][status] += 1

                    obs["reference_position_m"] = None
                    obs["reference_azimuth_deg"] = None
                    obs["reference_horizontal_range_m"] = None
                    obs["reference_range_3d_m"] = None
                    obs["reference_frame"] = None
                    obs["spatial_status"] = "UNTRANSFORMED"
                    obs["calibration_verified"] = False

                    position = obs["position_m"]

                    if status == "UNKNOWN":

                        counts[stream]["unknown"] += 1

                    elif source == "stereo":

                        # Optical coordinates:
                        # X lateral, Y vertical, Z forward.
                        #
                        # Preliminary FRD projection.
                        # Vertical position remains unknown.
                        # Optical origin relative to the
                        # mechanical midpoint is unverified.

                        x = position["z"]
                        y = position["x"]
                        z = None

                        obs["reference_position_m"] = {
                            "x": x,
                            "y": y,
                            "z": z
                        }

                        obs["reference_frame"] = (
                            "stereo_midpoint_frd_preliminary"
                        )

                        obs["spatial_status"] = (
                            "PRELIMINARY_2D"
                        )

                        counts[stream]["transformed_2d"] += 1

                    elif (
                        obs["observation_type"]
                        == "avoidance_sector"
                    ):

                        # Angular convention is not verified.
                        # Preserve original measurements.

                        counts[stream][
                            "angular_preserved"
                        ] += 1

                    elif position is not None:

                        original = (
                            position["x"],
                            position["y"],
                            position["z"]
                        )

                        x, y, z = transform.forward(
                            original
                        )

                        recovered = transform.inverse(
                            (x, y, z)
                        )

                        error = math.dist(
                            original,
                            recovered
                        )

                        maximum_inverse_error = max(
                            maximum_inverse_error,
                            error
                        )

                        obs["reference_position_m"] = {
                            "x": x,
                            "y": y,
                            "z": z
                        }

                        obs["reference_frame"] = (
                            "stereo_midpoint_frd_preliminary"
                        )

                        obs["spatial_status"] = (
                            "PRELIMINARY_3D"
                        )

                        obs["reference_range_3d_m"] = (
                            math.hypot(x, y, z)
                        )

                        counts[stream]["transformed_3d"] += 1

                    reference = obs["reference_position_m"]

                    if reference is not None:

                        x = reference["x"]
                        y = reference["y"]

                        horizontal_range = math.hypot(
                            x, y
                        )

                        azimuth = (
                            math.degrees(math.atan2(y, x))
                            if horizontal_range > 0
                            else None
                        )

                        obs[
                            "reference_horizontal_range_m"
                        ] = horizontal_range

                        obs[
                            "reference_azimuth_deg"
                        ] = azimuth

                        ranges[stream].append(
                            horizontal_range
                        )

                        if azimuth is not None:
                            angles[stream].append(azimuth)

                        if x > 0:
                            counts[stream]["forward"] += 1
                        elif x < 0:
                            counts[stream]["rearward"] += 1
                        else:
                            counts[stream]["x_zero"] += 1

                    destination.write(
                        json.dumps(
                            obs,
                            separators=(",", ":"),
                            allow_nan=False
                        ) + "\n"
                    )

wall_seconds = time.perf_counter() - start_wall
cpu_seconds = time.process_time() - start_cpu

summary = {
    "dataset": DATA.name,
    "messages": messages,
    "observations": observations,
    "physical_calibration_verified": False,
    "production_fusion_enabled": False,
    "radar_convention": RADAR_CONVENTION,
    "assumed_rotation": IDENTITY,
    "preliminary_translation_m": translation,
    "stereo_origin_offset_assumed_zero": True,
    "maximum_inverse_error_m": maximum_inverse_error,
    "wall_seconds_including_io": wall_seconds,
    "cpu_seconds_including_io": cpu_seconds,
    "streams": {}
}

for stream, values in sorted(counts.items()):

    result = dict(values)

    if ranges[stream]:

        result["horizontal_range_min_m"] = min(
            ranges[stream]
        )

        result["horizontal_range_max_m"] = max(
            ranges[stream]
        )

    if angles[stream]:

        result["azimuth_min_deg"] = min(
            angles[stream]
        )

        result["azimuth_max_deg"] = max(
            angles[stream]
        )

    summary["streams"][stream] = result

assert messages == 1480

assert observations == sum(
    values["total"]
    for values in counts.values()
)

assert maximum_inverse_error < 1e-10

assert all(
    values["total"] == (
        values["unknown"]
        + values["transformed_2d"]
        + values["transformed_3d"]
        + values["angular_preserved"]
    )
    for values in counts.values()
)

summary["mathematical_validation"] = "PASS"

print("===== PRELIMINARY SPATIAL TRANSFORM =====")
print(json.dumps(summary, indent=2))

result_path = DATA / "spatial_transform_analysis.json"

with result_path.open("x", encoding="utf-8") as f:

    json.dump(
        summary,
        f,
        indent=2,
        allow_nan=False
    )

print(f"\nObservations saved: {output}")
print(f"Summary saved: {result_path}")
