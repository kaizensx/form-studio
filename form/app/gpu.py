"""Whether Qt draws this window on the CPU: no GPU (a VM, a server, a remote session, a CI runner) or a software
renderer asked for. Read before the window exists (the animation driver is chosen then), so it looks at the system,
not at Qt. Unknown is a GPU: nothing changes for a machine that has one.

One case the system cannot tell: a GPU is installed, but Qt's renderer did not get it and fell back to the CPU (WARP
on Windows: a driver Direct3D refuses, a blocked GPU, some remote sessions). The window reports that once it has drawn
(`note_device`: the device Qt's renderer got); it is remembered for this set of display adapters, and the next start
treats the machine as drawn on the CPU (FORM_CPU_DRAWN=1). New adapters or drivers: it is asked again."""
from __future__ import annotations

import glob
import os
import sys

# Windows' display adapters that draw on the CPU: Direct3D then runs on WARP, Microsoft's software rasteriser
SOFTWARE_ADAPTERS = ("microsoft basic display adapter", "microsoft basic render driver", "microsoft remote display adapter",
                     "microsoft hyper-v video")         # a Hyper-V VM without a GPU passed through: no 3D, Direct3D on WARP
DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


def display_adapters_windows() -> list[str]:
    """The DriverDesc of every display adapter Windows has installed (empty when it cannot be read)."""
    out = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, DISPLAY_CLASS) as cls:
            for i in range(64):
                try:
                    sub = winreg.EnumKey(cls, i)
                except OSError:
                    break
                if not sub.isdigit():                  # "Properties" and the like
                    continue
                try:
                    with winreg.OpenKey(cls, sub) as k:
                        out.append(str(winreg.QueryValueEx(k, "DriverDesc")[0]))
                except OSError:
                    continue
    except Exception:                                  # noqa: BLE001 - unknown: treated as a GPU
        return []
    return out


def asked_for_software(env) -> bool:
    return env.get("QT_QUICK_BACKEND", "").lower() == "software" or env.get("QSG_RHI_PREFER_SOFTWARE_RENDERER") == "1" \
        or env.get("QT_OPENGL", "").lower() == "software" or env.get("FORM_CPU_DRAWN") == "1"


FALLBACK_KEY = "gpu/cpuFallback"        # the settings key: the adapters Qt's renderer fell back to the CPU on


def adapters_key(adapters) -> str:
    """This machine's display adapters as one string (what a remembered fallback belongs to)."""
    return "|".join(sorted(a.strip().lower() for a in adapters if a and a.strip()))


def remembered_fallback(settings, adapters) -> bool:
    """Qt's renderer fell back to the CPU on these same adapters last time."""
    key = adapters_key(adapters)
    try:
        return bool(key) and str(settings.value(FALLBACK_KEY, "") or "") == key
    except Exception:                                  # noqa: BLE001 - a settings store that cannot be read: unknown
        return False


def note_device(cpu: bool, settings, adapters) -> None:
    """What the window's renderer got: remember a fallback to the CPU for these adapters, forget it once a GPU draws."""
    key = adapters_key(adapters)
    try:
        if cpu and key:
            settings.setValue(FALLBACK_KEY, key)
        elif not cpu and settings.contains(FALLBACK_KEY):
            settings.remove(FALLBACK_KEY)
    except Exception:                                  # noqa: BLE001
        pass


def window_cpu_drawn(win) -> bool | None:
    """The device Qt's renderer got for this window: True on a CPU device (WARP, llvmpipe), False on a GPU, None when
    it cannot say (no RHI yet, the software backend has none: that one is asked for, and seen before)."""
    try:
        from PySide6.QtGui import QRhiDriverInfo
        rhi = win.rhi()
        if rhi is None:
            return None
        return rhi.driverInfo().deviceType == QRhiDriverInfo.DeviceType.CpuDevice
    except Exception:                                  # noqa: BLE001
        return None


def software_rendering_windows(env, adapters=None) -> bool:
    """Windows: software asked for, or every display adapter installed is one of Windows' own software ones."""
    if asked_for_software(env):
        return True
    names = [a.strip().lower() for a in (display_adapters_windows() if adapters is None else adapters) if a and a.strip()]
    return bool(names) and all(n in SOFTWARE_ADAPTERS for n in names)


def software_rendering_linux(env, dri=None) -> bool:
    """Linux: software asked for (Mesa's LIBGL_ALWAYS_SOFTWARE, GALLIUM_DRIVER=llvmpipe or softpipe), or no DRI
    device at all (a container or a server: Mesa falls back to llvmpipe)."""
    if asked_for_software(env) or env.get("LIBGL_ALWAYS_SOFTWARE") in ("1", "true") \
            or env.get("GALLIUM_DRIVER", "").lower() in ("llvmpipe", "softpipe", "swr"):
        return True
    devs = glob.glob("/dev/dri/card*") + glob.glob("/dev/dri/renderD*") if dri is None else dri
    return not devs


def software_rendering(env=None, platform: str | None = None) -> bool:
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        return software_rendering_windows(env)
    if platform.startswith("linux"):
        return software_rendering_linux(env)
    return asked_for_software(env)                     # a Mac always has its GPU
