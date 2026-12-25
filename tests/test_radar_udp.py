import socket
import json
import time
from collections import Counter

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("127.0.0.1", 51002))
sock.settimeout(5)

count = 0
lost = 0
previous = None
start = None
types = Counter()

print("Aguardando radar UDP na porta 51002...", flush=True)

try:
    while True:
        try:
            payload, addr = sock.recvfrom(65535)
        except socket.timeout:
            print("Aguardando pacotes do radar...", flush=True)
            continue

        received_ns = time.monotonic_ns()
        data = json.loads(payload)

        if start is None:
            start = time.monotonic()

        count += 1
        seq = data["sequence"]

        if previous is not None:
            if seq > previous:
                lost += max(0, seq - previous - 1)
            elif seq < previous:
                print("Sequencia reiniciada", flush=True)

        previous = seq

        kind = data["kind"]
        msg_id = data["msg_id"]
        content = data["data"]

        if kind == "perception":
            label = content["subtype_name"]
            entries = content["entry_count"]
        else:
            label = "avoidance"
            entries = len(content["sectors"])

        types[(msg_id, label)] += 1

        elapsed = max(time.monotonic() - start, 0.001)

        latency_ms = (
            received_ns - data["frame_received_monotonic_ns"]
        ) / 1e6

        print(
            f"SEQ={seq} | RX={count} | "
            f"PERDIDOS={lost} | "
            f"HZ={(count-1)/elapsed:.2f} | "
            f"LATENCIA={latency_ms:.3f} ms | "
            f"MSG={msg_id} | {label} | "
            f"ENTRADAS={entries}",
            flush=True
        )

        print(json.dumps(data, allow_nan=False), flush=True)

except KeyboardInterrupt:
    print("\nResumo do teste:")
    print("Pacotes recebidos:", count)
    print("Pacotes perdidos:", lost)

    for key, value in types.items():
        print(key, value)

finally:
    sock.close()
