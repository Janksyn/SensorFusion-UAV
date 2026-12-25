import argparse
import json
import selectors
import socket
import time
from pathlib import Path
from datetime import datetime
from collections import Counter

parser = argparse.ArgumentParser()

parser.add_argument("--label", required=True)
parser.add_argument("--duration", type=float, default=20)
parser.add_argument("--notes", default="")

args = parser.parse_args()

if args.duration <= 0:
    parser.error("Duration must be positive")

if not args.label.replace("_", "").replace("-", "").isalnum():
    parser.error("Invalid experiment label")

HOST = "127.0.0.1"

PORTS = {
    "stereo": 51001,
    "radar": 51002
}

ROOT = Path(__file__).resolve().parent.parent

timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")

output = (
    ROOT / "data" / "raw" / "calibration" /
    f"{timestamp}_{args.label}"
)

output.mkdir(parents=True, exist_ok=False)

selector = selectors.DefaultSelector()

files = {}
counts = Counter()
types = Counter()
lost = Counter()
invalid = Counter()
previous = {}

metadata = {
    "label": args.label,
    "notes": args.notes,
    "requested_duration_s": args.duration,
    "created_at": datetime.now().astimezone().isoformat(),
    "ports": PORTS,
    "schema_version": 1
}

start = None

try:

    for source, port in PORTS.items():

        sock = socket.socket(
            socket.AF_INET,
            socket.SOCK_DGRAM
        )

        try:
            sock.bind((HOST, port))
            sock.setblocking(False)
            selector.register(
                sock,
                selectors.EVENT_READ,
                data=source
            )
        except Exception:
            sock.close()
            raise

        files[source] = (
            output / f"{source}.jsonl"
        ).open("w", encoding="utf-8")

        print(f"[READY] {source}: {port}")

    print(f"Experiment: {args.label}")
    print(f"Duration: {args.duration:.1f} s")
    print(f"Output: {output}", flush=True)

    start = time.monotonic()
    last_report = start

    while time.monotonic() - start < args.duration:

        for key, _ in selector.select(timeout=0.1):

            source = key.data

            try:
                payload, _ = key.fileobj.recvfrom(65535)
            except BlockingIOError:
                continue

            received_ns = time.monotonic_ns()

            try:
                message = json.loads(payload)

                if message["source"] != source:
                    raise ValueError("Invalid source")

                if message["schema_version"] != 1:
                    raise ValueError("Invalid schema")

                seq = message["sequence"]

                if not isinstance(seq, int):
                    raise ValueError("Invalid sequence")

                if source == "radar":
                    kind = message["msg_id"]

                    if message["kind"] == "perception":
                        kind += ":" + message["data"]["subtype_name"]
                else:
                    kind = "stereo_scan"

            except (ValueError, KeyError, TypeError):
                invalid[source] += 1
                continue

            old = previous.get(source)

            if old is not None and seq > old:
                lost[source] += max(0, seq - old - 1)

            previous[source] = seq

            record = {
                "receiver_monotonic_ns": received_ns,
                "receiver_timestamp_ns": time.time_ns(),
                "message": message
            }

            files[source].write(
                json.dumps(
                    record,
                    separators=(",", ":"),
                    allow_nan=False
                ) + "\n"
            )

            counts[source] += 1
            types[kind] += 1

        now = time.monotonic()

        if now - last_report >= 1:

            elapsed = now - start

            print(
                f"T={elapsed:6.1f}s | "
                f"STEREO={counts['stereo']:5d} | "
                f"RADAR={counts['radar']:5d} | "
                f"LOST={sum(lost.values())} | "
                f"INVALID={sum(invalid.values())}",
                flush=True
            )

            last_report = now

    metadata["completed"] = True

except KeyboardInterrupt:

    metadata["completed"] = False
    print("\nAcquisition interrupted.")

finally:

    for f in files.values():
        f.close()

    for key in list(selector.get_map().values()):
        selector.unregister(key.fileobj)
        key.fileobj.close()

    selector.close()

    metadata["elapsed_s"] = (
        time.monotonic() - start
        if start is not None else 0
    )

    metadata["received"] = dict(counts)
    metadata["lost"] = dict(lost)
    metadata["invalid"] = dict(invalid)
    metadata["message_types"] = dict(types)

    (output / "metadata.json").write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8"
    )

    print("\nAcquisition summary:")
    print(json.dumps(metadata, indent=2))
    print(f"\nSaved: {output}", flush=True)
