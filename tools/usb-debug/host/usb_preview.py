"""Verify YI USB Ethernet preview. Optionally save two PNGs. Requires PyAV."""
import argparse
import hashlib
from pathlib import Path
import socket
import time

import av
from yi_control import Camera


def save_png(frame, path):
    encoder = av.CodecContext.create("png", "w")
    encoder.width, encoder.height = frame.width, frame.height
    encoder.pix_fmt = "rgb24"
    packets = encoder.encode(frame.reformat(format="rgb24")) + encoder.encode(None)
    if len(packets) != 1:
        raise RuntimeError("PNG encoding failed")
    with path.open("xb") as output:
        output.write(bytes(packets[0]))


def decode(transport, snapshots):
    with av.open("rtsp://192.168.100.1/live", options={"rtsp_transport": transport},
                 timeout=(6, 5)) as stream:
        hashes = set()
        start = time.monotonic()
        for count, frame in enumerate(stream.decode(video=0), 1):
            if count == 1:
                first = frame.time
            if snapshots and count in (1, 60):
                save_png(frame, snapshots / f"frame-{count}.png")
            hashes.add(hashlib.sha256(bytes(frame.planes[0])).digest())
            if count == 60 or time.monotonic() - start > 10:
                break
        if not hashes:
            raise RuntimeError("no frames")
        print(transport, stream.streams.video[0].codec_context.name,
              frame.width, frame.height, "decoded", count, "distinct", len(hashes),
              "PTS seconds", first, frame.time)
        if count < 60 or len(hashes) < 2:
            raise RuntimeError("insufficient changing frames")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=("tcp", "udp"), default="tcp")
    parser.add_argument("--snapshots", type=Path, help="new directory for frames 1 and 60")
    args = parser.parse_args()
    if args.snapshots:
        args.snapshots.mkdir()
    with socket.create_connection(("192.168.100.1", 7878), timeout=3) as sock:
        print("API source", sock.getsockname()[0])
        camera = Camera(sock)
        start = camera.request(257)
        if start["rval"]:
            raise RuntimeError(f"session rejected: {start['rval']}")
        camera.token = start["param"]
        try:
            result = camera.request(259, param="none_force")["rval"]
            print("start viewfinder", result)
            try:
                decode(args.transport, args.snapshots)
            finally:
                if result == 0:
                    print("stop viewfinder", camera.request(260)["rval"])
        finally:
            print("release", camera.request(258)["rval"], "events", camera.events)
