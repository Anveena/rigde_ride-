"""Build Bike01's carbon albedo and its drive-side marks from the supplied photo."""

import argparse
from pathlib import Path
import shutil
import sys

import bpy
import numpy as np


# Each outline follows the visible printing in the 2559 × 1440 reference, in image pixels.
MARKS = {
    "S-WORKS down tube": ((1298, 351, 1587, 720), (
        (1300, 668), (1343, 619), (1390, 564), (1453, 487), (1516, 394), (1559, 350),
        (1573, 367), (1531, 437), (1478, 505), (1437, 563), (1382, 638), (1325, 709))),
    "SPECIALIZED chainstay": ((634, 908, 782, 964), (
        (638, 939), (675, 930), (740, 916), (773, 913), (766, 931), (643, 958))),
    "Rear CANNIBAL sidewall": ((389, 557, 715, 639), (
        (401, 615), (442, 598), (493, 585), (535, 582), (548, 584),
        (544, 602), (495, 605), (447, 618), (407, 632))),
    "HIGHGEAR drive cover": ((1004, 875, 1065, 901), (
        (1010, 882), (1061, 877), (1060, 892), (1010, 895))),
}


def image_write(name, rgba, path):
    height, width = rgba.shape[:2]
    image = bpy.data.images.new(name, width=width, height=height, alpha=True)
    image.colorspace_settings.name = "sRGB"
    image.pixels.foreach_set(np.ascontiguousarray(rgba[::-1], dtype=np.float32).ravel())
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()


def polygon_mask(xx, yy, vertices):
    mask = np.zeros(xx.shape, dtype=bool)
    for (ax, ay), (bx, by) in zip(vertices, vertices[1:] + vertices[:1]):
        if ay != by:
            mask ^= ((yy < ay) != (yy < by)) & (xx < (bx - ax) * (yy - ay) / (by - ay) + ax)
    return mask


def photo_pixels_from(photo, expected_size):
    image = bpy.data.images.load(str(photo.resolve()))
    width, height = image.size
    if (width, height) != expected_size:
        raise ValueError(f"Expected {expected_size} pixels for {photo.name}")
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    return pixels.reshape(height, width, 4)[::-1]


def ink_mask(photo_pixels, bounds, polygon, floor):
    left, top, right, bottom = bounds
    stamp = photo_pixels[top:bottom, left:right, :3]
    yy, xx = np.mgrid[top:bottom, left:right]
    inside = polygon_mask(xx, yy, polygon)
    # Preserve the reflected silhouette as ink coverage. The base finish and
    # the red behind RockShox remain the materials of the matching component.
    luminance = stamp @ np.array((.30, .57, .13), dtype=np.float32)
    alpha = np.clip((luminance - floor) / .22, 0.0, 1.0)
    alpha *= inside & (stamp[..., 1] > .20)
    # Identical ink color at transparent texels for mip filtering.
    ink = np.full(stamp.shape, (.90, .88, .80), dtype=np.float32)
    return np.dstack((ink, alpha))


def build_marks(photo, folder):
    photo_pixels = photo_pixels_from(photo, (2559, 1440))
    for name, ((left, top, right, bottom), polygon) in MARKS.items():
        floor = .49 if "CANNIBAL" in name else .54
        rgba = ink_mask(photo_pixels, (left, top, right, bottom), polygon, floor)
        image_write(name, rgba, folder / f"Bike01-{name.split()[0]}-{left}.png")


def build_head_badge(photo, folder):
    photo_pixels = photo_pixels_from(photo, (3000, 1688))
    polygon = ((1627, 677), (1672, 596), (1706, 566), (1710, 602), (1688, 630),
               (1724, 614), (1746, 647), (1722, 701), (1703, 760), (1718, 834),
               (1678, 808), (1665, 759), (1680, 699), (1646, 711))
    rgba = ink_mask(photo_pixels, (1617, 554, 1757, 843), polygon, .73)
    image_write("Specialized head badge", rgba, folder / "Bike01-HeadBadge.png")


def build_carbon(folder):
    size = 512
    rng = np.random.default_rng(11)
    xx, yy = np.meshgrid(np.arange(size), np.arange(size))

    def noise(frequency_x, frequency_y, x, y):
        grid = rng.random((frequency_y, frequency_x))
        gx, gy = x * frequency_x / size, y * frequency_y / size
        ix, iy = gx.astype(int), gy.astype(int)
        u, v = gx - ix, gy - iy
        u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
        x0, x1 = ix % frequency_x, (ix + 1) % frequency_x
        y0, y1 = iy % frequency_y, (iy + 1) % frequency_y
        return (grid[y0, x0] * (1 - u) + grid[y0, x1] * u) * (1 - v) + (
            grid[y1, x0] * (1 - u) + grid[y1, x1] * u) * v

    broad = noise(13, 10, xx, yy)
    fine = noise(68, 74, xx, yy)
    fibers = noise(19, 118, xx + yy * .55, yy + xx * .27)
    value = .035 + .158 * broad ** 1.50 + .085 * fine ** 2 + .026 * fibers
    image_write("Mottled carbon wrap", np.stack((value, value * .95, value * .88, np.ones_like(value)), axis=-1),
                folder / "Bike01-Carbon.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--head-reference", type=Path,
                        help="06-head-tube.webp beside --reference by default")
    parser.add_argument("--fork-decals", type=Path,
                        default=Path(__file__).resolve().parents[3] / "Assets/Vehicles/Bikes/Bike01/Source/ForkDecals")
    arguments = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    output = Path(__file__).resolve().parents[3] / "Assets/Vehicles/Bikes/Bike01/Textures"
    output.mkdir(exist_ok=True)
    build_carbon(output)
    build_marks(arguments.reference, output)
    build_head_badge(arguments.head_reference or arguments.reference.with_name("06-head-tube.webp"), output)
    shutil.copyfile(arguments.fork_decals / "FrontTireDecal.png", output / "Bike01-Front-1831.png")
    shutil.copyfile(arguments.fork_decals / "RockShoxDecal.png", output / "Bike01-ROCKSHOX-1882.png")
