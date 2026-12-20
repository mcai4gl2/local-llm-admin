"""Mac measurements for the bounded trial. Never persist command lines."""

import ctypes
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

GIB = 1024**3


def rollup(rows: list[dict[str, Any]], group: str, reservation: float) -> dict[str, Any]:
    if not rows:
        raise ValueError("Missing measurements")
    peaks: dict[str, float] = {}
    names = {}
    for row in rows:
        for pid, (name, _, peak) in row["processes"].items():
            peaks[pid] = max(peaks.get(pid, 0), peak)
            names[pid] = name

    def total(name: str) -> float:
        return sum(peak for pid, peak in peaks.items() if names[pid] == name)

    return dict(
        samples=len(rows),
        pressure_normal=all(r["pressure"] == 1 for r in rows),
        idle_gb=sum(p[1] for p in rows[0]["processes"].values() if p[0] == group),
        ocr_peak_gb=total(group),
        reservation_gb=reservation,
        aggregate_peak_gb=sum(peaks.values()),
        paddle_peak_gb=total("paddle"),
        nano_peak_gb=total("nano"),
        headroom_gb=6,
        ram_gb=rows[0]["ram"],
        wired_limit_gb=rows[0]["wired_limit"],
        wired_peak_gb=max(r["wired"] for r in rows),
        swap_growth_gb=rows[-1]["swap"] - rows[0]["swap"],
        cpu_peak_pct=max(r["cpu"] for r in rows),
    )


def read(*args: str) -> str:
    return subprocess.check_output(args, text=True).strip()


def classify(rows: dict[str, tuple[str, float]], names: dict[str, str]) -> None:
    while True:
        extra = {
            pid: names[p]
            for pid, (p, _) in rows.items()
            if p in names and (pid not in names or (names[pid] == "other" and names[p] != "other"))
        }
        if not extra:
            break
        names.update(extra)


class Monitor:
    def __init__(self) -> None:
        sdk = Path(read("xcrun", "--show-sdk-path"))
        header = (sdk / "usr/include/sys/resource.h").read_text()
        fields = re.findall(
            r"uint64_t\s+(\w+);", header.split("struct rusage_info_v4 {", 1)[1].split("};", 1)[0]
        )

        class Usage(ctypes.Structure):
            _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(x, ctypes.c_uint64) for x in fields]

        self.usage = Usage
        self.lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        self.ram = int(read("sysctl", "-n", "hw.memsize")) / GIB
        limit = int(read("sysctl", "-n", "iogpu.wired_limit_mb"))
        self.limit = limit / 1024 if limit else int(os.environ["METAL_LIMIT_BYTES"]) / GIB

    def sample(self) -> dict[str, Any]:
        rows = {}
        names = {}
        for line in read("ps", "-axo", "pid=,ppid=,%cpu=,command=").splitlines():
            parts = line.strip().split(None, 3)
            if len(parts) != 4:
                continue
            pid, parent, cpu, cmd = parts
            rows[pid] = (parent, float(cpu))
            if "trial.py worker" in cmd:
                names[pid] = "nano"
            elif "/Volumes/Models/ocr/" in cmd:
                names[pid] = "paddle"
            elif "/Volumes/Models/" in cmd or int(pid) == os.getpid():
                names[pid] = "other"
        classify(rows, names)
        processes = {}
        for pid, name in names.items():
            usage = self.usage()
            if self.lib.proc_pid_rusage(int(pid), 4, ctypes.byref(usage)) == 0:
                processes[pid] = [
                    name,
                    usage.ri_phys_footprint / GIB,
                    usage.ri_lifetime_max_phys_footprint / GIB,
                ]
        vm = read("vm_stat")
        page_size = int(re.search(r"page size of (\d+)", vm)[1])
        wired = int(re.search(r"Pages wired down:\s+(\d+)", vm)[1]) * page_size / GIB
        swap = read("sysctl", "-n", "vm.swapusage")
        used, units = re.search(r"used =\s*([.\d]+)([KMG])", swap).groups()
        return dict(
            ts=time.time(),
            pressure=int(read("sysctl", "-n", "kern.memorystatus_vm_pressure_level")),
            swap=float(used) * {"K": 2**-20, "M": 2**-10, "G": 1}[units],
            wired=wired,
            ram=self.ram,
            wired_limit=self.limit,
            processes=processes,
            cpu=sum(rows[p][1] for p in processes),
            by_group={
                g: sum(rows[p][1] for p in processes if names[p] == g)
                for g in ("nano", "paddle", "other")
            },
        )
