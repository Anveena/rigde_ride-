"""Exercise generation failures in private directories, without editing the build or engine."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Protocol"))
import generate as g


def rejects(action, reason):
    try:
        action()
    except ValueError as error:
        if reason not in str(error):
            raise
        print("PASS rejected", error)
    else:
        raise ValueError(f"expected rejection: {reason}")


def test_generation(engine, work):
    out = work / "out"
    check = lambda: g.generate(engine, out, True)
    rejects(check, "missing or stale")
    g.generate(engine, out, False)
    binding = out / "World/tree_probe.pb.h"
    expected = binding.read_bytes()
    binding.write_bytes(b"stale")
    rejects(check, "missing or stale")
    g.generate(engine, out, False)
    g.require(binding.read_bytes() == expected, "repair changed content")
    check()
    print("PASS repaired stale file")
    (out / "obsolete.pb.h").touch()
    rejects(check, "obsolete generated files")

    with patch.object(g.subprocess, "check_output", return_value="libprotoc 37.0"):
        rejects(check, "expected libprotoc 30.0, got libprotoc 37.0")
    with patch.object(g, "PY_VERSION", "6.30.1"):
        rejects(check, "expected Python protobuf 6.30.1")
    for module in ("Protobuf", "abseil"):
        rules = Path(f"Source/ThirdParty/{module}/{module}.Build.cs")
        (work / rules).parent.mkdir(parents=True)
        (work / rules).write_bytes((engine / rules).read_bytes())
    header = work / "Source/ThirdParty/Protobuf/30.0/include/google/protobuf/runtime_version.h"
    header.parent.mkdir(parents=True)
    header.write_text("#define PROTOBUF_OSS_VERSION 6030001\n")
    rejects(lambda: g.check_tools(work), "expected UE Protobuf 6030000")

    source = (g.SCHEMA / "World/tree_probe.proto").read_text(encoding="utf-8")
    for field in ("string reused = 4;", "string legacy_name = 101;"):
        (work / "reuse.proto").write_text(source.replace("reserved 4;", "reserved 4;\n  " + field),
                                          encoding="utf-8")
        run = subprocess.run([g.PROTOC, "--proto_path=.", "--descriptor_set_out=probe.bin", "reuse.proto"],
                             cwd=work, capture_output=True, text=True)
        g.require(run.returncode and "reserved" in run.stderr.lower(), f"reserved check failed: {run.stderr}")
        print("PASS rejected", field, run.stderr.strip())


if __name__ == "__main__":
    scratch = g.ROOT / "Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as folder:
        test_generation(Path(sys.argv[1]).resolve(), Path(folder))
