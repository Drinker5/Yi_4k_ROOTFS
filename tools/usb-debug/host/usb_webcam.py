"""Forward YI RNDIS preview to the installed Windows OBS Virtual Camera."""
import argparse
import time

import av
import pyvirtualcam

from usb_batch import Session, USB


def forward(seconds):
    session = Session()
    try:
        session.expect("app_status", "idle")
        session.checked(259, param="none_force")
        try:
            with av.open(f"rtsp://{USB}/live", options={"rtsp_transport": "tcp"},
                         timeout=(6, 5)) as stream:
                print("RTSP", list(stream.streams), flush=True)
                video = stream.streams.video[0]
                with pyvirtualcam.Camera(width=video.width, height=video.height, fps=30,
                                         fmt=pyvirtualcam.PixelFormat.BGR, backend="obs") as cam:
                    start = last = time.monotonic()
                    count = 0
                    for frame in stream.decode(video=0):
                        cam.send(frame.to_ndarray(format="bgr24"))
                        count += 1
                        now = time.monotonic()
                        if count == 1:
                            print(cam.device, frame.width, frame.height, flush=True)
                        if now - last >= 10:
                            session.checked(1, type="app_status")
                            print(f"{count} frames, {count/(now-start):.2f} fps", flush=True)
                            last = now
                        if seconds and now - start >= seconds:
                            break
                    else:
                        raise ConnectionError("RTSP stream ended")
                    print(f"sent {count} frames in {now-start:.2f}s")
        finally:
            session.checked(260)
            print("viewfinder stopped")
    finally:
        session.close()
        print("session closed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=0, help="0: run until Ctrl+C")
    args = parser.parse_args()
    if args.seconds < 0:
        parser.error("seconds must be non-negative")
    try:
        forward(args.seconds)
    except KeyboardInterrupt:
        pass
