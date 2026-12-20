"""Run each device-owning selection test in a fresh Win64 process."""
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_baseline import ROOT, check_build, require, run, write_table


def matrix(pkg, report, batch):
    report.mkdir(parents=True)
    info = check_build(pkg, report, "base")
    results = []
    tests = [("Bikes", "RidgeBikes.Selection.Local", ["-BikeScreenshots"]),
             ("Snow", "RidgeSnow.Selection.Local", ["-SnowScreenshots"]),
             ("Solo", "RidgeLoadout.Solo.Skis", ["-SnowScreenshots"])]
    for label in ("Add", "Rename", "Skin"):
        tests.append((label, "RidgeLoadout.Menu.Wrap+RidgeRide.Bike.Style", []))
    for label, selector, flags in tests:
        folder = report/label
        install = pkg
        if not flags:
            install = ROOT/"Saved/Packages/Win64/Experiments"/(batch+label)
            chosen = check_build(install, report, label)
            require(chosen["BaseVersion"] == info["Version"], "wrong build")
        log = run(install, folder, ["--scene", "RideLab", "--mode", "free", *flags,
            f"-ExecCmds=Automation RunTests {selector};Quit", "-TestExit=Automation Test Queue Empty"])
        subprocess.run(["pwsh", "-NoProfile", "-Command",
            "$r=& ./Scripts/Validation/Read-AutomationResult.ps1 -LogText "
            "(Get-Content -Raw -LiteralPath $env:RIDGE_TEST_LOG) -Tests $env:RIDGE_TEST_SELECTOR; "
            "if (!$r.Complete) { throw $r.Missing }"], check=True, cwd=ROOT,
            env=dict(os.environ, RIDGE_TEST_LOG=str(folder/"game.log"), RIDGE_TEST_SELECTOR=selector))
        if not flags:
            require("RidgeLoadout seat=1 rider=PilotTest bike=CycleTest equipment=DeckTest coast=0.15 special=1 attack=300 defense=300" in log
                    and "RidgeLoadout seat=2 rider=Rider01 bike=Bike01 equipment=PairTest coast=0.12 special=0 attack=70 defense=78" in log,
                    "menu assembly: "+label)
        results.append(dict(case=label, tests=selector, version=install.name, exit=0,
                            successful=log.count("Test Completed. Result={Success}")))
        write_table(report/"results.csv", results)
        print("PASS", label, selector, flush=True)


if __name__ == "__main__":
    package, dest, batch = sys.argv[1:]
    matrix(Path(package).resolve(strict=True), Path(dest).resolve(), batch)
