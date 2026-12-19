"""Read-only Win64 interval counters. Times are QPC seconds, creation IDs are FILETIME ticks."""
import ctypes as c
import os
import re
import struct
import time
from collections import defaultdict

now = time.perf_counter
kernel = c.WinDLL("kernel32", use_last_error=True)
nt = c.WinDLL("ntdll")
pdh = c.WinDLL("pdh")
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


# Win64 SYSTEM_PROCESS_INFORMATION fixed prefix, SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION.
PROCESS = struct.Struct("<I28xQQQH6xQ8xQQ")
CORE = struct.Struct("<QQQ24x")
# PDH_RAW_COUNTER_ITEM_W: pointer, status, FILETIME, padding, FirstValue, SecondValue, count.
RAW = struct.Struct("<QI12xq16x")
GPU_NAME = re.compile(r"pid_(\d+)_luid_(.+_phys_\d+)(?:_eng_(\d+)_engtype_(.+))?")
PATHS = {
    "engine": r"\GPU Engine(*)\Running Time",
    "dedicated": r"\GPU Process Memory(*)\Dedicated Usage",
    "shared": r"\GPU Process Memory(*)\Shared Usage",
    "available_bytes": r"\Memory\Available Bytes",
    "commit_bytes": r"\Memory\Committed Bytes",
    "pages_in": r"\Memory\Pages Input/sec",
    "pages_out": r"\Memory\Pages Output/sec",
    "disk_read_bytes": r"\PhysicalDisk(_Total)\Disk Read Bytes/sec",
    "disk_write_bytes": r"\PhysicalDisk(_Total)\Disk Write Bytes/sec",
    "cpu_MHz": r"\Processor Information(_Total)\Processor Frequency",
}



def adapters():
    """Map PDH device keys to DXGI adapters, including software renderers."""
    import uuid

    class Desc(c.Structure):
        _fields_ = [("description", c.c_wchar*128), ("vendor", c.c_uint), ("device", c.c_uint),
                    ("subsystem", c.c_uint), ("revision", c.c_uint), ("vram", c.c_size_t),
                    ("system", c.c_size_t), ("shared", c.c_size_t), ("luid", c.c_uint64),
                    ("flags", c.c_uint)]

    def method(obj, index, *types):
        table = c.cast(obj, c.POINTER(c.POINTER(ptr))).contents
        return c.WINFUNCTYPE(c.c_long, ptr, *types)(table[index])

    factory = ptr()
    iid = uuid.UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le
    checked(c.WinDLL("dxgi", winmode=0x800).CreateDXGIFactory1(iid,c.byref(factory)))
    devices = {}
    try:
        enum = method(factory,12,c.c_uint,c.POINTER(ptr))
        while True:
            adapter = ptr()
            status = enum(factory,len(devices),c.byref(adapter))
            if status & 0xffffffff == 0x887a0002:
                return devices
            checked(status)
            try:
                desc = Desc()
                checked(method(adapter,10,c.POINTER(Desc))(adapter,c.byref(desc)))
                key = f"0x{desc.luid >> 32:08X}_0x{desc.luid & 0xffffffff:08X}"
                devices[key] = dict(name=desc.description, dedicated_bytes=desc.vram,
                                    software=bool(desc.flags & 2), vendor=desc.vendor)
            finally:
                method(adapter,2)(adapter)
    finally:
        method(factory,2)(factory)

class Nvidia:
    """Optional sensors. Use adapter LUID when available, never infer per-process load from these."""
    def __init__(self):
        self.devices = {}
        self.lib = None
        try:
            lib = c.WinDLL("nvml.dll", winmode=0x800)
            checked(lib.nvmlInit_v2())
            self.lib = lib
            count = c.c_uint()
            checked(lib.nvmlDeviceGetCount_v2(c.byref(count)))
            for i in range(count.value):
                handle, luid, mask = ptr(), c.c_uint64(), c.c_uint()
                checked(lib.nvmlDeviceGetHandleByIndex_v2(i, c.byref(handle)))
                key = f"NVML:{i}"
                if hasattr(lib, "nvmlDeviceGetLuid") and not lib.nvmlDeviceGetLuid(
                        handle, c.byref(luid), c.byref(mask)):
                    key = f"0x{luid.value >> 32:08X}_0x{luid.value & 0xffffffff:08X}_phys_{mask.value.bit_length()-1}"
                self.devices[key] = handle
        except (AttributeError, OSError):
            pass

    def read(self):
        sensors = {}
        for device, handle in self.devices.items():
            values = {}
            for name, api, args in (("MHz", "ClockInfo", (0,)), ("mW", "PowerUsage", ()),
                                    ("degC", "Temperature", (0,)), ("throttle_mask", "CurrentClocksThrottleReasons", ())):
                fn = getattr(self.lib, "nvmlDeviceGet"+api, None)
                v = c.c_uint64()
                values[name] = v.value if fn and not fn(handle, *args, c.byref(v)) else None
            sensors[device] = values
        return sensors

    def close(self):
        if self.lib:
            self.lib.nvmlShutdown()


