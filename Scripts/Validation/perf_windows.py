"""Read-only Win64 interval counters. Times are QPC seconds, creation IDs are FILETIME ticks."""
import ctypes as c
from contextlib import contextmanager
import json
import os
import struct
import subprocess
import time

from perf_rules import CONFIG, read, save, summarize

now = time.perf_counter
kernel = c.WinDLL("kernel32", use_last_error=True)
nt = c.WinDLL("ntdll")
ptr = c.c_void_p


def checked(status):
    if status:
        raise OSError(f"counter status 0x{status & 0xffffffff:08x}")


def process_id(process):
    creation, end, system, user = (c.c_uint64() for _ in range(4))
    if not kernel.GetProcessTimes(ptr(int(process._handle)), c.byref(creation), c.byref(end),
                                  c.byref(system), c.byref(user)):
        raise c.WinError(c.get_last_error())
    return f"{process.pid}@{creation.value}"


# Win64 SYSTEM_PROCESS_INFORMATION fixed prefix.
PROCESS = struct.Struct("<I28xQQQH6xQ8xQQ")


class Reader:
    def __init__(self):
        if struct.calcsize("P") != 8:
            raise OSError("Win64 required")
        self.buffer = c.create_string_buffer(1 << 20)
        self.names = {}

    def system(self):
        size = c.c_ulong()
        status = nt.NtQuerySystemInformation(5, self.buffer, len(self.buffer), c.byref(size))
        if status == -1073741820 and size.value > len(self.buffer):
            self.buffer = c.create_string_buffer(size.value*2)
            status = nt.NtQuerySystemInformation(5, self.buffer, len(self.buffer), c.byref(size))
        checked(status)
        return memoryview(self.buffer)[:size.value]

    def processes(self):
        data = self.system()
        offset, result = 0, {}
        while True:
            advance, born, user, kernel_time, length, address, pid, parent = PROCESS.unpack_from(data, offset)
            if pid:
                cached = self.names.get(pid)
                if cached is None or cached[0] != born:
                    name = c.wstring_at(address, length//2) if length else ""
                    cached = self.names[pid] = (born, f"{pid}@{born}", name)
                result[pid] = (cached[1], parent, cached[2], user+kernel_time)
            if not advance:
                return result
            offset += advance

    def snapshot(self):
        procs = self.processes()
        return dict(t=now(), utc=time.time(), processes=procs)


def ownership(procs, roots, collector):
    """Promote only children born after the matching parent. Never carry a PID across reuse."""
    game = set(roots)
    if game:
        # Revisit out-of-order descendants only when the tree has grown.
        while True:
            before = len(game)
            for key, parent, _, _ in procs.values():
                if parent in procs:
                    older = procs[parent][0]
                    if older in game and int(older.split("@")[1]) <= int(key.split("@")[1]):
                        game.add(key)
            if len(game) == before:
                break
    roots.update(game)
    return {pid: ("game" if key in game else "collector" if pid == collector else
                  "unknown" if not name or key.endswith("@0") else "external")
            for pid, (key, _, name, _) in procs.items()}


def interval(a, b, roots):
    procs = b["processes"]
    roles = ownership(procs, roots, os.getpid())
    cpu = []
    for pid, (key, _, name, total) in procs.items():
        prior = a["processes"].get(pid)
        if prior and prior[0] == key:
            delta = total-prior[3]
        elif int(key.split("@")[1])/1e7-11644473600 >= a["utc"]:
            delta = total  # Only work performed by a process born inside the interval.
        else:
            continue
        if delta > 0:
            cpu.append([key, roles[pid], name, delta])
    return dict(start=a["t"], end=b["t"], cpu=cpu)


@contextmanager
def owned_game(args, cwd, flags):
    # Only the package launcher started here and its descendants belong to this job.
    kernel.CreateJobObjectW.restype = c.c_void_p
    job = c.c_void_p(kernel.CreateJobObjectW(None,None))
    if not job:
        raise c.WinError(c.get_last_error())
    try:
        with subprocess.Popen(args, cwd=cwd, creationflags=flags) as process:
            assigned = kernel.AssignProcessToJobObject(job,c.c_void_p(int(process._handle)))
            try:
                yield process
            finally:
                # A stalled launcher must not leave a child contaminating the next group.
                if process.poll() is None:
                    if not assigned or not kernel.TerminateJobObject(job,1):
                        process.kill()
                    process.wait()
    finally:
        kernel.CloseHandle(job)


class Monitor:
    """A drop-in runner. CPU sampling failures are metadata, never a game verdict."""
    def __init__(self, dest, config=None):
        self.dest = dest
        self.config = config or read(CONFIG)
        self.seconds = 0.
        self.summary = None

    def __call__(self, args, *, cwd, timeout, creationflags, check=False):
        period = self.config["period_ms"]/1000
        run = dict(version=self.config["version"], period_ms=self.config["period_ms"],
                   logical_processors=os.cpu_count(), errors=[])
        rows, roots = [], set()
        previous = reader = None

        def sample():
            nonlocal reader, previous
            try:
                if reader is None:
                    reader = Reader()
                current = reader.snapshot()
                if previous is not None:
                    rows.append(interval(previous, current, roots))
                previous = current
            except (OSError, ValueError, RuntimeError, struct.error) as error:
                run["errors"].append(dict(t=now(), error=str(error)))
                previous = None

        sample()
        run["launch"] = now()
        timer = time.process_time()
        try:
            with owned_game(args, cwd, creationflags) as process:
                try:
                    roots.add(process_id(process))
                except OSError as error:
                    run["errors"].append(dict(t=now(), error=str(error)))
                    # Without a root identity we cannot safely attribute any of this game's work.
                    previous = None
                deadline = run["launch"]+timeout
                while process.poll() is None:
                    remaining = deadline-now()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(args,timeout)
                    try:
                        process.wait(timeout=min(period,remaining))
                    except subprocess.TimeoutExpired:
                        if roots:
                            sample()
                run.update(exit=now(), returncode=process.returncode)
                if roots:
                    sample()
                result = subprocess.CompletedProcess(args,process.returncode)
                if check:
                    result.check_returncode()
                return result
        finally:
            self.seconds = run.setdefault("exit",now())-run["launch"]
            run.update(game_tree=sorted(roots),collector_cpu_s=time.process_time()-timer)
            if previous:
                run["survivors"] = sorted(roots.intersection(p[0] for p in previous["processes"].values()))
            # Merge a very short exit tail with the adjacent interval to limit
            # quantization error from the Windows CPU accounting clock.
            if (len(rows)>1 and rows[-1]["end"]-rows[-1]["start"] < period/2
                    and rows[-1]["start"] == rows[-2]["end"]):
                tail = rows.pop()
                rows[-1]["end"] = tail["end"]
                rows[-1]["cpu"].extend(tail["cpu"])
            self.summary = summarize(rows,run["logical_processors"])
            with (self.dest/"trace.jsonl").open("x",encoding="utf8") as f:
                for row in rows:
                    f.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")
            save(self.dest/"run.json",run)
            save(self.dest/"cpu.json",self.summary)
