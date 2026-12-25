import sys
import json
import time
import socket
import argparse
import selectors
import statistics

from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fusion.integrated_pipeline_v2 import IntegratedPipeline
from fusion.risk_assessment import assess
from interfaces.mavlink_encoder import MAVLinkEncoder


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--duration", type=float, default=60
    )

    parser.add_argument(
        "--rate", type=float, default=15
    )

    args = parser.parse_args()

    if args.duration <= 0 or args.rate <= 0:
        parser.error("Invalid duration or rate")

    pipeline = IntegratedPipeline()
    encoder = MAVLinkEncoder()

    selector = selectors.DefaultSelector()

    received = Counter()
    rejected = Counter()
    gaps = Counter()
    sequence_anomalies = Counter()

    previous_sequence = {}

    snapshot_times = []
    processing_times = []
    scheduling_delays = []

    snapshots = 0
    missed_deadlines = 0

    period = round(1e9 / args.rate)

    output = (
        ROOT / "data/processed/"
        "live_fusion_v2.jsonl"
    )

    assert not output.exists()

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

            print(
                f"[READY] {source}: {port}",
                flush=True
            )

        start = time.monotonic_ns()
        cpu_start = time.process_time_ns()

        deadline = start
        end = start + round(args.duration * 1e9)

        next_report = start + 5_000_000_000

        with output.open("x") as destination:

            while time.monotonic_ns() < end:

                timeout = max(
                    0,
                    min(
                        0.01,
                        (deadline - time.monotonic_ns())
                        / 1e9
                    )
                )

                for key, _ in selector.select(timeout):

                    # Drain pending datagrams with a
                    # bounded batch to avoid starvation.

                    for _ in range(32):

                        if time.monotonic_ns() >= deadline:
                            break

                        try:

                            payload, _ = (
                                key.fileobj.recvfrom(65535)
                            )

                        except BlockingIOError:
                            break

                        now_ns = time.monotonic_ns()
                        source = key.data

                        try:

                            message = json.loads(payload)

                            if message["source"] != source:
                                raise ValueError(
                                    "Invalid source"
                                )

                            seq = message["sequence"]

                            if type(seq) is not int:
                                raise ValueError(
                                    "Invalid sequence"
                                )

                            previous = (
                                previous_sequence.get(source)
                            )

                            if previous is not None:

                                if seq > previous + 1:

                                    gaps[source] += (
                                        seq - previous - 1
                                    )

                                elif seq <= previous:

                                    sequence_anomalies[
                                        source
                                    ] += 1

                            previous_sequence[source] = seq

                            if pipeline.update(
                                message, now_ns
                            ):

                                received[source] += 1

                            else:

                                rejected[source] += 1

                        except (
                            ValueError,
                            KeyError,
                            TypeError
                        ):

                            rejected[source] += 1

                now = time.monotonic_ns()

                if now >= deadline:

                    scheduling_delays.append(
                        (now - deadline) / 1e6
                    )

                    t0 = time.perf_counter_ns()

                    fused = pipeline.snapshot(now)

                    risk = assess(
                        fused,
                        speed_m_s=2.0,
                        heading_deg=0.0,
                        deceleration_m_s2=2.0,
                        latency_s=0.1,
                        margin_m=0.5,
                        corridor_half_width_m=1.0
                    )

                    packet = encoder.encode(fused)

                    processing_times.append(
                        (time.perf_counter_ns() - t0)
                        / 1e6
                    )

                    snapshot_times.append(now)

                    snapshots += 1

                    destination.write(json.dumps({
                        "snapshot_monotonic_ns": now,
                        "mapped_observations":
                            fused["mapped_observation_count"],
                        "stream_status":
                            fused["stream_status"],
                        "risk": risk,
                        "mavlink_packet_hex": packet.hex(),
                        "transmitted": False
                    }, allow_nan=False) + "\n")

                    deadline += period

                    finished = time.monotonic_ns()

                    while deadline <= finished:

                        deadline += period
                        missed_deadlines += 1

                if now >= next_report:

                    print(json.dumps({
                        "elapsed_s": round(
                            (now - start) / 1e9, 2
                        ),
                        "received": dict(received),
                        "sequence_gaps": dict(gaps),
                        "snapshots": snapshots,
                        "missed_deadlines":
                            missed_deadlines
                    }), flush=True)

                    next_report += 5_000_000_000

        elapsed = (
            time.monotonic_ns() - start
        ) / 1e9

        cpu_seconds = (
            time.process_time_ns() - cpu_start
        ) / 1e9

    finally:

        for key in list(selector.get_map().values()):

            selector.unregister(key.fileobj)
            key.fileobj.close()

        selector.close()

    assert received["stereo"] > 0
    assert received["radar"] > 0
    assert snapshots > 1

    intervals = [
        (b - a) / 1e6
        for a, b in zip(
            snapshot_times,
            snapshot_times[1:]
        )
    ]

    summary = {
        "status": "COMPLETED",
        "duration_s": elapsed,
        "received": dict(received),
        "rejected": dict(rejected),
        "observed_sequence_gaps": dict(gaps),
        "sequence_anomalies":
            dict(sequence_anomalies),
        "buffer_counters":
            pipeline.buffer.counters(),
        "input_rate_hz":
            sum(received.values()) / elapsed,
        "snapshots": snapshots,
        "target_rate_hz": args.rate,
        "effective_rate_hz": snapshots / elapsed,
        "missed_deadlines": missed_deadlines,
        "mean_snapshot_processing_ms":
            statistics.mean(processing_times),
        "max_snapshot_processing_ms":
            max(processing_times),
        "mean_snapshot_interval_ms":
            statistics.mean(intervals),
        "max_snapshot_interval_ms":
            max(intervals),
        "mean_scheduling_delay_ms":
            statistics.mean(scheduling_delays),
        "max_scheduling_delay_ms":
            max(scheduling_delays),
        "cpu_single_core_percent":
            100 * cpu_seconds / elapsed,
        "cpu_four_cores_percent":
            25 * cpu_seconds / elapsed,
        "physical_calibration_verified": False,
        "mavlink_serialization_enabled": True,
        "mavlink_transmission_enabled": False
    }

    result = (
        ROOT / "data/processed/"
        "live_fusion_v2_summary.json"
    )

    with result.open("x") as f:

        json.dump(summary, f, indent=2)

    print("\n===== LIVE SUMMARY =====")

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
