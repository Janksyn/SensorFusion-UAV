import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pymavlink.dialects.v20 import common as mavlink

from fusion.obstacle_fusion_v2 import ObstacleFusion

from interfaces.mavlink_encoder import (
    MAVLinkEncoder,
    aggregate_distances
)


fusion = ObstacleFusion(2.5)

fused = fusion.fuse([])

fused["snapshot_monotonic_ns"] = 123456789000

assert aggregate_distances(fused) == [65535] * 72

print("[PASS] Unknown representation")

for index, distance in (
    (0, 2.0),
    (1, 0.8),
    (36, 4.0),
    (72, 5.0),
    (108, 6.0),
    (143, 1.2)
):

    fused["sectors"][index][
        "minimum_horizontal_range_m"
    ] = distance

distances = aggregate_distances(fused)

assert len(distances) == 72

assert distances[0] == 120
assert distances[1] == 80
assert distances[18] == 400
assert distances[36] == 500
assert distances[54] == 600

print("[PASS] Angular mapping and minimum distance")

encoder = MAVLinkEncoder()

packet = encoder.encode(fused)

assert packet[0] == 0xFD

print("[PASS] MAVLink 2 header")

decoder = mavlink.MAVLink(None)

decoded = decoder.parse_char(packet)

assert decoded is not None
assert decoded.get_msgId() == 330
assert list(decoded.distances) == distances
assert decoded.increment_f == 5.0
assert decoded.angle_offset == 0.0

assert decoded.frame == (
    mavlink.MAV_FRAME_BODY_FRD
)

assert decoded.time_usec == 123456789

print("[PASS] MAVLink serialization and decoding")

try:

    encoder.transmit(packet)

except RuntimeError:

    print("[PASS] Transmission blocked")

else:

    raise AssertionError(
        "Transmission must remain blocked"
    )

print("MAVLINK TESTS: PASS")
