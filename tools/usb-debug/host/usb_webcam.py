"""Forward YI RNDIS preview to the installed Windows OBS Virtual Camera."""
import argparse
from contextlib import contextmanager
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


def forward(seconds, live):
    with source(live) as (url, session), av.open(
            url, options={"rtsp_transport": "tcp"}, timeout=(6, 5)) as stream:
        print("RTSP", list(stream.streams), flush=True)
        video = stream.streams.video[0]
        with pyvirtualcam.Camera(width=video.width, height=video.height, fps=30,
                                 fmt=pyvirtualcam.PixelFormat.BGR, backend="obs") as cam:
            start = last = time.monotonic()
            for count, frame in enumerate(stream.decode(video=0), 1):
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
    args = parser.parse_args()
    if args.seconds < 0:
        parser.error("seconds must be non-negative")
    try:
        forward(args.seconds, args.live)
    except KeyboardInterrupt:
        pass
