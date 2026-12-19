"""Bounded competing load for the environment self-test. No game or system changes."""
import argparse
import ctypes as c
import json
import os
import threading
from time import perf_counter


# Independent multiply-add chains. One output per thread prevents dead-code elimination.
KERNEL = b"""
.version 7.0
.target sm_75
.address_size 64
.visible .entry busy(.param .u64 dst) {
    .reg .b32 i, n, width, tid;
    .reg .b64 p, offset;
    .reg .f32 a, b, d, e;
    .reg .pred more;
    mov.u32 i, %ctaid.x;
    mov.u32 width, %ntid.x;
    mov.u32 tid, %tid.x;
    mad.lo.u32 i, i, width, tid;
    cvt.rn.f32.u32 a, i;
    mov.f32 b, 0f3f000000;
    mov.f32 d, 0f3f800000;
    mov.f32 e, 0f3f400000;
    mov.u32 n, 512;
loop:
    fma.rn.f32 a, a, 0f3f7fff00, b;
    fma.rn.f32 d, d, 0f3f7ffa00, e;
    fma.rn.f32 b, b, 0f3f7ffe00, e;
    fma.rn.f32 e, e, 0f3f7ff500, 0f3e800000;
    sub.u32 n, n, 1;
    setp.ne.u32 more, n, 0;
    @more bra loop;
    add.f32 a, a, d;
    ld.param.u64 p, [dst];
    mul.wide.u32 offset, i, 4;
    add.u64 p, p, offset;
    st.global.f32 [p], a;
    ret;
}
"""


def cuda_worker():
    driver = c.WinDLL("nvcuda.dll", winmode=0x800)  # System32

    def call(name, *args):
        code = getattr(driver, name)(*args)
        if code:
            raise RuntimeError(f"{name}: CUDA error {code}")

    call("cuInit", 0)
    device = c.c_int()
    call("cuDeviceGet", c.byref(device), 0)
    ctx, module, kernel, dst = (c.c_void_p() for _ in range(4))
    call("cuCtxCreate_v2", c.byref(ctx), 4, device)  # CU_CTX_SCHED_BLOCKING_SYNC
    try:
        call("cuModuleLoadData", c.byref(module), KERNEL)
        call("cuModuleGetFunction", c.byref(kernel), module, b"busy")
        blocks, threads = 4096, 256
        call("cuMemAlloc_v2", c.byref(dst), c.c_size_t(blocks * threads * 4))
        params = (c.c_void_p * 1)(c.addressof(dst))

        def dispatch():
            for _ in range(16):
                call("cuLaunchKernel", kernel, blocks, 1, 1, threads, 1, 1, 0, None, params, None)
            call("cuCtxSynchronize")

        dispatch()  # Resolve lazy initialization before the timed interval.
        yield dispatch
    finally:
        call("cuCtxDestroy_v2", ctx)


def commands(go, stop):
    # Use raw I/O so the daemon never holds a buffered stdin lock during shutdown.
    command = b""
    while len(command) < 16:
        byte = os.read(0, 1)
        if byte in (b"", b"\n"):
            break
        command += byte
    if command.strip() == b"GO":
        go.set()
        os.read(0, 1)  # A second command or parent EOF requests early stop/release.
    stop.set()
    go.set()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("cpu", "gpu"))
    parser.add_argument("duration", type=float)
    args = parser.parse_args()
    if not 0 < args.duration <= 120:
        parser.error("duration must be in (0,120] seconds")

    go, stop = threading.Event(), threading.Event()
    worker = cuda_worker() if args.kind == "gpu" else None
    try:
        work = next(worker) if worker else None
        threading.Thread(target=commands, args=(go, stop), daemon=True).start()
        print("READY", flush=True)
        if not go.wait(120) or stop.is_set():
            return 2
        start = perf_counter()
        while perf_counter() - start < args.duration and not stop.is_set():
            if work:
                work()
        print(json.dumps(dict(start=start, end=perf_counter())), flush=True)
        stop.wait(30)
    finally:
        if worker:
            worker.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
