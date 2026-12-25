import math
from copy import deepcopy


RADAR_TYPES = {
    "ground_points": "ground_point",
    "pcla_obstacle_candidates": "obstacle_candidate",
    "wire_candidates": "wire_candidate"
}


def finite_number(value):

    return (
        type(value) in (int, float)
        and math.isfinite(value)
    )


def base_observation(message, stream, kind, index):

    return {
        "source": message["source"],
        "stream": stream,
        "sequence": message["sequence"],
        "frame_received_monotonic_ns":
            message["frame_received_monotonic_ns"],
        "frame_id": message["frame_id"],
        "observation_type": kind,
        "index": index,
        "sensor_id": None,
        "measurement_status": "UNKNOWN",
        "position_m": None,
        "azimuth_deg": None,
        "elevation_deg": None,
        "axial_depth_m": None,
        "horizontal_range_m": None,
        "range_3d_m": None,
        "reported_distance_m": None,
        "raw_metric": None,
        "raw_measurement": None
    }


def convert_stereo(message):

    if message["distance_type"] != "axial_depth":
        raise ValueError("Unexpected stereo distance type")

    if message["distance_unit"] != "m":
        raise ValueError("Unexpected stereo distance unit")

    if message["angle_unit"] != "deg":
        raise ValueError("Unexpected stereo angle unit")

    angles = message["angles_deg"]
    distances = message["distances_m"]
    validity = message["valid"]

    if not len(angles) == len(distances) == len(validity):
        raise ValueError("Inconsistent stereo array lengths")

    observations = []

    for index, (angle, depth, valid) in enumerate(
        zip(angles, distances, validity)
    ):

        obs = base_observation(
            message,
            "stereo_scan",
            "angular_sector",
            index
        )

        obs["azimuth_deg"] = angle

        obs["raw_measurement"] = {
            "angle_deg": angle,
            "distance_m": depth,
            "valid": valid
        }

        if (
            valid is True
            and finite_number(depth)
            and finite_number(angle)
            and depth > 0
            and -90 < angle < 90
        ):

            lateral = depth * math.tan(
                math.radians(angle)
            )

            horizontal_range = math.hypot(
                lateral,
                depth
            )

            obs["measurement_status"] = "REPORTED"

            # Native optical coordinates:
            # X: image horizontal axis
            # Y: unknown vertical coordinate
            # Z: optical depth

            obs["position_m"] = {
                "x": lateral,
                "y": None,
                "z": depth
            }

            obs["axial_depth_m"] = depth

            obs["horizontal_range_m"] = horizontal_range

            obs["reported_distance_m"] = depth

        observations.append(obs)

    return observations


def convert_radar_avoidance(message):

    observations = []

    for sector in message["data"]["sectors"]:

        obs = base_observation(
            message,
            message["msg_id"],
            "avoidance_sector",
            sector["index"]
        )

        obs["azimuth_deg"] = sector["azimuth_deg"]

        obs["elevation_deg"] = sector["elevation_deg"]

        obs["reported_distance_m"] = sector["distance_m"]

        obs["raw_measurement"] = deepcopy(sector)

        if (
            sector["is_default"] is False
            and finite_number(sector["distance_m"])
            and sector["distance_m"] > 0
        ):

            obs["measurement_status"] = "REPORTED"

        # Do not infer Cartesian coordinates from
        # unverified radar angular conventions.

        observations.append(obs)

    return observations


def convert_radar_perception(message):

    data = message["data"]

    subtype = data["subtype_name"]

    if subtype not in RADAR_TYPES:
        raise ValueError(f"Unknown radar subtype: {subtype}")

    stream = message["msg_id"] + ":" + subtype

    entries = data["entries"]

    if len(entries) != data["entry_count"]:
        raise ValueError("Inconsistent radar entry count")

    observations = []

    for entry in entries:

        obs = base_observation(
            message,
            stream,
            RADAR_TYPES[subtype],
            entry["index"]
        )

        obs["sensor_id"] = entry["id"]

        obs["raw_metric"] = entry["metric"]

        obs["raw_measurement"] = deepcopy(entry)

        x = entry["x_m"]
        y = entry["y_m"]
        z = entry["z_m"]

        obs["position_m"] = {
            "x": x,
            "y": y,
            "z": z
        }

        if all(finite_number(v) for v in (x, y, z)):

            obs["measurement_status"] = "CANDIDATE"

            obs["range_3d_m"] = math.hypot(x, y, z)

        # No horizontal projection or azimuth conversion
        # until radar coordinate conventions are verified.

        observations.append(obs)

    return observations


def convert_message(message):

    if message["schema_version"] != 1:
        raise ValueError("Unsupported schema version")

    source = message["source"]

    if source == "stereo":

        observations = convert_stereo(message)

    elif source == "radar":

        kind = message["kind"]

        if kind == "avoidance":

            observations = convert_radar_avoidance(message)

        elif kind == "perception":

            observations = convert_radar_perception(message)

        else:
            raise ValueError(f"Unknown radar kind: {kind}")

    else:
        raise ValueError(f"Unknown source: {source}")

    return {
        "schema_version": 1,
        "source": source,
        "sequence": message["sequence"],
        "frame_id": message["frame_id"],
        "frame_received_monotonic_ns":
            message["frame_received_monotonic_ns"],
        "observation_count": len(observations),
        "spatial_transform_applied": False,
        "observations": observations,
        "original_message": deepcopy(message)
    }
