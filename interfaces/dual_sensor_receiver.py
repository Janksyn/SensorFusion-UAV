import socket
import selectors
import json
import time
from collections import Counter

HOST = "127.0.0.1"

PORTS = {
    "stereo": 51001,
    "radar": 51002
}

selector = selectors.DefaultSelector()

latest = {}
statistics = {}

for source in PORTS:
    statistics[source] = {
        "received": 0,
        "lost": 0,
        "invalid": 0,
        "last_sequence": None,
        "last_received_ns": None,
        "latency_sum_ms": 0.0,
        "latency_max_ms": 0.0,
        "types": Counter()
    }


def process_packet(source, payload, received_ns):

    stats = statistics[source]

    try:
        message = json.loads(payload)

        if message["source"] != source:
            raise ValueError("Invalid source")

        if message["schema_version"] != 1:
            raise ValueError("Invalid schema version")

        sequence = message["sequence"]

        latency_ms = (
            received_ns -
            message["frame_received_monotonic_ns"]
        ) / 1e6

        if source == "radar":
            kind = message["msg_id"]

            if message["kind"] == "perception":
                kind += ":" + message["data"]["subtype_name"]
        else:
            kind = "stereo_scan"

    except (ValueError, KeyError, TypeError) as exc:
        stats["invalid"] += 1
        print(f"[ERROR] {source}: {exc}", flush=True)
        return

    previous = stats["last_sequence"]

    if previous is not None and sequence > previous:
        stats["lost"] += max(0, sequence - previous - 1)

    stats["received"] += 1
    stats["last_sequence"] = sequence
    stats["last_received_ns"] = received_ns
    stats["latency_sum_ms"] += latency_ms
    stats["latency_max_ms"] = max(
        stats["latency_max_ms"],
        latency_ms
    )

    stats["types"][kind] += 1

    latest[(source, kind)] = message


def report(elapsed):

    now_ns = time.monotonic_ns()

    print("\n" + "=" * 76)

    for source, stats in statistics.items():

        received = stats["received"]

        mean_latency = (
            stats["latency_sum_ms"] / received
            if received else 0
        )

        age = (
            (now_ns - stats["last_received_ns"]) / 1e6
            if stats["last_received_ns"] is not None
            else float("inf")
        )

        print(
            f"{source.upper():8s} | "
            f"RX={received:7d} | "
            f"LOST={stats['lost']:5d} | "
            f"HZ={received/elapsed:7.2f} | "
            f"INVALID={stats['invalid']}"
        )

        print(
            f"  Mean latency: {mean_latency:.3f} ms | "
            f"Max latency: {stats['latency_max_ms']:.3f} ms | "
            f"Last packet age: {age:.2f} ms"
        )

        for kind, count in sorted(stats["types"].items()):
            print(
                f"  {kind:38s} "
                f"{count/elapsed:7.2f} Hz"
            )

    print("=" * 76, flush=True)


try:

    for source, port in PORTS.items():

        sock = socket.socket(
            socket.AF_INET,
            socket.SOCK_DGRAM
        )

        sock.bind((HOST, port))
        sock.setblocking(False)

        selector.register(
            sock,
            selectors.EVENT_READ,
            data=source
        )

        print(
            f"[READY] {source}: {HOST}:{port}",
            flush=True
        )

    start = time.monotonic()
    last_report = start

    while True:

        for key, _ in selector.select(timeout=0.1):

            sock = key.fileobj
            source = key.data

            try:
                payload, _ = sock.recvfrom(65535)
            except BlockingIOError:
                continue

            received_ns = time.monotonic_ns()

            process_packet(
                source,
                payload,
                received_ns
            )

        now = time.monotonic()

        if now - last_report >= 2.0:

            report(max(now - start, 0.001))
            last_report = now

except KeyboardInterrupt:

    print("\nReceiver stopped.", flush=True)

finally:

    for key in list(selector.get_map().values()):
        selector.unregister(key.fileobj)
        key.fileobj.close()

    selector.close()
