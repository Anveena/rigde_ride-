"""Compare local contrast in fixed patches of the Rider02 front review frame."""
from pathlib import Path
import argparse
import json

import cv2 as cv
import numpy as np

# Fixed 3840x2160, 120 cm, 31 degree camera. Exclude lashes, hair and hard edges.
REGIONS = {"forehead": (1820, 660, 170, 105), "lit_cheek": (1595, 1115, 130, 105),
           "shadow_cheek": (2110, 1115, 130, 105), "nose": (1880, 1075, 68, 95)}


def measure(path):
    image = cv.imdecode(np.fromfile(path, np.uint8), cv.IMREAD_GRAYSCALE)
    if image is None or image.shape != (2160, 3840):
        raise ValueError(path)
    data = {}
    for name, (x, y, w, h) in REGIONS.items():
        patch = image[y:y+h, x:x+w].astype(np.float32)
        band = cv.GaussianBlur(patch, (0, 0), 1) - cv.GaussianBlur(patch, (0, 0), 3)
        data[name] = dict(gray=round(float(patch.mean()), 3),
                          band_rms=round(float(np.sqrt(np.mean(band[9:-9, 9:-9] ** 2))), 4))
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(dict(regions=REGIONS, frames={p.as_posix(): measure(p) for p in args.frames}), indent=2))

