"""Bound optional OCR work in the disposable PDF process, never in the API."""

from __future__ import annotations

import os
import sys


def _scan_mask(allowed: int) -> int:
    # Use only CPUs already assigned to this process. Leave small machines to the
    # scheduler. Two simultaneous scans can share the same pair on larger hosts.
    count = allowed.bit_count()
    if count < 4:
        return allowed
    high = 1 << (allowed.bit_length() - 1)
    if count < 8:
        return high
    # Adjacent logical CPUs often share a physical core. Keep the same
    # two-CPU budget, but give the scheduler a second place to run when a
    # concurrent local model occupies that core. Respect sparse job masks.
    rest = allowed
    for _ in range(count // 2):
        rest ^= 1 << (rest.bit_length() - 1)
    return high | (1 << (rest.bit_length() - 1))


def _windows_background() -> None:
    import ctypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    process = kernel.GetCurrentProcess()
    # Keep normal memory limits. PROCESS_MODE_BACKGROUND_BEGIN trims a worker's
    # working set to 32 MiB on the target Windows build, paging out the models.
    mask = ctypes.c_size_t
    kernel.GetProcessAffinityMask.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(mask),
        ctypes.POINTER(mask),
    ]
    kernel.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, mask]
    allowed, system = mask(), mask()
    if kernel.GetProcessAffinityMask(process, ctypes.byref(allowed), ctypes.byref(system)):
        limited = _scan_mask(allowed.value)
        if limited != allowed.value:
            kernel.SetProcessAffinityMask(process, limited)

    # Windows 11 EcoQoS. Older releases may ignore the request or omit the API.
    class PowerThrottling(ctypes.Structure):
        _fields_ = [
            ("Version", ctypes.c_ulong),
            ("ControlMask", ctypes.c_ulong),
            ("StateMask", ctypes.c_ulong),
        ]

    process_power_throttling = 4
    execution_speed = 1
    state = PowerThrottling(1, execution_speed, execution_speed)
    kernel.SetProcessInformation.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_ulong,
    ]
    kernel.SetProcessInformation(
        process, process_power_throttling, ctypes.byref(state), ctypes.sizeof(state)
    )


def limit_threads() -> None:
    os.environ.update(
        OMP_THREAD_LIMIT="1",
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OMP_WAIT_POLICY="PASSIVE",
        KMP_BLOCKTIME="0",
    )


def configure_scan_process() -> None:
    """Run once in the dedicated worker before launching the first Tesseract."""
    limit_threads()
    if sys.platform == "win32":
        try:
            _windows_background()
        except (OSError, AttributeError):
            # Affinity is advisory. Restricted jobs still have the thread limits.
            pass
