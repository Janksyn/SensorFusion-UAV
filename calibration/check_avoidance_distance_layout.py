import json
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parent.parent

DATA = ROOT / "data/raw/calibration/20261225-131437_baseline"

stats = defaultdict(Counter)
original_values = defaultdict(Counter)
corrected_values = defaultdict(Counter)
last_sector_values = defaultdict(Counter)
examples = defaultdict(list)

with (DATA / "radar.jsonl").open() as f:

    for line in f:

        message = json.loads(line)["message"]

        if message["kind"] != "avoidance":
            continue

        stream = message["msg_id"]
        sectors = message["data"]["sectors"]

        assert len(sectors) == 16

        stats[stream]["messages"] += 1

        for i in range(15):

            current = sectors[i]
            following = sectors[i + 1]

            original = current["distance_cm"]

            if i == 0:

                low_byte = (original >> 8) & 0xFF

                assert (
                    original & 0xFF
                ) == (
                    current["elevation_cdeg"] >> 8
                )

            else:

                low_byte = original & 0xFF

            high_byte = (
                following["distance_cm"] >> 8
            ) & 0xFF

            corrected = low_byte | (high_byte << 8)

            stats[stream]["evaluated_sectors"] += 1

            if original != corrected:
                stats[stream]["changed"] += 1

            if original > 10000:
                stats[stream]["original_above_100m"] += 1

            if corrected > 10000:
                stats[stream]["corrected_above_100m"] += 1

            original_values[stream][original] += 1
            corrected_values[stream][corrected] += 1

            if original > 10000 and len(examples[stream]) < 20:

                examples[stream].append({
                    "sequence": message["sequence"],
                    "sector": i,
                    "azimuth_deg": current["azimuth_deg"],
                    "elevation_deg": current["elevation_deg"],
                    "original_cm": original,
                    "corrected_cm": corrected,
                    "original_m": original / 100,
                    "corrected_m": corrected / 100
                })

        # Last sector: diagnostic only.
        # Offset 104 is also documented as rolling counter.

        tail = bytes.fromhex(message["data"]["tail_hex"])

        low_byte = sectors[15]["distance_cm"] & 0xFF

        candidate = low_byte | (tail[0] << 8)

        last_sector_values[stream][candidate] += 1

print("===== AVOIDANCE DISTANCE LAYOUT CHECK =====")

for stream in sorted(stats):

    print(f"\n===== {stream} =====")

    print(json.dumps(dict(stats[stream]), indent=2))

    print("\nOriginal distance range:")

    print(
        min(original_values[stream]) / 100,
        "to",
        max(original_values[stream]) / 100,
        "m"
    )

    print("\nReconstructed distance range:")

    print(
        min(corrected_values[stream]) / 100,
        "to",
        max(corrected_values[stream]) / 100,
        "m"
    )

    print("\nMost frequent reconstructed distances:")

    for distance, count in corrected_values[stream].most_common(20):

        print(
            f"{distance:6d} cm | "
            f"{distance / 100:8.2f} m | "
            f"count={count}"
        )

    print("\nExamples of anomalous distances:")

    print(json.dumps(examples[stream], indent=2))

    print("\nLast sector - UNVERIFIED:")

    print(
        last_sector_values[stream].most_common(10)
    )

results = {
    "method": "offline_reconstruction_from_decoded_fields",
    "reference": "radar_link_protocols.md section 4",
    "production_decoder_modified": False,
    "last_sector_verified": False,
    "statistics": {
        stream: dict(values)
        for stream, values in stats.items()
    },
    "original_distances_cm": {
        stream: dict(values)
        for stream, values in original_values.items()
    },
    "reconstructed_distances_cm": {
        stream: dict(values)
        for stream, values in corrected_values.items()
    },
    "last_sector_unverified_cm": {
        stream: dict(values)
        for stream, values in last_sector_values.items()
    },
    "examples": dict(examples)
}

output = DATA / "avoidance_distance_layout_check.json"

output.write_text(
    json.dumps(results, indent=2, allow_nan=False),
    encoding="utf-8"
)

print(f"\nSaved: {output}")
