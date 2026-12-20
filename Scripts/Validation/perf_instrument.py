"""Build a read-only Development probe by instrumenting a separate copy of RideTrace.cpp."""
from pathlib import Path


def instrument(source: str) -> str:
    probe = Path(__file__).with_name('perf_probe.inl').read_text(encoding='utf-8')
    patches = (
        ('#include "RideTrace.h"', '#include "Debug/RideTrace.h"'),
        ('#include "HAL/FileManager.h"', '#include "HAL/FileManager.h"\n' + probe + '\n'),
        ('    Seat=LocalSeat;', '    Seat=LocalSeat;\n    RidePerformance::Start(Seat,FPlatformTime::ToSeconds64(StartCycles));'),
        ('    LastStep=Step;', '    LastStep=Step;\n    RidePerformance::Sample(Seat,Sim);'),
    )
    for anchor, replacement in patches:
        if source.count(anchor) != 1:
            raise ValueError(f'Unexpected source revision near {anchor!r}')
        source = source.replace(anchor, replacement)
    return source
