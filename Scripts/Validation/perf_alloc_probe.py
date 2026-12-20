"""Build a stack-sampling copy of the current packaged game, under code.lock."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import perf_probe
from perf_archive import G11, sha
from test_world_baseline import ROOT, digest, require, read_table, write_table


def build(package, out):
    info = perf_probe.prepare(package, out)
    header = HERE/"perf_alloc.inl"
    sources = {}
    for name, patches in {
        "Debug/RideBaseline.cpp": [
            ("        if (!Current) return;\n        if (Kind==0)", "        RideAlloc::Record(Kind);\n", ""),
            ("        if (Client.IsValid())", "        RideAlloc::Dump();\n", "")],
        "Framework/RidgeGameMode.cpp": [
            ("    Nearby.Reset();", "    RideAlloc::FScope Allocation(false);\n", ""),
            ("    FBikeInteractions::Resolve(Bikes, Nearby);",
             "    Allocation.Size(Nearby.Num(),Nearby.Max());\n", "\n    RideAlloc::Active=nullptr;")],
        "World/Terrain/OpenMountain.cpp": [
            ("    double ClearCamera(const FVector& Focus,const FVector& Arm)\n    {", "",
             "\n        RideAlloc::FScope Allocation(true);"),
            ("        double Limit=1.;", "        Allocation.Size(Near.Num(),Near.Max());\n", "")]
    }.items():
        cpp = ROOT/"Source/RidgeRide"/name
        source = cpp.read_text(encoding="utf8")
        source = source.replace(f'#include "{cpp.stem}.h"', f'#include "{cpp.with_suffix(".h").as_posix()}"')
        for match, before, after in patches:
            require(source.count(match) == 1, f"probe site changed: {match}")
            source = source.replace(match, before+match+after)
        sources[cpp] = f'#include "{header.as_posix()}"\n#line 1 "{cpp.as_posix()}"\n'+source
    if info["Version"] == "StepG1002":
        # G11 predates the LF checkout. Verify both possible checkouts of each recompiled file.
        refs = {ROOT/r["path"]:r["sha256"] for r in read_table(G11/"Pairs/sources.csv")}
        rows = []
        for cpp in sources:
            lf = cpp.read_bytes()
            require(refs[cpp] in (digest(lf),digest(lf.replace(b"\n",b"\r\n"))),str(cpp))
            rows.append(dict(path=str(cpp),actual=sha(cpp),archived=refs[cpp]))
        write_table(out/"source-check.csv",rows)
    perf_probe.relink(package,out,info,sources,[header,Path(__file__)])


if __name__ == "__main__":
    build(*(Path(p).resolve() for p in sys.argv[1:]))
