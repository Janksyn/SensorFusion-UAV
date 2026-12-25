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

        tail = bytes.fromhex(
            message["data"]["tail_hex"]
        )

        assert len(tail) == 12

        records[message["msg_id"]].append(tail[11])

results = {}

print("===== BYTE 115 COUNTER ANALYSIS =====")

for stream, values in sorted(records.items()):

    increments = [
        (current - previous) % 256
        for previous, current in zip(values, values[1:])
    ]

    distribution = Counter(increments)

    wraps = sum(
        current < previous
        for previous, current in zip(values, values[1:])
    )

    result = {
        "messages": len(values),
        "transitions": len(increments),
        "unique_values": len(set(values)),
        "increment_distribution": dict(distribution),
        "most_common_increment": distribution.most_common(1),
        "wraparound_candidates": wraps,
        "first_30_values": values[:30],
        "last_30_values": values[-30:]
    }

    results[stream] = result

    print(f"\n===== {stream} =====")
    print(json.dumps(result, indent=2))

output = DATA / "avoidance_counter_analysis.json"

output.write_text(
    json.dumps(results, indent=2),
    encoding="utf-8"
)

print(f"\nSaved: {output}")
