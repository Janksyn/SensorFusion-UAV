import socket
import json
import time

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("127.0.0.1", 51001))
sock.settimeout(10)

print("Aguardando dados da camera na porta 51001...", flush=True)

count = 0
lost = 0
previous = None
start = None

try:
    while True:
        try:
            payload, addr = sock.recvfrom(65535)
        except socket.timeout:
            print("Aguardando pacotes...", flush=True)
            continue

        received_ns = time.monotonic_ns()
        data = json.loads(payload)

        if start is None:
            start = time.monotonic()

        count += 1
        seq = data["sequence"]

        if previous is not None and seq > previous:
            lost += max(0, seq - previous - 1)

        previous = seq

        elapsed = time.monotonic() - start

        latency_ms = (
            received_ns - data["frame_received_monotonic_ns"]
        ) / 1e6

        print(
            f"SEQ={seq} | "
            f"RX={count} | "
            f"PERDIDOS={lost} | "
            f"FPS={(count-1)/max(elapsed, 0.001):.2f} | "
            f"LATENCIA={latency_ms:.2f} ms | "
            f"VALIDOS={sum(data['valid'])}/16",
            flush=True
        )

        print(json.dumps(data, allow_nan=False), flush=True)

except KeyboardInterrupt:
    print("\nTeste encerrado.")

finally:
    sock.close()
