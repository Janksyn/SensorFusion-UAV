import json
from pathlib import Path
from dataclasses import dataclass
from fusion.fast_copy import fast_copy as deepcopy


@dataclass
class BufferedMessage:
    message: dict
    frame_ns: int
    publish_ns: int
    receiver_ns: int


class TemporalBuffer:

    def __init__(self, config_path):

        with Path(config_path).open(encoding="utf-8") as f:
            self.config = json.load(f)

        self.streams = self.config["streams"]
        self.latest = {}

        self.last_event_ns = None

        self.accepted = 0
        self.rejected = 0
        self.out_of_order = 0

    @staticmethod
    def stream_name(message):

        if message["source"] == "stereo":
            return "stereo_scan"

        if message["source"] == "radar":

            kind = message["msg_id"]

            if message["kind"] == "perception":
                kind += ":" + message["data"]["subtype_name"]

            return kind

        raise ValueError("Unknown sensor source")

    def update(self, message, receiver_ns):

        try:
            if message["schema_version"] != 1:
                raise ValueError("Invalid schema version")

            stream = self.stream_name(message)

            if stream not in self.streams:
                raise ValueError("Unknown stream")

            frame_ns = message["frame_received_monotonic_ns"]
            publish_ns = message["publish_monotonic_ns"]

            if not all(
                type(t) is int
                for t in (frame_ns, publish_ns, receiver_ns)
            ):
                raise ValueError("Invalid timestamp type")

            if not 0 <= frame_ns <= publish_ns <= receiver_ns:
                raise ValueError("Invalid timestamp order")

        except (KeyError, TypeError, ValueError):
            self.rejected += 1
            return False

        if (
            self.last_event_ns is not None
            and receiver_ns < self.last_event_ns
        ):
            self.out_of_order += 1
            return False

        self.last_event_ns = receiver_ns

        previous = self.latest.get(stream)

        if previous is not None:
            if frame_ns <= previous.frame_ns:
                self.out_of_order += 1
                return False

        self.latest[stream] = BufferedMessage(
            message=deepcopy(message),
            frame_ns=frame_ns,
            publish_ns=publish_ns,
            receiver_ns=receiver_ns
        )

        self.accepted += 1

        return True

    def snapshot(self, now_ns):

        if (
            self.last_event_ns is not None
            and now_ns < self.last_event_ns
        ):
            raise ValueError("Snapshot precedes latest event")

        result = {}

        for stream, config in self.streams.items():

            maximum_age = config["provisional_max_age_ms"]

            item = self.latest.get(stream)

            if item is None:

                result[stream] = {
                    "status": "MISSING",
                    "age_ms": None,
                    "max_age_ms": maximum_age,
                    "message": None
                }

                continue

            age_ms = (now_ns - item.frame_ns) / 1e6

            status = (
                "VALID"
                if age_ms <= maximum_age
                else "STALE"
            )

            result[stream] = {
                "status": status,
                "age_ms": age_ms,
                "max_age_ms": maximum_age,
                "frame_ns": item.frame_ns,
                "publish_ns": item.publish_ns,
                "receiver_ns": item.receiver_ns,
                "message": (
                    deepcopy(item.message)
                    if status == "VALID"
                    else None
                )
            }

        return result

    def counters(self):

        return {
            "accepted": self.accepted,
            "rejected": self.rejected,
            "out_of_order": self.out_of_order
        }
