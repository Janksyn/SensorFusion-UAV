import sys
import json
import unittest

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fusion.obstacle_fusion import ObstacleFusion


def observation(
    source="stereo",
    angle=0.0,
    distance=2.0,
    kind="angular_sector",
    status="REPORTED"
):

    return {
        "source": source,
        "observation_type": kind,
        "measurement_status": status,
        "reference_frame":
            "stereo_midpoint_frd_preliminary",
        "reference_azimuth_deg": angle,
        "reference_horizontal_range_m": distance
    }


class ObstacleFusionTests(unittest.TestCase):

    def setUp(self):
        self.fusion = ObstacleFusion(2.5)

    def test_map_resolution(self):

        self.assertEqual(
            self.fusion.sector_count,
            144
        )

    def test_angular_wrap(self):

        for angle in (0, 360, -360):

            self.assertEqual(
                self.fusion.sector_index(angle),
                0
            )

        self.assertEqual(
            self.fusion.sector_index(180),
            self.fusion.sector_index(-180)
        )

    def test_empty_map(self):

        result = self.fusion.fuse([])

        self.assertTrue(all(
            s["status"] == "UNKNOWN"
            for s in result["sectors"]
        ))

    def test_stereo_only(self):

        result = self.fusion.fuse([
            observation(distance=0.8)
        ])

        sector = result["sectors"][0]

        self.assertEqual(
            sector["status"],
            "SINGLE_SENSOR"
        )

        self.assertEqual(
            sector["minimum_horizontal_range_m"],
            0.8
        )

    def test_radar_only(self):

        result = self.fusion.fuse([
            observation(
                source="radar",
                angle=90,
                distance=4,
                kind="obstacle_candidate",
                status="CANDIDATE"
            )
        ])

        index = self.fusion.sector_index(90)
        sector = result["sectors"][index]

        self.assertEqual(
            sector["sources"],
            ["radar"]
        )

        self.assertEqual(
            sector["minimum_horizontal_range_m"],
            4
        )

    def test_multi_sensor(self):

        result = self.fusion.fuse([
            observation(distance=1.2),
            observation(
                source="radar",
                distance=3.5,
                kind="obstacle_candidate",
                status="CANDIDATE"
            )
        ])

        sector = result["sectors"][0]

        self.assertEqual(
            sector["status"],
            "MULTI_SENSOR"
        )

        self.assertEqual(
            sector["minimum_horizontal_range_m"],
            1.2
        )

        self.assertEqual(
            sector["evidence_count"],
            2
        )

        self.assertEqual(
            sector["source_minimum_ranges_m"],
            {"stereo": 1.2, "radar": 3.5}
        )

        self.assertFalse(
            sector["association_confirmed"]
        )

    def test_ground_separation(self):

        result = self.fusion.fuse([
            observation(
                source="radar",
                kind="ground_point",
                status="CANDIDATE"
            )
        ])

        self.assertEqual(
            result["mapped_observation_count"],
            0
        )

        self.assertEqual(
            len(result["auxiliary"]["ground"]),
            1
        )

    def test_wire_preservation(self):

        result = self.fusion.fuse([
            observation(
                source="radar",
                kind="wire_candidate",
                status="CANDIDATE"
            )
        ])

        self.assertIn(
            "wire_candidate",
            result["sectors"][0][
                "observation_types"
            ]
        )

    def test_unknown_preservation(self):

        result = self.fusion.fuse([
            observation(status="UNKNOWN")
        ])

        self.assertEqual(
            result["sectors"][0]["status"],
            "UNKNOWN"
        )

        self.assertEqual(
            len(result["auxiliary"]["unknown"]),
            1
        )

    def test_untransformed_preservation(self):

        obs = observation(
            source="radar",
            kind="avoidance_sector"
        )

        obs["reference_frame"] = None

        result = self.fusion.fuse([obs])

        self.assertEqual(
            len(result["auxiliary"]["untransformed"]),
            1
        )

    def test_invalid_distance(self):

        result = self.fusion.fuse([
            observation(distance=-1),
            observation(distance=float("nan")),
            observation(distance=None)
        ])

        self.assertEqual(
            len(result["auxiliary"]["invalid"]),
            3
        )

    def test_multiple_sectors(self):

        result = self.fusion.fuse([
            observation(angle=0),
            observation(angle=90),
            observation(angle=-90),
            observation(angle=180)
        ])

        occupied = [
            sector
            for sector in result["sectors"]
            if sector["evidence_count"] > 0
        ]

        self.assertEqual(len(occupied), 4)

    def test_observation_preservation(self):

        inputs = [
            observation(distance=1),
            observation(distance=2),
            observation(status="UNKNOWN"),
            observation(
                source="radar",
                kind="ground_point"
            ),
            observation(
                source="radar",
                kind="avoidance_sector"
            )
        ]

        result = self.fusion.fuse(inputs)

        self.assertEqual(
            result["input_observation_count"],
            len(inputs)
        )

        self.assertEqual(
            result["mapped_observation_count"]
            + result["auxiliary_observation_count"],
            len(inputs)
        )

        self.assertEqual(
            result["sectors"][0]["evidence"],
            inputs[:2]
        )

    def test_input_not_modified(self):

        obs = observation()

        original = dict(obs)

        result = self.fusion.fuse([obs])

        result["sectors"][0]["evidence"][0][
            "source"
        ] = "modified"

        self.assertEqual(obs, original)

    def test_production_disabled(self):

        result = self.fusion.fuse([])

        self.assertFalse(
            result["production_fusion_enabled"]
        )

        self.assertFalse(
            result["physical_calibration_verified"]
        )


if __name__ == "__main__":

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        ObstacleFusionTests
    )

    result = unittest.TextTestRunner(
        verbosity=2
    ).run(suite)

    summary = {
        "tests_run": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "status": (
            "PASS"
            if result.wasSuccessful()
            else "FAIL"
        ),
        "resolution_deg": 2.5,
        "sector_count": 144,
        "physical_calibration_verified": False,
        "production_fusion_enabled": False
    }

    print("\n===== OBSTACLE FUSION SUMMARY =====")
    print(json.dumps(summary, indent=2))

    output = (
        ROOT / "data/processed/"
        "obstacle_fusion_test_results.json"
    )

    with output.open("x", encoding="utf-8") as f:
        json.dump(
            summary,
            f,
            indent=2,
            allow_nan=False
        )

    print(f"\nSaved: {output}")

    sys.exit(
        0 if result.wasSuccessful() else 1
    )
