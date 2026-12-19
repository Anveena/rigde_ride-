"""P2 random access and two-block boundary costs. Run each measurement in a fresh Python process."""
import ctypes
import json
from pathlib import Path
import random
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from zlib import crc32

sys.path.insert(0, str(Path(__file__).resolve().parent))
from world_trial import pb, packed, require


def memory():
    # PROCESS_MEMORY_COUNTERS: two DWORDs followed by eight SIZE_T counters (Win64).
    data = (ctypes.c_size_t * 9)()
    data[0] = ctypes.sizeof(data)
    require(ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(data), data[0]),
            "memory counters")
    return data[1], data[2]


def worker(root, limit, iteration):
    require(ctypes.sizeof(ctypes.c_void_p) == 8, "64-bit Python required")
    rng = random.Random(20261213)
    probes = [rng.randrange(10000) for _ in range(500)]
    before = memory()[1]
    start = perf_counter_ns()
    index = pb.Directory.FromString((root/"index.pb").read_bytes())
    stream = root/"instances.pb"
    size = stream.stat().st_size
    require(index.major == 1 and index.total == 10000 and index.units == "cm_deg", "index")
    with stream.open("rb", buffering=0) as f:
        def read(i):
            b = index.blocks[i]
            require(0 < b.length <= 1048576 and b.offset+b.length <= size, "range")
            f.seek(b.offset)
            wire = f.read(b.length)
            require(len(wire) == b.length and crc32(wire) == b.crc32, "checksum")
            chunk = pb.InstanceChunk.FromString(wire)
            require(chunk.major == 1 and chunk.HasField("ordinal") and chunk.ordinal == i and
                    len(chunk.items) == b.count, "chunk")
            return chunk

        total = sum(len(read(i).items) for i in range(len(index.blocks)))
        sequential = (perf_counter_ns()-start)/1e6
        require(total == 10000, "incomplete read")
        start = perf_counter_ns()
        for n in probes:
            require(read(n//limit).items[n%limit].id == f"Item{n:05d}", "random access")
        random_us = (perf_counter_ns()-start)/len(probes)/1000
        pairs = [rng.randrange(len(index.blocks)-1) for _ in probes]
        start = perf_counter_ns()
        for n in pairs:
            left, right = read(n), read(n+1)
            edge = (n+1)*limit
            require((left.items[-1].id, right.items[0].id) == (f"Item{edge-1:05d}", f"Item{edge:05d}"), "boundary")
        pair_us = (perf_counter_ns()-start)/len(pairs)/1000
    peak = memory()[0]
    return dict(limit=limit, iteration=iteration, blocks=len(index.blocks), payload=size,
                index=(root/"index.pb").stat().st_size, max_block=max(b.length for b in index.blocks),
                seq_ms=sequential, random_us=random_us, pair_us=pair_us,
                peak_kib=peak/1024, peak_minus_start_kib=(peak-before)/1024)


def run(report):
    import test_world_baseline as base
    report.mkdir(parents=True)
    items = [dict(id=r["id"], object=r["object"], cm=[v*100 for v in r["positionM"]], yaw=r["yaw"])
             for r in base.placement("uniform")]
    scratch = base.ROOT / "Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as temp:
        rows = []
        for limit in (64, 256, 1024, 4096):
            folder = Path(temp)
            index, stream = packed([], items, limit)
            (folder/"index.pb").write_bytes(index)
            (folder/"instances.pb").write_bytes(stream)
            for rep in range(6):
                row = json.loads(subprocess.check_output([sys.executable, "-I", "-B", __file__,
                                                          temp, str(limit), str(rep)], text=True))
                rows.append(row)
                base.write_table(report/"chunks.csv", rows)
            print(limit, {k: median(s[k] for s in rows[-5:]) for k in row}, flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        run(Path(sys.argv[1]))
    else:
        print(json.dumps(worker(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))))
