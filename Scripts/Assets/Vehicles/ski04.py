"""Fischer RC4 Noize LT Pro + Z13 GW FF. Tip-to-tail dimensions in mm."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ski_race import Shape, generate

if __name__ == "__main__":
    generate(
        4,
        Shape(
            "Fischer RC4 Noize LT Pro + RC4 Z13 GW FF | P06126",
            length=1730,
            widths=(108, 66, 96),
            extrema=(67, 986, 1681),
            supports=(141, 1667),
            heights=(46, 6.6, 8.2),
            core=13.5,
            mount=121,
            ends=(4.15, 4, 12.8),
            plate=(-265, 291, 60),
            brake=85,
            label="RC4",
            grade="Z13",
            sidewall=(0.045, 0.053, 0.065),
            accent=(0.79, 0.97, 0.012),
        ),
    )
