import math


IDENTITY = (
    (1.0, 0.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0)
)


def validate_vector(vector):
    if len(vector) != 3:
        raise ValueError("Expected three coordinates")

    if not all(
        type(value) in (int, float)
        and math.isfinite(value)
        for value in vector
    ):
        raise ValueError("Invalid coordinate")

    return tuple(float(value) for value in vector)


def transpose(matrix):
    return tuple(zip(*matrix))


def matvec(matrix, vector):
    return tuple(
        sum(a * b for a, b in zip(row, vector))
        for row in matrix
    )


def determinant(matrix):
    a, b, c = matrix

    return (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )


def validate_matrix(matrix, proper_rotation=False):
    if len(matrix) != 3:
        raise ValueError("Expected a 3x3 matrix")

    matrix = tuple(
        validate_vector(row)
        for row in matrix
    )

    for i in range(3):
        for j in range(3):
            dot = sum(
                matrix[i][k] * matrix[j][k]
                for k in range(3)
            )

            expected = 1.0 if i == j else 0.0

            if not math.isclose(
                dot,
                expected,
                rel_tol=0.0,
                abs_tol=1e-9
            ):
                raise ValueError(
                    "Matrix is not orthogonal"
                )

    det = determinant(matrix)

    if proper_rotation:
        if not math.isclose(
            det, 1.0, abs_tol=1e-9
        ):
            raise ValueError(
                "Rotation determinant must be +1"
            )
    else:
        if not math.isclose(
            abs(det), 1.0, abs_tol=1e-9
        ):
            raise ValueError(
                "Invalid coordinate convention"
            )

    return matrix


class SpatialTransform:

    def __init__(
        self,
        convention,
        rotation,
        translation
    ):
        self.convention = validate_matrix(
            convention
        )

        self.rotation = validate_matrix(
            rotation,
            proper_rotation=True
        )

        self.translation = validate_vector(
            translation
        )

    def forward(self, point):
        point = validate_vector(point)

        converted = matvec(
            self.convention,
            point
        )

        rotated = matvec(
            self.rotation,
            converted
        )

        return tuple(
            value + offset
            for value, offset in zip(
                rotated,
                self.translation
            )
        )

    def inverse(self, point):
        point = validate_vector(point)

        shifted = tuple(
            value - offset
            for value, offset in zip(
                point,
                self.translation
            )
        )

        rotated = matvec(
            transpose(self.rotation),
            shifted
        )

        return matvec(
            transpose(self.convention),
            rotated
        )
