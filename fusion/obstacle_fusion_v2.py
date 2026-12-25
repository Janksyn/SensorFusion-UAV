import math
from fusion.fast_copy import fast_copy as deepcopy


OBSTACLE_TYPES = {
    "angular_sector",
    "obstacle_candidate",
    "wire_candidate"
}

VALID_STATES = {
    "REPORTED",
    "CANDIDATE"
}


class ObstacleFusion:

    def __init__(self, resolution_deg=2.5):

        if (
            not math.isfinite(resolution_deg)
            or resolution_deg <= 0
            or resolution_deg > 360
        ):
            raise ValueError("Invalid angular resolution")

        count = 360.0 / resolution_deg

        if not math.isclose(
            count,
            round(count),
            rel_tol=0,
            abs_tol=1e-9
        ):
            raise ValueError(
                "Resolution must divide 360 degrees"
            )

        self.resolution_deg = resolution_deg
        self.sector_count = int(round(count))

    def sector_index(self, angle_deg):

        if not math.isfinite(angle_deg):
            raise ValueError("Invalid angle")

        normalized = (
            angle_deg + self.resolution_deg / 2
        ) % 360.0

        return (
            int(normalized / self.resolution_deg)
            % self.sector_count
        )

    def sector_center(self, index):

        angle = index * self.resolution_deg

        return (angle + 180) % 360 - 180

    def empty_map(self):

        return [
            {
                "index": index,
                "center_deg": self.sector_center(index),
                "status": "UNKNOWN",
                "minimum_horizontal_range_m": None,
                "nearest_observation": None,
                "source_minimum_ranges_m": {},
                "sources": [],
                "observation_types": [],
                "evidence_count": 0,
                "evidence": [],
                "association_confirmed": False
            }
            for index in range(self.sector_count)
        ]

    def fuse(self, observations):

        sectors = self.empty_map()

        auxiliary = {
            "ground": [],
            "untransformed": [],
            "unknown": [],
            "invalid": []
        }

        input_count = 0
        mapped_count = 0

        for obs in observations:

            input_count += 1

            if (
                obs["measurement_status"]
                not in VALID_STATES
            ):
                auxiliary["unknown"].append(
                    deepcopy(obs)
                )
                continue

            kind = obs["observation_type"]

            if kind == "ground_point":

                auxiliary["ground"].append(
                    deepcopy(obs)
                )
                continue

            if kind not in OBSTACLE_TYPES:

                auxiliary["untransformed"].append(
                    deepcopy(obs)
                )
                continue

            if obs.get("reference_frame") != (
                "stereo_midpoint_frd_preliminary"
            ):
                auxiliary["untransformed"].append(
                    deepcopy(obs)
                )
                continue

            distance = obs.get(
                "reference_horizontal_range_m"
            )

            angle = obs.get(
                "reference_azimuth_deg"
            )

            if (
                type(distance) not in (int, float)
                or type(angle) not in (int, float)
                or not math.isfinite(distance)
                or not math.isfinite(angle)
                or distance <= 0
            ):
                auxiliary["invalid"].append(
                    deepcopy(obs)
                )
                continue

            index = self.sector_index(angle)
            sector = sectors[index]

            evidence = deepcopy(obs)

            sector["evidence"].append(evidence)
            sector["evidence_count"] += 1

            mapped_count += 1

            source = obs["source"]

            if source not in sector["sources"]:
                sector["sources"].append(source)

            if kind not in sector["observation_types"]:
                sector["observation_types"].append(kind)

            previous = sector[
                "source_minimum_ranges_m"
            ].get(source)

            if previous is None or distance < previous:

                sector["source_minimum_ranges_m"][
                    source
                ] = distance

            previous = sector[
                "minimum_horizontal_range_m"
            ]

            if previous is None or distance < previous:

                sector[
                    "minimum_horizontal_range_m"
                ] = distance

                sector["nearest_observation"] = evidence

        for sector in sectors:

            count = len(sector["sources"])

            if count == 1:
                sector["status"] = "SINGLE_SENSOR"

            elif count > 1:
                sector["status"] = "MULTI_SENSOR"

            sector["sources"].sort()
            sector["observation_types"].sort()

        auxiliary_count = sum(
            len(items)
            for items in auxiliary.values()
        )

        assert input_count == (
            mapped_count + auxiliary_count
        )

        return {
            "schema_version": 1,
            "reference_frame":
                "stereo_midpoint_frd_preliminary",
            "resolution_deg": self.resolution_deg,
            "sector_count": self.sector_count,
            "input_observation_count": input_count,
            "mapped_observation_count": mapped_count,
            "auxiliary_observation_count":
                auxiliary_count,
            "physical_calibration_verified": False,
            "production_fusion_enabled": False,
            "sectors": sectors,
            "auxiliary": auxiliary
        }
