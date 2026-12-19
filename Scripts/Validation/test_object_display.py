"""Exercise live physical instance bindings and the contact overlay in both viewports."""
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_world_baseline import run,require


def check(package,report):
    for seats in (1,2):
        dest = report/str(seats)
        opts = f"--scene CollisionLab --spawn Grass --quick_start {seats} --enable_debug_hud 1 --debug_page contact".split()
        tests = ["RidgeRide.Objects.Display","RidgeRide.Objects.Queries","RidgeRide.Objects.Motion"]
        log = run(package,dest,opts+["-ExecCmds=Automation RunTests "+"+".join(tests)+";Quit",
                                    "-TestExit=Automation Test Queue Empty"])
        for test in tests:
            require(re.search(r"Result=\{Success\}.*Path=\{"+re.escape(test)+r"\}",log),test)
        models = set(re.findall(r"Object (\w+) nanite=(\d) cooked=(\d)",log))
        require(len(models)==6 and all(proxy==cooked for _,proxy,cooked in models),str(models))
        require(log.count("RidgeReady scene=CollisionLab")>=seats and
                (dest/"Saved/Contacts.png").stat().st_size>1000,str(dest))
        print("PASS",seats,sorted(models),flush=True)


if __name__=="__main__":
    check(*(Path(x).resolve() for x in sys.argv[1:]))
