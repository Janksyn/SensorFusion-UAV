import sys
import json
import math
import unittest
import random

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fusion.spatial_transform import (
    SpatialTransform,
    IDENTITY
)


# Synthetic convention conversion.
# Not a verified radar calibration.

FLIP_Z = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, -1.0)
)

ROTATION_Z_90 = (
    (0.0, -1.0, 0.0),
    (1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0)
)

TRANSLATION = (-0.160, 0.0875, -0.070)

metrics = {}


class SpatialTransformTests(unittest.TestCase):

    def assertPointEqual(self, actual, expected):
        for a, b in zip(actual, expected):
            self.assertAlmostEqual(a, b, places=10)

    def test_identity(self):
        transform = SpatialTransform(
            IDENTITY,
            IDENTITY,
            (0, 0, 0)
        )

        self.assertPointEqual(
            transform.forward((1, 2, 3)),
            (1, 2, 3)
        )

    def test_axis_convention(self):
        transform = SpatialTransform(
            FLIP_Z,
            IDENTITY,
            (0, 0, 0)
        )

        self.assertPointEqual(
            transform.forward((2, 3, 4)),
            (2, 3, -4)
        )

    def test_translation(self):
        transform = SpatialTransform(
            IDENTITY,
            IDENTITY,
            TRANSLATION
        )

        self.assertPointEqual(
            transform.forward((2, 0, 0)),
            (1.84, 0.0875, -0.070)
        )

    def test_rotation(self):
        transform = SpatialTransform(
            IDENTITY,
            ROTATION_Z_90,
            (0, 0, 0)
        )

        self.assertPointEqual(
            transform.forward((2, 0, 0)),
            (0, 2, 0)
        )

    def test_combined_transform(self):
        transform = SpatialTransform(
            FLIP_Z,
            ROTATION_Z_90,
            TRANSLATION
        )

        self.assertPointEqual(
            transform.forward((2, 3, 4)),
            (-3.16, 2.0875, -4.07)
        )

    def test_inverse(self):
        transform = SpatialTransform(
            FLIP_Z,
            ROTATION_Z_90,
            TRANSLATION
        )

        rng = random.Random(42)

        maximum_error = 0.0

        for _ in range(10000):
            original = tuple(
                rng.uniform(-100, 100)
                for _ in range(3)
            )

            recovered = transform.inverse(
                transform.forward(original)
            )

            error = math.dist(
                original,
                recovered
            )

            maximum_error = max(
                maximum_error,
                error
            )

            self.assertLess(error, 1e-10)

        metrics["inverse_samples"] = 10000
        metrics["maximum_inverse_error_m"] = (
            maximum_error
        )

    def test_distance_preservation(self):
        transform = SpatialTransform(
            FLIP_Z,
            ROTATION_Z_90,
            TRANSLATION
        )

        rng = random.Random(43)

        maximum_error = 0.0

        for _ in range(10000):
            a = tuple(
                rng.uniform(-100, 100)
                for _ in range(3)
            )

            b = tuple(
                rng.uniform(-100, 100)
                for _ in range(3)
            )

            original = math.dist(a, b)

            transformed = math.dist(
                transform.forward(a),
                transform.forward(b)
            )

            error = abs(
                original - transformed
            )

            maximum_error = max(
                maximum_error,
                error
            )

            self.assertLess(error, 1e-10)

        metrics["distance_samples"] = 10000
        metrics["maximum_distance_error_m"] = (
            maximum_error
        )

    def test_invalid_rotation(self):
        with self.assertRaises(ValueError):
            SpatialTransform(
                IDENTITY,
                FLIP_Z,
                (0, 0, 0)
            )

    def test_invalid_matrix(self):
        with self.assertRaises(ValueError):
            SpatialTransform(
                IDENTITY,
                (
                    (2, 0, 0),
                    (0, 1, 0),
                    (0, 0, 1)
                ),
                (0, 0, 0)
            )

    def test_invalid_coordinates(self):
        transform = SpatialTransform(
            IDENTITY,
            IDENTITY,
            (0, 0, 0)
        )

        for point in (
            (None, 0, 0),
            (float("nan"), 0, 0),
            (float("inf"), 0, 0),
            (1, 2)
        ):
            with self.assertRaises(ValueError):
                transform.forward(point)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        SpatialTransformTests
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
        "physical_calibration_verified": False,
        "production_fusion_enabled": False,
        "metrics": metrics
    }

    print("\n===== SPATIAL TRANSFORM SUMMARY =====")
    print(json.dumps(summary, indent=2))

    output = (
        ROOT / "data/processed/"
        "spatial_transform_test_results.json"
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
