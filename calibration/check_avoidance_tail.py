import json
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parent.parent

DATA = ROOT / "data/raw/calibration/20261225-131437_baseline"

records = defaultdict(list)

with (DATA / "radar.jsonl").open() as f:

    for line in f:

        message = json.loads(line)["message"]

        if message["kind"] != "avoidance":
            continue

        stream = message["msg_id"]

        data = message["data"]

        tail = bytes.fromhex(data["tail_hex"])

        sector = data["sectors"][15]

        low = sector["distance_cm"] & 0xFF

        high = tail[0]

        distance = low | (high << 8)

        records[stream].append({
            "sequence": message["sequence"],
            "radar_sequence": message["radar_sequence"],
            "byte_104": high,
            "byte_103": low,
            "distance_cm": distance,
            "azimuth_cdeg": sector["azimuth_cdeg"],
            "elevation_cdeg": sector["elevation_cdeg"],
            "default_reconstructed": (
                sector["azimuth_cdeg"] == 9000
                and sector["elevation_cdeg"] == 0
                and distance == 10000
            ),
            "tail_hex": data["tail_hex"]
        })

results = {}

print("===== AVOIDANCE BYTE 104 ANALYSIS =====")

for stream, items in sorted(records.items()):

    byte_counts = Counter(
        item["byte_104"] for item in items
    )

    distance_counts = Counter(
        item["distance_cm"] for item in items
    )

    transitions = Counter()

    increments = 0
    unchanged = 0

    for previous, current in zip(items, items[1:]):

        old = previous["byte_104"]
        new = current["byte_104"]

        transitions[f"{old}->{new}"] += 1

        if new == old:
            unchanged += 1

        if new == ((old + 1) & 0xFF):
            increments += 1

    default_items = [
        item for item in items
        if item["default_reconstructed"]
    ]

    nondefault_items = [
        item for item in items
        if not item["default_reconstructed"]
    ]

    result = {
        "messages": len(items),
        "byte_104_distribution": dict(byte_counts),
        "reconstructed_distances_cm": dict(distance_counts),
        "transitions": dict(transitions),
        "unchanged_transitions": unchanged,
        "increment_by_one_transitions": increments,
        "reconstructed_default_count": len(default_items),
        "reconstructed_nondefault_count": len(nondefault_items),
        "default_byte_104_distribution": dict(Counter(
            item["byte_104"] for item in default_items
        )),
        "nondefault_byte_104_distribution": dict(Counter(
            item["byte_104"] for item in nondefault_items
        )),
        "nondefault_examples": nondefault_items[:10]
    }

    results[stream] = result

    print(f"\n===== {stream} =====")

    print(json.dumps(result, indent=2))

output = DATA / "avoidance_tail_analysis.json"

output.write_text(
    json.dumps(results, indent=2, allow_nan=False),
    encoding="utf-8"
)

print(f"\nSaved: {output}")
