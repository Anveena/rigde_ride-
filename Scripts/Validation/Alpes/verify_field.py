"""Compare the 04 and 05 mountain physics data independently of UE rendering."""
from pathlib import Path
import struct
import zlib

import numpy as np

base = Path(__file__).resolve().parents[3] / "Saved/Maps/Alpes"


def read(folder, tag, stride):
    ground = (base/folder/"Alpes.bin").read_bytes()
    data = (base/folder/"Alpes.trails").read_bytes()
    magic, terrain, tiles, items, forks, crc = struct.unpack_from("<4sIIIII", data)
    if magic != tag or zlib.crc32(data[24:]) != crc:
        raise ValueError(f"{folder} trail version or checksum")
    if struct.unpack_from("<I", ground, 12)[0] != terrain or zlib.crc32(ground[16:]) != terrain:
        raise ValueError(f"{folder} terrain checksum")
    offset = 24 + tiles*4
    count = tiles*17*17
    end = offset + count*stride
    if len(data) != end + items*24 + forks*8:
        raise ValueError(f"{folder} trail size")
    nodes = np.frombuffer(data, np.uint8, count*stride, offset).reshape(-1, stride)
    return {
        "ground": ground, "counts": (tiles, items, forks), "tiles": data[24:offset],
        "height": nodes[:, :4].tobytes(), "surface": nodes[:, 4].tobytes(),
        "items and forks": data[end:]
    }


if __name__ == "__main__":
    snow = read("Snow", b"TRL4", 9)
    field = read("Field", b"TRL5", 19)
    for key, expected in snow.items():
        if field[key] != expected:
            raise ValueError(f"Changed physics data in {key}")
    print("Identical ground, heights, surfaces, features and forks.",
          len(field["surface"]), "samples, tiles/features/forks", field["counts"])
