"""Read OBS Virtual Camera via Windows DirectShow; retain no images."""
import itertools
import time

import av
import numpy as np


with av.open("video=OBS Virtual Camera", format="dshow") as stream:
    print(list(stream.streams))
    start = time.monotonic()
    samples = []
    for frame in itertools.islice(stream.decode(video=0), 90):
        gray = frame.to_ndarray(format="gray")
        # Compare block averages instead of counting noisy pixels as movement.
        height, width = gray.shape
        blocks = gray[:height // 16 * 16, :width // 16 * 16]
        samples.append(blocks.reshape(height // 16, 16, width // 16, 16).mean(axis=(1, 3)))
    elapsed = time.monotonic() - start
    if len(samples) != 90:
        raise SystemExit("DirectShow stopped early")
    delta = max(np.abs(blocks - samples[0]).mean() for blocks in samples)
    print(f"90 frames in {elapsed:.2f}s; mean luma {np.mean(samples):.1f}/255; "
          f"max mean block change {delta:.1f}/255")
    if delta < 8:
        raise SystemExit("No clear scene change; check lighting and move the camera")
