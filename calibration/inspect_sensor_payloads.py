import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent.parent

DATA = ROOT / "data/raw/calibration/20261225-131437_baseline"

samples = {}
counts = Counter()

for source in ("stereo", "radar"):

    with (DATA / f"{source}.jsonl").open() as f:

        for line in f:

            record = json.loads(line)
            message = record["message"]

            if source == "stereo":
                kind = "stereo_scan"

            else:
                kind = message["msg_id"]

                if message["kind"] == "perception":
                    kind += ":" + message["data"]["subtype_name"]

            counts[kind] += 1

            if kind not in samples:
                samples[kind] = message

print("===== SENSOR PAYLOAD INSPECTION =====")

for kind, message in sorted(samples.items()):

    print(f"\n{'=' * 70}")
    print(f"STREAM: {kind}")
    print(f"MESSAGES: {counts[kind]}")
    print("=" * 70)

    sample = json.loads(json.dumps(message))

    data = sample.get("data")

    if isinstance(data, dict):

        for field in ("entries", "sectors"):

            values = data.get(field)

            if isinstance(values, list):

                print(f"{field}: {len(values)} items")

                if field == "entries":
                    data[field] = values[:5]

    print(json.dumps(sample, indent=2))

output = DATA / "sensor_payload_samples.json"

output.write_text(
    json.dumps(samples, indent=2, allow_nan=False),
    encoding="utf-8"
)

print(f"\nFull samples saved: {output}")
