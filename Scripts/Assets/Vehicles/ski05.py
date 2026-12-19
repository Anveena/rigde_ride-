"""Stöckli Laser GS, SRT 12 Black on SRT Speed D20."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ski_race import Shape, generate

if __name__ == "__main__":
    generate(
        5,
        Shape(
            "Stöckli Laser GS | 41010227-20",
            length=1750,
            widths=(118, 68, 97),
            extrema=(66, 1012, 1701),
            supports=(156, 1684),
            heights=(51, 5.8, 7.7),
            core=13.3,
            mount=118,
            ends=(2.91, 4, 12),
            plate=(-286, 315, 62),
            brake=80,
            label="SRT",
            grade="12",
            sidewall=(0.009, 0.011, 0.014),
            accent=(0.56, 0.59, 0.63),
        ),
    )
