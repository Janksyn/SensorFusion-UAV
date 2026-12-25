import math


def prepare_obstacle_payload(fused):

    # Internal representation only.
    # Not a serialized MAVLink message.
    # No serial port, UDP output or transmission.

    distances = []

    for sector in fused["sectors"]:

        distance = sector[
            "minimum_horizontal_range_m"
        ]

        distances.append(
            None if distance is None
            else math.floor(distance * 100)
        )

    return {
        "distance_unit": "cm",
        "angular_increment_deg":
            fused["resolution_deg"],
        "reference_frame":
            fused["reference_frame"],
        "distances": distances,
        "unknown_representation": None,
        "physical_calibration_verified": False,
        "mavlink_serialized": False,
        "transmission_enabled": False
    }


def transmit(*args, **kwargs):

    raise RuntimeError(
        "Transmission blocked: "
        "physical validation required"
    )
