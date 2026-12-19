"""Internal fit and livery study of HEAD Worldcup Rebels e-Speed Pro | 313226."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ski_race import Shape, generate

if __name__ == "__main__":
    generate(
        3,
        Shape(
            "HEAD Worldcup Rebels e-Speed Pro | 313226",
            1800,
            (108, 65, 93),
            (74, 1064, 1769),
            (165, 1726),
            (47, 7.2, 7.8),
            13.8,
            123,
            (2.25, 6, 3.7),
            (-258, 297, 59),
            85,
            "HEAD",
            "16",
            (0.82, 0.8, 0.73),
            (0.004, 0.52, 0.72),
        ),
    )
