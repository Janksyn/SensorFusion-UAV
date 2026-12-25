import ast
import struct
import json

from pathlib import Path
from dataclasses import dataclass

ROOT = Path(__file__).resolve().parent.parent

SOURCE = (
    Path.home()
    / "dji-agras-radar-limpo"
    / "radar_client"
    / "radar_min_client_rpc_v7.py"
)

tree = ast.parse(
    SOURCE.read_text(encoding="utf-8")
)

required = {
    "AvoidSectorEntry",
    "AvoidanceResult",
    "decode_avoidance_result"
}

nodes = [
    node for node in tree.body
    if isinstance(
        node, (ast.ClassDef, ast.FunctionDef)
    )
    and node.name in required
]

assert {node.name for node in nodes} == required

module = ast.Module(
    body=nodes,
    type_ignores=[]
)

namespace = {
    "dataclass": dataclass,
    "struct": struct,
    "__name__": "__main__"
}

exec(
    compile(module, str(SOURCE), "exec"),
    namespace
)

decode = namespace["decode_avoidance_result"]

results = {}


def build_payload(sectors, counter=0):

    assert len(sectors) == 16

    payload = bytearray(116)

    payload[0] = 6
    payload[1] = 0

    struct.pack_into(
        "<HHH", payload, 2,
        5, 192, 10000
    )

    payload[8] = 0x10

    for i, values in enumerate(sectors):

        struct.pack_into(
            "<HHH",
            payload,
            9 + i * 6,
            *values
        )

    struct.pack_into(
        "<HHH", payload, 105,
        185, 190, 7
    )

    payload[115] = counter

    return bytes(payload)


# TEST 1: individual sectors and distances

distances = [
    0, 1, 16, 100,
    202, 295, 422, 678,
    1000, 2000, 3000, 5000,
    9999, 10000, 30000, 65535
]

sectors = [
    (
        (i * 2100) % 36000,
        (35900 - i * 100) % 36000,
        distance
    )
    for i, distance in enumerate(distances)
]

payload = build_payload(sectors, 255)

result = decode(payload)

assert len(result.sectors) == 16

for i, entry in enumerate(result.sectors):

    expected = sectors[i]

    assert entry.index == i

    assert (
        entry.azimuth_cdeg,
        entry.elevation_cdeg,
        entry.distance_cm
    ) == expected

    assert entry.distance_m == expected[2] / 100

    print(
        f"Sector {i:02d} | "
        f"expected={expected[2] / 100:8.2f} m | "
        f"decoded={entry.distance_m:8.2f} m | PASS"
    )

results["all_16_sectors"] = "PASS"


# TEST 2: default entries

default = (9000, 0, 10000)

result = decode(
    build_payload([default] * 16)
)

assert all(
    entry.is_default
    for entry in result.sectors
)

results["default_entries"] = "PASS"


# TEST 3: independent fields

for index in range(16):

    for distance in distances:

        values = [default] * 16

        values[index] = (
            35999, 35876, distance
        )

        result = decode(
            build_payload(values)
        )

        for i, entry in enumerate(result.sectors):

            assert (
                entry.azimuth_cdeg,
                entry.elevation_cdeg,
                entry.distance_cm
            ) == values[i]

results["field_independence"] = "PASS"

results["individual_sector_cases"] = (
    16 * len(distances)
)


# TEST 4: header and height fields

result = decode(payload)

assert result.type_ver == (6, 0)
assert result.status_flags == 5
assert result.btm_avoid_dis_cm == 192
assert result.up_avoid_dis_cm == 10000

assert result.height_kalman_cm == 185
assert result.height_filtered_cm == 190
assert result.height_confidence == 7

results["header_and_height_fields"] = "PASS"


# TEST 5: counter and last sector

for counter in range(256):

    result = decode(
        build_payload(sectors, counter)
    )

    assert result.tail[11] == counter

    assert (
        result.sectors[15].distance_cm
        == distances[15]
    )

results["counter_independence"] = "PASS"

results["counter_cases"] = 256


# TEST 6: invalid payload lengths

for size in (0, 8, 104, 105, 115, 117, 128):

    try:
        decode(bytes(size))

    except ValueError:
        pass

    else:
        raise AssertionError(
            f"Invalid length accepted: {size}"
        )

results["invalid_payload_lengths"] = "PASS"

results["overall"] = "PASS"

print("\n===== TEST RESULTS =====")

print(json.dumps(results, indent=2))

output = (
    ROOT
    / "data/processed"
    / "radar_decoder_v7_test_results.json"
)

output.parent.mkdir(
    parents=True,
    exist_ok=True
)

output.write_text(
    json.dumps(results, indent=2),
    encoding="utf-8"
)

print(f"\nSaved: {output}")
