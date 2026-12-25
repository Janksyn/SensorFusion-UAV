import math
import json

from pathlib import Path

from fusion.temporal_buffer_v2 import TemporalBuffer
from fusion.observation_converter import convert_message
from fusion.spatial_transform import SpatialTransform, IDENTITY
from fusion.obstacle_fusion_v2 import ObstacleFusion


ROOT = Path(__file__).resolve().parent.parent

REFERENCE = "stereo_midpoint_frd_preliminary"

RADAR_CONVENTION = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, -1.0)
)


class IntegratedPipeline:

    def __init__(self):

        self.buffer = TemporalBuffer(
            ROOT / "calibration/temporal_config.json"
        )

        geometry = json.loads(
            (
                ROOT / "calibration/sensor_geometry.json"
            ).read_text()
        )

        self.transform = SpatialTransform(
            RADAR_CONVENTION,
            IDENTITY,
            geometry["radar"][
                "mechanical_position_estimate_m"
            ]
        )

        self.fusion = ObstacleFusion(2.5)

        self.cache = {}

    def convert(self, message):

        result = convert_message(message)

        for obs in result["observations"]:

            obs.update({
                "reference_position_m": None,
                "reference_azimuth_deg": None,
                "reference_horizontal_range_m": None,
                "reference_range_3d_m": None,
                "reference_frame": None,
                "spatial_status": "UNTRANSFORMED",
                "calibration_verified": False
            })

            if obs["measurement_status"] == "UNKNOWN":
                continue

            position = obs["position_m"]

            if obs["source"] == "stereo":

                x = position["z"]
                y = position["x"]
                z = None

                obs["spatial_status"] = "PRELIMINARY_2D"

            elif position is not None:

                x, y, z = self.transform.forward((
                    position["x"],
                    position["y"],
                    position["z"]
                ))

                obs["spatial_status"] = "PRELIMINARY_3D"

                obs["reference_range_3d_m"] = (
                    math.hypot(x, y, z)
                )

            else:
                continue

            distance = math.hypot(x, y)

            obs["reference_position_m"] = {
                "x": x,
                "y": y,
                "z": z
            }

            obs["reference_frame"] = REFERENCE

            obs["reference_horizontal_range_m"] = distance

            if distance > 0:
                obs["reference_azimuth_deg"] = (
                    math.degrees(math.atan2(y, x))
                )

        return result["observations"]

    def update(self, message, receiver_ns):

        if not self.buffer.update(message, receiver_ns):
            return False

        stream = self.buffer.stream_name(message)

        self.cache[stream] = {
            "sequence": message["sequence"],
            "observations": self.convert(message)
        }

        return True

    def snapshot(self, now_ns):

        temporal = self.buffer.snapshot(now_ns)

        observations = []
        stream_status = {}

        for stream, item in temporal.items():

            stream_status[stream] = {
                "status": item["status"],
                "age_ms": item["age_ms"]
            }

            if item["status"] != "VALID":
                continue

            cached = self.cache[stream]

            assert (
                cached["sequence"]
                == item["message"]["sequence"]
            )

            for obs in cached["observations"]:

                evidence = dict(obs)
                evidence["age_ms"] = item["age_ms"]

                observations.append(evidence)

        result = self.fusion.fuse(observations)

        result["snapshot_monotonic_ns"] = now_ns
        result["stream_status"] = stream_status

        return result
