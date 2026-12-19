"""Relink a disposable Win64 diagnostic executable using this workspace's matching UBT inputs."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from perf_archive import sha, G11
from perf_instrument import instrument
from perf_rules import read, save
from test_world_baseline import ROOT, require, read_table, check_build


def build(package,out):
    subprocess.run(["pwsh","-NoProfile","-File","Scripts/Coordination/Get-CodeLock.ps1","-Heartbeat"],check=True)
    require(out.is_relative_to(ROOT/"Saved/Temp/Tests"),"use fresh test scratch")
    out.mkdir(parents=True)
    info=check_build(package,out,"original")
    exe="RidgeRide/Binaries/Win64/RidgeRide.exe"
    require(sha(ROOT/"Binaries/Win64/RidgeRide.exe").upper()==info["Files"][exe],"workspace/build mismatch")
    if info["Version"]=="StepG1002":
        for r in read_table(G11/"Pairs/sources.csv"):
            if r["path"].startswith("Source"):
                require(sha(ROOT/r["path"])==r["sha256"],r["path"])
    path=ROOT/"Intermediate/Build/Win64/x64"
    objects=path/"UnrealGame/Development/RidgeRide"
    cpp=ROOT/"Source/RidgeRide/Debug/RideTrace.cpp"
    args=objects/"RideTrace.cpp.obj.rsp"
    ld=path/"RidgeRide/Development/RidgeRide.exe.rsp"
    shared=objects/"RidgeRide.Shared.rsp"
    tool=Path(re.search(r'/external:I "([^"]+/MSVC/[^/]+)/INCLUDE"',shared.read_text()).group(1))/"bin/Hostx64/x64"
    source=out/"RideTrace.cpp"
    source.write_text(instrument(cpp.read_text(encoding="utf8")),encoding="utf8")
    compile_args=args.read_text().replace(cpp.as_posix(),source.as_posix()).replace(
        objects.as_posix()+"/RideTrace.cpp",source.as_posix())
    link_args=ld.read_text().replace(objects.as_posix()+"/RideTrace.cpp.obj",source.as_posix()+".obj").replace(
        (ROOT/"Binaries/Win64/RidgeRide").as_posix(),(out/"RidgeRide").as_posix())
    require(all('/'+flag+'"'+out.as_posix()+'/' in spec for flag,spec in
                (("Fo",compile_args),("OUT:",link_args),("PDB:",link_args))) and
            source.as_posix()+".obj" in link_args,"UBT response layout changed")
    engine=Path(os.environ["UE_59_ROOT"])/"Engine/Source"
    require(read(engine.parent/"Build/Build.version")["Changelist"]==61469031 and
            "14.52.37025" in tool.parts,"revalidate the latency marker ABI for this UE and MSVC pair")
    sdk,version=re.search(r'/external:I "([^"]+/Windows Kits/10)/include/([^/]+)/ucrt"',shared.read_text()).groups()
    env=dict(os.environ,PATH=os.pathsep.join([str(tool),f"{sdk}/bin/{version}/x64",os.environ["PATH"]]))
    for command,text in (("cl",compile_args),("link",link_args)):
        rsp=out/(command+".rsp")
        rsp.write_text(text,encoding="utf8")
        with (out/(command+".log")).open("wb") as log:
            subprocess.run([tool/(command+".exe"),"@"+str(rsp)],cwd=engine,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    target=out/"Probe"
    shutil.copytree(package,target,ignore=shutil.ignore_patterns("Profile","Saved"))
    shutil.copyfile(out/"RidgeRide.exe",target/exe)
    save(out/"probe.json",dict(version=info["Version"],original=info["Files"][exe],probe=sha(target/exe),
        instrumented_cpp=sha(source),compiler=str(tool),engine=read(engine.parent/"Build/Build.version"),
        changed=[exe],instrumentation={p.name:sha(p) for p in
        (cpp,ld,args,shared,HERE/"perf_probe.inl",HERE/"perf_instrument.py",Path(__file__))}))
    print(target)


if __name__=="__main__":
    build(*(Path(p).resolve() for p in sys.argv[1:]))
