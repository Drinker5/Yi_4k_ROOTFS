"""Forward YI RNDIS preview to the installed Windows OBS Virtual Camera."""
import argparse
from contextlib import contextmanager
from itertools import chain
import time

import av
import pyvirtualcam

from usb_batch import Session, USB


@contextmanager
def source(live):
    if live:
        yield "rtsp://127.0.0.1:8554/live/camera", None
        return
    session = Session()
    try:
        session.expect("app_status", "idle")
        session.checked(259, param="none_force")
        try:
            yield f"rtsp://{USB}/live", session
        finally:
            session.checked(260)
            print("viewfinder stopped")
    finally:
        session.close()
        print("session closed")


def forward(seconds, live, *, low_latency=False):
    options = {"rtsp_transport": "tcp"}
    if low_latency:
        options["fflags"] = "nobuffer"
    with source(live) as (url, session), av.open(
            url, options=options, timeout=(6, 5)) as stream:
        print("RTSP", list(stream.streams), flush=True)
        video = stream.streams.video[0]
        if low_latency:
            # Do not let decoder frame threads hold extra frames.
            video.codec_context.thread_count = 1
            video.codec_context.thread_type = "SLICE"
        frames = stream.decode(video=0)
        first_frame = next(frames, None)
        if first_frame is None:
            raise ConnectionError("RTSP stream ended before the first frame")
        with pyvirtualcam.Camera(width=first_frame.width, height=first_frame.height, fps=30,
                                 fmt=pyvirtualcam.PixelFormat.BGR, backend="obs") as cam:
            start = last = time.monotonic()
            for count, frame in enumerate(chain((first_frame,), frames), 1):
                cam.send(frame.to_ndarray(format="bgr24"))
                now = time.monotonic()
                if count == 1:
                    print(cam.device, frame.width, frame.height, flush=True)
                if now - last >= 10:
                    if session:
                        session.checked(1, type="app_status")
                    print(f"{count} frames, {count/(now-start):.2f} fps", flush=True)
                    last = now
                if seconds and now - start >= seconds:
                    break
            else:
                raise ConnectionError("RTSP stream ended")
            print(f"sent {count} frames in {now-start:.2f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=0, help="0: run until Ctrl+C")
    parser.add_argument("--live", action="store_true", help="read active Live from local MediaMTX")
    parser.add_argument("--low-latency", action="store_true",
                        help="minimize FFmpeg buffering and use single-threaded decoding")
    args = parser.parse_args()
    if args.seconds < 0:
        parser.error("seconds must be non-negative")
    try:
        forward(args.seconds, args.live, low_latency=args.low_latency)
    except KeyboardInterrupt:
        pass
