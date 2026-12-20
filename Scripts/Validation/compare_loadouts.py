"""P07 selection migration and P08 conservative simulation compatibility for verified packages."""
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_baseline import check_build, require
import data_update as data
import loadouts


def compare(left, right, out):
    out.mkdir(parents=True)
    infos = []
    for side, folder in (("before", left), ("after", right)):
        info = check_build(folder, out, side)
        payload = (folder/data.LOADOUTS).read_bytes()
        inventory = loadouts.inspect_catalog(payload)
        require(info["Versions"] == data.versions(info, inventory), f"{side} loadout version")
        infos.append((info, payload))
    (a, old), (b, new) = infos
    changes = [k for k in ("protocol", "rules", "map", "equipment", "appearance")
               if a["Versions"][k] != b["Versions"][k]]
    if a["Files"][data.BINARY] != b["Files"][data.BINARY]:
        changes.append("binary")
    if a["Files"]["RidgeRide/Maps/Physics.pb"] != b["Files"]["RidgeRide/Maps/Physics.pb"]:
        changes.append("physics")
    try:
        delta = loadouts.diff(old, new)
        migration = True
    except ValueError as exc:
        delta = dict(reason=str(exc))
        migration = False
    # Never treat stable-ID migration as authorization to restore a different build's snapshot.
    result = dict(before=a["Version"], after=b["Version"], changed=changes, delta=delta,
                  migrateSelections=migration, sameSimulationInputs=not (set(changes)-{"appearance"}),
                  sameManifest=(left/"BuildInfo.json").read_bytes() == (right/"BuildInfo.json").read_bytes())
    (out/"decision.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8")
    print(result["before"], result["after"], changes, "migrate", migration, "same inputs", result["sameSimulationInputs"])
    return result


if __name__ == "__main__":
    compare(*(Path(x).resolve() for x in sys.argv[1:]))