class Reader:
    def __init__(self):
        if struct.calcsize("P") != 8:
            raise OSError("Win64 required")
        self.query = ptr()
        self.counters = {}
        self.buffer = c.create_string_buffer(1 << 20)
        self.gpu_names = {}
        self.names = {}
        self.adapters = adapters()
        self.sensors = Nvidia()
        self.hardware = {device for device, info in self.adapters.items() if not info["software"]}
        nvidia = [k for k in self.hardware if self.adapters[k]["vendor"]==0x10de]
        if len(nvidia)==1 and list(self.sensors.devices)==["NVML:0"]:
            self.sensors.devices[nvidia[0]+"_phys_0"] = self.sensors.devices.pop("NVML:0")
        try:
            checked(pdh.PdhOpenQueryW(None, 0, c.byref(self.query)))
            for key, path in PATHS.items():
                counter = ptr()
                status = pdh.PdhAddEnglishCounterW(self.query, path, 0, c.byref(counter))
                if status and key == "cpu_MHz":
                    continue
                checked(status)
                self.counters[key] = counter
        except Exception:
            self.close()
            raise

    def close(self):
        self.sensors.close()
        if self.query:
            pdh.PdhCloseQuery(self.query)

    def system(self, kind):
        size = c.c_ulong()
        capacity = CORE.size*os.cpu_count() if kind == 8 else len(self.buffer)
        status = nt.NtQuerySystemInformation(kind, self.buffer, capacity, c.byref(size))
        if kind == 5 and status == -1073741820 and size.value > capacity:
            self.buffer = c.create_string_buffer(size.value*2)
            status = nt.NtQuerySystemInformation(kind, self.buffer, len(self.buffer), c.byref(size))
        checked(status)
        return memoryview(self.buffer)[:size.value]

    def processes(self):
        data = self.system(5)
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

    def array(self, counter):
        count, size = c.c_ulong(), c.c_ulong(len(self.buffer))
        checked(pdh.PdhGetRawCounterArrayW(counter, c.byref(size), c.byref(count), self.buffer))
        if not count.value:
            raise OSError("empty PDH counter")
        for name, status, value in RAW.iter_unpack(memoryview(self.buffer)[:count.value*RAW.size]):
            if status not in (0, 1):
                checked(status)
            yield c.wstring_at(name), value

    def gpu_array(self, key, counter):
        # PDH stores the variable-length UTF-16 names after the fixed records.
        # Compare the whole table and every pointer offset before reusing parsed identities.
        count, size = c.c_ulong(), c.c_ulong(len(self.buffer))
        checked(pdh.PdhGetRawCounterArrayW(counter, c.byref(size), c.byref(count), self.buffer))
        if not count.value:
            raise OSError("no WDDM records")
        end = count.value*RAW.size
        names = self.buffer[end:size.value]
        cache = self.gpu_names.get(key)
        records = list(RAW.iter_unpack(memoryview(self.buffer)[:end]))
        addresses = [v[0] for v in records]
        if not cache or cache[0]!=names or cache[1]!=addresses:
            keys = []
            for address in addresses:
                match = GPU_NAME.fullmatch(c.wstring_at(address))
                if not match:
                    raise OSError("unrecognized WDDM counter")
                keys.append((int(match[1]),*match.groups()[1:]))
            cache = self.gpu_names[key] = (names,addresses,keys)
        for identity, (_,status,value) in zip(cache[2],records,strict=True):
            if status not in (0,1):
                checked(status)
            yield identity, value

    def snapshot(self):
        start = now()
        processes = self.processes()
        cores = list(CORE.iter_unpack(self.system(8)))
        if not cores:
            raise OSError("no processors")
        checked(pdh.PdhCollectQueryData(self.query))
        stamp = now()
        wall = time.time()
        engines, memory, stats = {}, {}, {}
        for key, counter in self.counters.items():
            if key not in ("engine", "dedicated", "shared"):
                stats[key] = next(self.array(counter))[1]
                continue
            for (pid,device,index,kind), value in self.gpu_array(key,counter):
                if index is None:
                    memory.setdefault((pid, device), {})[key] = value
                else:
                    engines[pid, device, index, kind] = value
        observed = {device.rsplit("_phys_",1)[0] for _,device,_,_ in engines}
        if not self.hardware or not self.hardware.issubset(observed):
            raise OSError("hardware engine counters unavailable")
        return dict(t=stamp, utc=wall, processes=processes, cores=cores, engines=engines,
                    memory=memory, stats=stats, sensors=self.sensors.read(), skew_ms=(stamp-start)*1000)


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
    dt = b["t"]-a["t"]
    ticks = dt*1e7
    procs = b["processes"]
    roles = ownership(procs, roots, os.getpid())
    old = a["processes"]
    cpu, gpu, vram, busy, errors = [], [], [], [], []
    for pid, (key, parent, name, total) in procs.items():
        prior = old.get(pid)
        # A new process can only contribute the CPU consumed since its birth in this interval.
        same = prior and prior[0] == key
        delta = total-prior[3] if same else total
        if delta < 0:
            errors.append("CPU reset "+key)
        role = roles[pid]
        if not same and int(key.split("@")[1])/1e7-11644473600 < a["utc"]-.025:
            errors.append("unobserved CPU baseline "+key)
            continue
        if delta or role in ("collector", "game"):
            cpu.append([key, role, name, round(delta/ticks*100, 3)])
        if role == "external" and name.lower() in {
            "ridgeride.exe", "cl.exe", "link.exe", "unrealbuildtool.exe", "unrealeditor-cmd.exe",
            "shadercompileworker.exe", "unrealpak.exe", "msbuild.exe", "automationtool.exe",
            "clang-cl.exe", "ubacl.exe", "rc.exe"}:
            busy.append([key, name])
    inventory = defaultdict(set)
    for counter, total in b["engines"].items():
        pid, device, index, kind = counter
        inventory[device].add(index+":"+kind)
        key = procs[pid][0] if pid in procs else f"{pid}@?"
        prior = a["engines"].get(counter)
        if prior is None:
            prior = 0
        delta = total-prior
        if delta:
            role = roles.get(pid, "unknown")
            if pid in old and old[pid][0] != key:
                role = "unknown"
            if delta < 0:
                errors.append("GPU reset "+key)
            gpu.append([key, role, device, index, kind, round(delta/ticks*100, 3)])
    for (pid, device), values in b["memory"].items():
        key = procs[pid][0] if pid in procs else f"{pid}@?"
        if len(values) != 2:
            errors.append("partial VRAM "+key)
        vram.append([key, roles.get(pid, "unknown"), device, values.get("dedicated"), values.get("shared")])
    core_pct = []
    for (i, k, u), (j, l, v) in zip(a["cores"], b["cores"], strict=True):
        total = l+v-k-u
        core_pct.append(round(100*(1-(j-i)/total), 2) if total else None)
    stats = {k: (v-a["stats"][k] if k.startswith(("pages_", "disk_")) else v)
             for k, v in b["stats"].items()}
    if not inventory or not vram or not cpu:
        errors.append("missing critical counters")
    if any(x is None for x in core_pct):
        errors.append("logical processor unavailable")
    residual = max(0, sum(x or 0 for x in core_pct)-sum(v[-1] for v in cpu))
    return dict(unassigned_cpu_pct=round(residual,3), start=a["t"], end=b["t"], utc=b["utc"], dt_ms=dt*1000, skew_ms=b["skew_ms"],
                cpu=cpu, cores_pct=core_pct, gpu=gpu, vram=vram, busy=busy, errors=errors,
                devices={k: sorted(v) for k,v in inventory.items()}, system=stats, sensors=b["sensors"])
