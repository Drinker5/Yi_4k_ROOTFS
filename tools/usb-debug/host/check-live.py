"""Measure decoded Live video and audio via local MediaMTX without recording."""
import argparse
import time

import av
import numpy as np


def measure(seconds):
    with av.open("rtsp://127.0.0.1:8554/live/camera", options={"rtsp_transport": "tcp"},
                 timeout=(6, 5)) as stream:
        print(list(stream.streams), flush=True)
        if not stream.streams.video or not stream.streams.audio:
            raise SystemExit("Expected both video and audio")
        video, audio = stream.streams.video[0], stream.streams.audio[0]
        pts = []
        samples = 0
        peaks = []
        start = time.monotonic()
        for packet in stream.demux(video, audio):
            for frame in packet.decode():
                if isinstance(frame, av.VideoFrame):
                    if frame.time is not None:
                        pts.append(frame.time)
                else:
                    samples += frame.samples
                    values = frame.to_ndarray().astype(np.float32)
                    if not frame.format.name.startswith("flt"):
                        raise SystemExit(f"Unexpected audio format: {frame.format.name}")
                    peaks.append(float(np.abs(values).max()))
            if time.monotonic() - start >= seconds:
                break
        if len(pts) < 2 or not samples or pts[-1] <= pts[0]:
            raise SystemExit("Insufficient decoded data")
        fps = (len(pts) - 1) / (pts[-1] - pts[0])
        print(f"Video: {len(pts)} timed frames, {fps:.2f} fps, "
              f"max PTS gap {max(np.diff(pts))*1000:.1f} ms")
        print(f"Audio: {samples} samples/channel, {audio.rate} Hz, "
              f"peak {20*np.log10(max(max(peaks), 1e-10)):.1f} dBFS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=10)
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("seconds must be positive")
    measure(args.seconds)
