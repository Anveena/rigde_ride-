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


def prepare(package,out):
    subprocess.run(["pwsh","-NoProfile","-File","Scripts/Coordination/Get-CodeLock.ps1","-Heartbeat"],check=True)
    require(out.is_relative_to(ROOT/"Saved/Temp/Tests"),"use fresh test scratch")
    out.mkdir(parents=True)
    info=check_build(package,out,"original")
    exe="RidgeRide/Binaries/Win64/RidgeRide.exe"
    require(sha(ROOT/"Binaries/Win64/RidgeRide.exe").upper()==info["Files"][exe],"workspace/build mismatch")
    return info


def build(package,out):
    info=prepare(package,out)
    if info["Version"]=="StepG1002":
        for r in read_table(G11/"Pairs/sources.csv"):
            if r["path"].startswith("Source"):
                require(sha(ROOT/r["path"])==r["sha256"],r["path"])
    cpp=ROOT/"Source/RidgeRide/Debug/RideTrace.cpp"
    relink(package,out,info,{cpp:instrument(cpp.read_text(encoding="utf8"))},
           [HERE/"perf_probe.inl",HERE/"perf_instrument.py"])


def relink(package,out,info,sources,inputs):
    exe="RidgeRide/Binaries/Win64/RidgeRide.exe"
    path=ROOT/"Intermediate/Build/Win64/x64"
    objects=path/"UnrealGame/Development/RidgeRide"
    ld=path/"RidgeRide/Development/RidgeRide.exe.rsp"
    shared=objects/"RidgeRide.Shared.rsp"
    tool=Path(re.search(r'/external:I "([^"]+/MSVC/[^/]+)/INCLUDE"',shared.read_text()).group(1))/"bin/Hostx64/x64"
    engine=Path(os.environ["UE_59_ROOT"])/"Engine/Source"
    require(read(engine.parent/"Build/Build.version")["Changelist"]==61469031 and
            "14.52.37025" in tool.parts,"revalidate the latency marker ABI for this UE and MSVC pair")
    sdk,version=re.search(r'/external:I "([^"]+/Windows Kits/10)/include/([^/]+)/ucrt"',shared.read_text()).groups()
    env=dict(os.environ,PATH=os.pathsep.join([str(tool),f"{sdk}/bin/{version}/x64",os.environ["PATH"]]))
    def run(command,name,text):
        rsp=out/(name+".rsp")
        rsp.write_text(text,encoding="utf8")
        with (out/(name+".log")).open("wb") as log:
            subprocess.run([tool/(command+".exe"),"@"+str(rsp)],cwd=engine,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    link_args=ld.read_text().replace((ROOT/"Binaries/Win64/RidgeRide").as_posix(),(out/"RidgeRide").as_posix())
    require(all('/'+flag+'"'+out.as_posix()+'/' in link_args for flag in ("OUT:","PDB:")),"UBT link layout")
    files=[ld,shared,Path(__file__),*inputs]
    for cpp,text in sources.items():
        source=out/cpp.name
        source.write_text(text,encoding="utf8")
        args=objects/(cpp.name+".obj.rsp")
        old=(objects/cpp.name).as_posix()
        compile_args=args.read_text().replace(cpp.as_posix(),source.as_posix()).replace(old,source.as_posix())
        link_args=link_args.replace(old+".obj",source.as_posix()+".obj")
        require('/Fo"'+source.as_posix()+'.obj"' in compile_args and
                source.as_posix()+".obj" in link_args,"UBT compile layout")
        run("cl","cl" if len(sources)==1 else cpp.stem,compile_args)
        files.extend([cpp,args])
    run("link","link",link_args)
    target=out/"Probe"
    shutil.copytree(package,target,ignore=shutil.ignore_patterns("Profile","Saved"))
    shutil.copyfile(out/"RidgeRide.exe",target/exe)
    save(out/"probe.json",dict(version=info["Version"],original=info["Files"][exe],probe=sha(target/exe),
        instrumented_cpp=sha(source) if len(sources)==1 else {p.name:sha(out/p.name) for p in sources},
        compiler=str(tool),engine=read(engine.parent/"Build/Build.version"),
        changed=[exe],instrumentation={p.name:sha(p) for p in files}))
    print(target)


if __name__=="__main__":
    build(*(Path(p).resolve() for p in sys.argv[1:]))
