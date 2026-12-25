"""Build a stack-sampling copy of the current packaged game, under code.lock."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import perf_probe
from perf_archive import G11, sha
from test_world_baseline import ROOT, digest, require, read_table, write_table


def build(package, out, *, grid=False):
    info = perf_probe.prepare(package, out)
    header = HERE/"perf_alloc.inl"
    sources = {}
    patches_by_file = {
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
    }
    mode = "Framework/RidgeGameMode.cpp"
    if "GridTest->Before" in (ROOT/"Source/RidgeRide"/mode).read_text(encoding="utf8"):
        _, before, after = patches_by_file[mode][-1]
        patches_by_file[mode][-1] = ("    if (Valid) FBikeInteractions::Resolve(Bikes,Nearby,Audit);",before,after)
    inputs = [header,Path(__file__)]
    headers = f'#include "{header.as_posix()}"\n'
    if grid:
        extension = HERE/"perf_grid_alloc.inl"
        inputs.append(extension)
        headers += f'#include "{extension.as_posix()}"\n'
        # Enable only after scene loading. The grid's ObjectTrial contains driver data,
        # not the A-D candidate representations. Never change the measurement boundaries.
        patches_by_file["Debug/RideBaseline.cpp"] += [
            ("        if (!Enabled || !Viewport || DrawHandle.IsValid()) return;",
             "        if (GridAlloc::Enabled) Enabled=true;\n", ""),
            ("        RideAlloc::Record(Kind);", "        GridAlloc::Record(Kind);\n", ""),
            ("        RideAlloc::Dump();", "        GridAlloc::Dump();\n", "")]
        # Automation requests an immediate exit after Update and may skip EndPlay.
        patches_by_file["Tests/Integration/GridRunTests.cpp"] = [
            ('    Check(Save(),TEXT("output"));', "", "\n    RideBaseline::Finish();")]
        patches_by_file[mode] += [
            ("    RideBaseline::Ready(Viewport,ObjectActors.Num(),ObjectDisplay::Count(ObjectActors));",
             "    GridAlloc::Enabled=GridTest.IsValid() && Riders.Num()==16;\n", ""),
            ("    if (GridTest) GridTest->Before(Bikes);",
             "    if (GridAlloc::Enabled && GridTest) GridAlloc::Begin(Clock.StepIndex()+1);\n",
             "\n    GridAlloc::Phase=GridAlloc::Riders;"),
            ("    Nearby.Reset();", "    GridAlloc::Phase=GridAlloc::Nearby;\n", ""),
            ("    if (Valid) FBikeInteractions::Resolve(Bikes,Nearby,Audit);",
             "    GridAlloc::Phase=GridAlloc::Resolve;\n", "\n    GridAlloc::Phase=GridAlloc::Finish;"),
            ("    Clock.AdvanceStep();", "    GridAlloc::Phase=GridAlloc::Capture;\n", ""),
            ("        RideBaseline::AbortStep();", "        GridAlloc::End(false);\n", ""),
            ("    RideBaseline::EndStep(Bikes);", "    GridAlloc::End(true);\n", "")]
    for name, patches in patches_by_file.items():
        cpp = ROOT/"Source/RidgeRide"/name
        source = cpp.read_text(encoding="utf8")
        source = source.replace(f'#include "{cpp.stem}.h"', f'#include "{cpp.with_suffix(".h").as_posix()}"')
        source = source.replace('#include "GridRun.h"','#include "Tests/Integration/GridRun.h"')
        source = source.replace('#include "RideStreaming.h"','#include "Framework/RideStreaming.h"')
        if grid and name=="Debug/RideBaseline.cpp":
            # Two races of 1,800 plus time between test completion and exit.
            for anchor in ("Steps.Reserve(720)", "Steps.Num()>=720"):
                require(source.count(anchor)==1, anchor)
                source = source.replace(anchor,anchor.replace("720","8192"))
        for match, before, after in patches:
            require(source.count(match) == 1, f"probe site changed: {match}")
            source = source.replace(match, before+match+after)
        sources[cpp] = headers + f'#line 1 "{cpp.as_posix()}"\n'+source
    if info["Version"] == "StepG1002":
        # G11 predates the LF checkout. Verify both possible checkouts of each recompiled file.
        refs = {ROOT/r["path"]:r["sha256"] for r in read_table(G11/"Pairs/sources.csv")}
        rows = []
        for cpp in sources:
            lf = cpp.read_bytes()
            require(refs[cpp] in (digest(lf),digest(lf.replace(b"\n",b"\r\n"))),str(cpp))
            rows.append(dict(path=str(cpp),actual=sha(cpp),archived=refs[cpp]))
        write_table(out/"source-check.csv",rows)
    perf_probe.relink(package,out,info,sources,inputs)


if __name__ == "__main__":
    build(*(Path(p).resolve() for p in sys.argv[1:]))
