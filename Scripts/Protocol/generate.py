"""Offline, deterministic generation using the host UE 5.9 toolchain."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "Protocol"
GENERATED = ROOT / "Intermediate/RidgeProtocol"
TOOLS = Path(os.getenv("RIDGE_PROTOCOL_TOOLS", ROOT / "Saved/Work/Tools/Protocol/30.0")).resolve()
PY_VERSION = "6.30.0"
MAC = sys.platform == "darwin"
PROTOC = TOOLS / "protoc/bin" / ("protoc" if MAC else "protoc.exe")
# The installed engine can lack textual includes. Never mix headers from ProtobufEditor.
SUPPLEMENTS = {
    "google/protobuf/port_def.inc": "948c73d163b93fa6f5335f2b17f2701a47121f09fbe571fb65616c14ea49c22c",
    "google/protobuf/port_undef.inc": "bdaabfe52a163ba68e67c01be2f9f5bbed5dae5f1d843d5ef3e9ef15302c1a6a",
    "absl/numeric/int128_have_intrinsic.inc": "bfb589f4998c1660081f16b5d5e24a93a3bb98091fc12f4aee229eb3c94db480",
    "absl/numeric/int128_no_intrinsic.inc": "0ea92e2e2cbbd436719f58a58743a15c8ff3c9f9df45428410c65883296ca4d2",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def python_runtime():
    site = TOOLS / "python"
    require((site / "google/protobuf/__init__.py").is_file(), f"missing Python protobuf in {site}")
    sys.path.insert(0, str(site))
    import google.protobuf as pb
    require(Path(pb.__file__).resolve().is_relative_to(site) and pb.__version__ == PY_VERSION,
            f"expected Python protobuf {PY_VERSION} in {site}, got {pb.__version__} at {pb.__file__}")
    return pb.__version__


def check_tools(engine):
    third = engine / "Source/ThirdParty"
    base = third / "Protobuf/30.0"
    absl = third / "abseil/20240722.0"
    for module, folder in (("Protobuf", base), ("abseil", absl)):
        rules = (folder.parent / f"{module}.Build.cs").read_text(encoding="utf-8-sig")
        require(re.search(r'^\s*protected readonly string Version\s*=\s*"' + re.escape(folder.name) + '"',
                          rules, re.M), f"expected UE {module} {folder.name}")
    header = base / "include/google/protobuf/runtime_version.h"
    require(re.search(r"^#define PROTOBUF_OSS_VERSION 6030000\s*$", header.read_text(), re.M),
            f"expected UE Protobuf 6030000 in {header}")
    for name in ("libprotobuf", "libutf8_range", "libutf8_validity", "libupb"):
        lib = base / (f"lib/Mac/Release/{name}.a" if MAC else f"lib/Win64/x64/Release/{name}.lib")
        require(lib.is_file() and lib.stat().st_size, f"missing {lib}")
    require(PROTOC.is_file(), f"missing compiler: {PROTOC}")
    version = subprocess.check_output([PROTOC, "--version"], text=True).strip()
    require(version == "libprotoc 30.0", f"expected libprotoc 30.0, got {version}")
    print(f"UE Protobuf 6030000, {version}, Python protobuf {python_runtime()}")
    includes = {}
    for rel, expected in SUPPLEMENTS.items():
        path = (absl if rel.startswith("absl/") else base) / "include" / rel
        if not path.exists():
            path = TOOLS / "include" / rel
            includes[rel] = path
        require(sha256(path.read_bytes()).hexdigest() == expected, f"wrong version or damaged include: {path}")
    return includes


def generate(engine, output, check):
    includes = check_tools(engine)
    schemas = sorted(p.relative_to(SCHEMA).as_posix() for p in SCHEMA.rglob("*.proto"))
    require(schemas, "no protocol sources")
    temp = ROOT / "Saved/Temp"
    temp.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=temp) as work:
        stage = Path(work)
        subprocess.run([PROTOC, "--proto_path=.", f"--cpp_out={stage}", f"--python_out={stage}", *schemas],
                       cwd=SCHEMA, check=True)
        for rel, src in includes.items():
            path = stage / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(src.read_bytes())
        expected = {p.relative_to(stage): p.read_bytes() for p in stage.rglob("*") if p.is_file()}
        for schema in schemas:
            for suffix in (".pb.h", ".pb.cc", "_pb2.py"):
                require(Path(schema[:-6] + suffix) in expected, f"missing {schema} {suffix}")
        existing = {p.relative_to(output) for p in output.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts}
        extra = existing - expected.keys()
        require(not extra, f"obsolete generated files in {output}: {sorted(extra)}")
        changed = [p for p, data in expected.items() if p not in existing or (output/p).read_bytes() != data]
        if check:
            require(not changed, f"missing or stale generated files: {changed}")
        for rel in changed:
            path = output / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            (stage / rel).replace(path)
        for rel, data in sorted(expected.items()):
            require((output / rel).read_bytes() == data, f"generation mismatch: {rel}")
            print(sha256(data).hexdigest(), rel.as_posix())
        print(f"Verified {len(schemas)} schema(s), {len(changed)} generated files updated")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path, help="UE Engine directory")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        if not args.check:
            subprocess.run(["pwsh", "-NoProfile", "-File", "Scripts/Coordination/Get-CodeLock.ps1", "-Heartbeat"],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        generate(args.engine.resolve(), GENERATED, args.check)
    except (ValueError, OSError, ImportError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Protocol preflight failed: {exc}. See Scripts/Protocol/Install-Tools.ps1")
