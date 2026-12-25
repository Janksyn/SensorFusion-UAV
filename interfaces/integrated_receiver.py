import sys
import json
import time
import socket
import argparse
import selectors

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fusion.integrated_pipeline import IntegratedPipeline
from fusion.risk_assessment import assess


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--duration",
        type=float,
        default=30
    )

    parser.add_argument(
        "--rate",
        type=float,
        default=15
    )

    args = parser.parse_args()

    if args.duration <= 0 or args.rate <= 0:
        parser.error("Duration and rate must be positive")

    pipeline = IntegratedPipeline()

    selector = selectors.DefaultSelector()

    received = 0
    rejected = 0
    snapshots = 0

    start = time.monotonic()
    next_snapshot = start

    try:

        for source, port in (
            ("stereo", 51001),
            ("radar", 51002)
        ):

            sock = socket.socket(
                socket.AF_INET,
                socket.SOCK_DGRAM
            )

            try:
                sock.bind(("127.0.0.1", port))
                sock.setblocking(False)

                selector.register(
                    sock,
                    selectors.EVENT_READ,
                    source
                )

            except Exception:
                sock.close()
                raise

            print(f"[READY] {source}: {port}")

        while time.monotonic() - start < args.duration:

            for key, _ in selector.select(timeout=0.01):

                try:
                    payload, _ = key.fileobj.recvfrom(65535)

                except BlockingIOError:
                    continue

                now_ns = time.monotonic_ns()

                try:

                    message = json.loads(payload)

                    if message["source"] != key.data:
                        raise ValueError("Invalid source")

                    if pipeline.update(message, now_ns):
                        received += 1
                    else:
                        rejected += 1

                except (ValueError, KeyError, TypeError):
                    rejected += 1

            now = time.monotonic()

            if now >= next_snapshot:

                fused = pipeline.snapshot(
                    time.monotonic_ns()
                )

                # Synthetic scenario, not flight telemetry.

                risk = assess(
                    fused,
                    speed_m_s=2.0,
                    heading_deg=0.0,
                    deceleration_m_s2=2.0,
                    latency_s=0.1,
                    margin_m=0.5,
                    corridor_half_width_m=1.0
                )

                snapshots += 1

                if snapshots % 15 == 0:

                    print(json.dumps({
                        "received": received,
                        "rejected": rejected,
                        "snapshots": snapshots,
                        "mapped":
                            fused["mapped_observation_count"],
                        "risk": risk,
                        "mavlink_transmission": False
                    }), flush=True)

                next_snapshot = now + 1 / args.rate

    finally:

        for key in list(selector.get_map().values()):

            selector.unregister(key.fileobj)
            key.fileobj.close()

        selector.close()

    print(json.dumps({
        "received": received,
        "rejected": rejected,
        "snapshots": snapshots,
        "buffer_counters": pipeline.buffer.counters(),
        "mavlink_transmission": False
    }, indent=2))

    if received == 0:
        raise RuntimeError("No sensor messages received")


if __name__ == "__main__":
    main()
