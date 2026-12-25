import json
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parent.parent

DATA = ROOT / "data/raw/calibration/20261225-131437_baseline"

stereo = defaultdict(Counter)

radar = defaultdict(
    lambda: defaultdict(Counter)
)

radar_values = defaultdict(Counter)
radar_angles = defaultdict(Counter)
radar_examples = defaultdict(dict)

with (DATA / "stereo.jsonl").open() as f:

    for line in f:

        message = json.loads(line)["message"]

        for index, (angle, depth, valid) in enumerate(
            zip(
                message["angles_deg"],
                message["distances_m"],
                message["valid"]
            )
        ):

            stereo[index]["angle_deg"] = angle
            stereo[index]["total"] += 1

            if valid:
                stereo[index]["valid"] += 1
            else:
                stereo[index]["unknown"] += 1

with (DATA / "radar.jsonl").open() as f:

    for line in f:

        message = json.loads(line)["message"]

        if message["kind"] != "avoidance":
            continue

        stream = message["msg_id"]

        for sector in message["data"]["sectors"]:

            index = sector["index"]
            distance = sector["distance_cm"]

            stats = radar[stream][index]

            stats["total"] += 1

            if sector["is_default"]:

                stats["default"] += 1

            else:

                stats["nondefault"] += 1

                radar_values[stream][distance] += 1

                angle_key = (
                    sector["azimuth_cdeg"],
                    sector["elevation_cdeg"]
                )

                radar_angles[stream][angle_key] += 1

                if distance not in radar_examples[stream]:

                    radar_examples[stream][distance] = {
                        "sequence": message["sequence"],
                        "status_flags":
                            message["data"]["status_flags"],
                        "sector": sector
                    }

                if distance > 10000:
                    stats["above_100m"] += 1

                if distance < 100:
                    stats["below_1m"] += 1

print("===== STEREO SECTOR AVAILABILITY =====")

for index, stats in sorted(stereo.items()):

    valid_percent = (
        100 * stats["valid"] / stats["total"]
    )

    print(
        f"Sector {index:02d} | "
        f"angle={stats['angle_deg']:8.3f} deg | "
        f"valid={stats['valid']:3d} | "
        f"unknown={stats['unknown']:3d} | "
        f"availability={valid_percent:7.3f}%"
    )

for stream in sorted(radar):

    print(f"\n===== {stream}: SECTOR PATTERNS =====")

    for index, stats in sorted(radar[stream].items()):

        print(
            f"Sector {index:02d} | "
            f"total={stats['total']} | "
            f"default={stats['default']} | "
            f"nondefault={stats['nondefault']} | "
            f"above_100m={stats['above_100m']} | "
            f"below_1m={stats['below_1m']}"
        )

    print("\nMost frequent nondefault distances:")

    for distance, count in radar_values[stream].most_common(20):

        print(
            f"distance={distance:6d} cm | "
            f"hex=0x{distance:04X} | "
            f"count={count}"
        )

    print("\nMost frequent nondefault angular pairs:")

    for angles, count in radar_angles[stream].most_common(20):

        print(
            f"azimuth={angles[0]/100:.2f} deg | "
            f"elevation={angles[1]/100:.2f} deg | "
            f"count={count}"
        )

    print("\nExamples above 100 m:")

    unusual = sorted(
        d for d in radar_values[stream]
        if d > 10000
    )

    for distance in unusual[-10:]:

        print(json.dumps(
            radar_examples[stream][distance],
            indent=2
        ))

results = {
    "stereo_sectors": {
        str(index): dict(stats)
        for index, stats in stereo.items()
    },
    "radar_sectors": {
        stream: {
            str(index): dict(stats)
            for index, stats in sectors.items()
        }
        for stream, sectors in radar.items()
    },
    "radar_nondefault_distances_cm": {
        stream: dict(values)
        for stream, values in radar_values.items()
    },
    "radar_distance_examples": dict(radar_examples)
}

output = DATA / "measurement_patterns.json"

output.write_text(
    json.dumps(results, indent=2, allow_nan=False),
    encoding="utf-8"
)

print(f"\nSaved: {output}")
