"""Verify the spatial capacity tests against a complete installed Development build."""
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_baseline import check_build, require
from perf_windows import Monitor


def exercise(package, report):
    report.mkdir(parents=True)
    before = check_build(package, report, "before")
    args = [str(package/"RidgeRide.exe"), "--scene", "CollisionLab", "--quick_start", "1",
            "-nullrhi", "-unattended", "-nosound", "-forcelogflush", f"-UserDir={report}",
            f"-abslog={report/'game.log'}", "-ExecCmds=Automation Now;RunTests RidgeRide.Capacity.Spatial;Quit",
            "-TestExit=Automation Test Queue Empty"]
    (report/"command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    result = Monitor(report)(args, cwd=package, timeout=180, creationflags=subprocess.CREATE_NO_WINDOW)
    text = (report/"game.log").read_text(encoding="utf-8-sig")
    require(result.returncode == 0 and "Result={Success} Name={Spatial}" in text and
            not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Result=\{Fail", text), str(report))
    for token in ("links=65535 ", "links=65536 ", "links=65537 ", "links=8388607 ", "links=8388608 ",
                  "links=8388609 ", "faces=4194303 ", "faces=4194304 ", "faces=4194305 ",
                  "path=tile", "path=parent", "CellBudget:", "FaceBudget:",
                  "bridge seams=83 queries=249", "road seams=83 queries=249"):
        require(token in text, f"Missing spatial evidence {token}")
    require(before == check_build(package, report, "after"), "Base changed")
    print("PASS", before["Version"], "spatial budgets, parent fallback and seams")


if __name__ == "__main__":
    exercise(*(Path(x).resolve() for x in sys.argv[1:]))
