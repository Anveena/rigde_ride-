"""Internal fit and livery study of Atomic Redster G9 FIS Revoshock W 183 | AA0030562."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ski_race import Shape, generate

if __name__ == "__main__":
    generate(
        1,
        Shape(
            "Atomic Redster G9 FIS Revoshock W 183 | AA0030562",
            1830,
            (100, 65, 80.5),
            (67, 1076, 1792),
            (141, 1781),
            (50, 5.5, 6.4),
            13.3,
            104,
            (2.5, 2.6, 5.6),
            (-260, 307, 58),
            75,
            "ATOMIC",
            "16",
            (0.56, 0.009, 0.032),
            (0.73, 0.009, 0.018),
        ),
    )
