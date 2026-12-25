import math

from pymavlink.dialects.v20 import common as mavlink


UNKNOWN = 65535


def aggregate_distances(fused):

    assert fused["sector_count"] == 144
    assert fused["resolution_deg"] == 2.5

    distances = [UNKNOWN] * 72

    for sector in fused["sectors"]:

        distance = sector[
            "minimum_horizontal_range_m"
        ]

        if distance is None:
            continue

        if not math.isfinite(distance) or distance < 0:
            raise ValueError("Invalid obstacle distance")

        angle = sector["center_deg"]

        index = int(
            ((angle + 2.5) % 360) / 5
        ) % 72

        distance_cm = math.floor(distance * 100)

        if distance_cm >= UNKNOWN:
            raise ValueError("Distance exceeds encoding")

        distances[index] = min(
            distances[index],
            distance_cm
        )

    return distances


class MAVLinkEncoder:

    def __init__(self):

        self.encoder = mavlink.MAVLink(
            None,
            srcSystem=42,
            srcComponent=191
        )

    def encode(self, fused):

        distances = aggregate_distances(fused)

        # Synthetic protocol-test bounds.
        # Not calibrated sensor limits.

        message = self.encoder.obstacle_distance_encode(
            time_usec=(
                fused["snapshot_monotonic_ns"] // 1000
            ),
            sensor_type=mavlink.MAV_DISTANCE_SENSOR_UNKNOWN,
            distances=distances,
            increment=5,
            min_distance=0,
            max_distance=65533,
            increment_f=5.0,
            angle_offset=0.0,
            frame=mavlink.MAV_FRAME_BODY_FRD
        )

        packet = message.pack(self.encoder)

        self.encoder.seq = (
            self.encoder.seq + 1
        ) % 256

        return packet

    def transmit(self, *args, **kwargs):

        raise RuntimeError(
            "Operational transmission disabled"
        )
