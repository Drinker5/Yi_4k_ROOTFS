"""Measure decoded Live video and audio via local MediaMTX without recording."""
import argparse
import time

import av
import numpy as np


def open_live():
    # MediaMTX accepts RTMP before it has identified the tracks for RTSP.
    deadline = time.monotonic() + 4
    while True:
        try:
            return av.open("rtsp://127.0.0.1:8554/live/camera",
                           options={"rtsp_transport": "tcp"}, timeout=(6, 5))
        except av.error.HTTPNotFoundError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(.25)


def measure(seconds, expect_1080p=False):
    with open_live() as stream:
        print(list(stream.streams), flush=True)
        if not stream.streams.video or not stream.streams.audio:
            raise SystemExit("Expected both video and audio")
        video, audio = stream.streams.video[0], stream.streams.audio[0]
        if expect_1080p and (video.codec_context.name != "h264" or audio.codec_context.name != "aac"):
            raise SystemExit("Expected H.264 and AAC")
        pts = []
        samples = 0
        peaks = []
        start = time.monotonic()
        for packet in stream.demux(video, audio):
            for frame in packet.decode():
                if isinstance(frame, av.VideoFrame):
                    if expect_1080p and (frame.width, frame.height) != (1920, 1080):
                        raise SystemExit("Expected 1920x1080 video")
                    if frame.time is not None:
                        pts.append(frame.time)
                else:
                    if expect_1080p and (frame.sample_rate != 48000 or frame.layout.name != "stereo"):
                        raise SystemExit("Expected stereo 48 kHz audio")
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
    parser.add_argument("--expect-1080p", action="store_true", help="require H.264 1080p + AAC stereo 48 kHz")
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("seconds must be positive")
    measure(args.seconds, args.expect_1080p)
