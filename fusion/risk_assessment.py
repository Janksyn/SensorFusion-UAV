import math


def stopping_distance(speed, deceleration, latency, margin):

    values = (speed, deceleration, latency, margin)

    if not all(math.isfinite(v) for v in values):
        raise ValueError("Non-finite parameter")

    if (
        speed < 0
        or deceleration <= 0
        or latency < 0
        or margin < 0
    ):
        raise ValueError("Invalid braking parameters")

    return (
        speed * latency
        + speed ** 2 / (2 * deceleration)
        + margin
    )


def assess(
    fused,
    speed_m_s,
    heading_deg,
    deceleration_m_s2,
    latency_s,
    margin_m,
    corridor_half_width_m
):

    if corridor_half_width_m <= 0:
        raise ValueError("Invalid corridor width")

    limit = stopping_distance(
        speed_m_s,
        deceleration_m_s2,
        latency_s,
        margin_m
    )

    heading = math.radians(heading_deg)

    cosine = math.cos(heading)
    sine = math.sin(heading)

    candidates = []

    for sector in fused["sectors"]:

        for obs in sector["evidence"]:

            position = obs.get("reference_position_m")

            if position is None:
                continue

            x = position["x"]
            y = position["y"]

            along = x * cosine + y * sine
            lateral = -x * sine + y * cosine

            if along <= 0:
                continue

            if abs(lateral) > corridor_half_width_m:
                continue

            # Horizontal risk only.
            # No vertical clearance is inferred.

            age_s = obs.get("age_ms", 0) / 1000

            effective_limit = (
                limit + speed_m_s * age_s
            )

            candidates.append({
                "source": obs["source"],
                "type": obs["observation_type"],
                "along_track_m": along,
                "cross_track_m": lateral,
                "vertical_position_m": position["z"],
                "age_ms": obs.get("age_ms"),
                "effective_stopping_distance_m":
                    effective_limit,
                "within_stopping_distance":
                    along <= effective_limit,
                "ttc_s": (
                    along / speed_m_s
                    if speed_m_s > 0 else None
                )
            })

    nearest = min(
        candidates,
        key=lambda item: item["along_track_m"],
        default=None
    )

    if any(
        item["within_stopping_distance"]
        for item in candidates
    ):
        status = "POTENTIAL_COLLISION"

    elif candidates:
        status = "OBSTACLE_AHEAD"

    else:
        status = "UNKNOWN"

    return {
        "status": status,
        "stopping_distance_m": limit,
        "nearest_candidate": nearest,
        "candidate_count": len(candidates),
        "horizontal_assessment_only": True,
        "stationary_obstacle_assumption": True,
        "physical_calibration_verified": False,
        "operational_control_enabled": False
    }
