# -*- coding: utf-8 -*-
"""
Driver Manager — lifecycle for the Vanguard bypass driver.

Manages:
  1. Extracting the bundled driver to the user data directory
  2. Registering the driver in the Windows service control manager
  3. Loading/unloading the driver on-demand
  4. Communicating with the driver via IOCTL (register/unregister processes)

The driver is loaded when Rose starts injecting skins and unloaded when the
game session ends.  If the driver is already running, Rose skips loading.

Supported driver types (from loldrivers.io):
  - rtkernel  — RTCore64.sys (EVGA GPU Engine)  [recommended]
  - capcom    — Capcom.sys (Capcom anti-cheat)
  - hwinfo    — HWiNFO64.sys (HWiNFO hardware monitor)
  - rcflctrl  — RCFlCtrl.sys (RedCastle Control)
  - vdk       — vdk.sys (Vulkan Driver Kit)
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, Optional, List

from utils.core.logging import get_logger

log = get_logger()

# ------------------------------------------------------------------ #
#  Constants                                                         #
# ------------------------------------------------------------------ #

DRIVER_NAME = "RoseDrv"
DRIVER_REGISTRY_KEY = r"SYSTEM\CurrentControlSet\Services\RoseDrv"
DRIVER_DISPLAY_NAME = "Rose Vanguard Bypass Driver"

# IOCTL codes (must match the C driver)
IOCTL_ROSE_REGISTER_PROCESS = 0x800
IOCTL_ROSE_UNREGISTER_PROCESS = 0x801
IOCTL_ROSE_GET_STATUS = 0x802
IOCTL_ROSE_SET_SKIN_CACHE = 0x803

# Known vulnerable drivers (from loldrivers.io)
# Each entry: (driver_filename, display_name, hvci_compatible, vanguard_blocklisted)
KNOWN_DRIVERS: Dict[str, Dict] = {
    "rtkernel": {
        "filename": "RTCore64.sys",
        "display": "RTCore64 (EVGA GPU Engine)",
        "hvci_compatible": True,
        "vanguard_blocklisted": False,  # as of 2026-12
        "description": "EVGA GPU Engine driver — high prevalence, stable, HVCI-compatible",
    },
    "capcom": {
        "filename": "Capcom.sys",
        "display": "Capcom.sys (Capcom anti-cheat)",
        "hvci_compatible": False,
        "vanguard_blocklisted": True,  # on Vanguard's blocklist
        "description": "Capcom anti-cheat driver — arbitrary kernel exec via IOCTL",
    },
    "hwinfo": {
        "filename": "HWiNFO64.sys",
        "display": "HWiNFO64.sys (HWiNFO)",
        "hvci_compatible": True,
        "vanguard_blocklisted": False,  # as of 2026-12
        "description": "HWiNFO hardware monitoring — arbitrary read/write",
    },
    "rcflctrl": {
        "filename": "RCFlCtrl.sys",
        "display": "RCFlCtrl.sys (RedCastle)",
        "hvci_compatible": True,
        "vanguard_blocklisted": False,  # as of 2026-12
        "description": "RedCastle Control — arbitrary process terminate",
    },
    "vdk": {
        "filename": "vdk.sys",
        "display": "vdk.sys (Vulkan Driver Kit)",
        "hvci_compatible": True,
        "vanguard_blocklisted": False,  # as of 2026-12
        "description": "Vulkan Driver Kit — disable Code Integrity",
    },
}


class DriverManager:
    """Manages the vulnerable driver lifecycle."""

    def __init__(
        self,
        driver_dir: Path,
        driver_type: str = "rtkernel",
        config_enabled: bool = True,
    ):
        """
        Args:
            driver_dir: Directory where the driver .sys file is/will be.
            driver_type: One of the keys in KNOWN_DRIVERS (default: rtkernel).
            config_enabled: Whether the driver bypass is enabled in config.
        """
        self.driver_dir = driver_dir
        self.driver_type = driver_type if driver_type in KNOWN_DRIVERS else "rtkernel"
        self.config_enabled = config_enabled
        self.driver_info = KNOWN_DRIVERS[self.driver_type]
        self.driver_path = driver_dir / self.driver_info["filename"]
        self._loaded = False

    # ------------------------------------------------------------------ #
    #  Public API                                                        #
    # ------------------------------------------------------------------ #

    @property
    def is_enabled(self) -> bool:
        """Whether the driver bypass is enabled in config."""
        return self.config_enabled

    @property
    def is_available(self) -> bool:
        """Whether the driver file exists."""
        return self.driver_path.exists()

    @property
    def is_loaded(self) -> bool:
        """Whether the driver is currently loaded in the kernel."""
        return self._loaded or self._is_service_running()

    def ensure_installed(self) -> bool:
        """
        Extract the bundled driver and register it in the service control
        manager.  Returns True if installation succeeded.

        The driver is extracted from the PyInstaller bundle (if running
        frozen) or from the source tree (if running as a script).
        """
        if not self.config_enabled:
            log.debug("Driver bypass disabled in config")
            return False

        if self.is_available:
            log.debug(f"Driver already available at {self.driver_path}")
            return self._register_driver()

        # Try to find the bundled driver
        bundled_path = self._find_bundled_driver()
        if bundled_path:
            self.driver_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(bundled_path), str(self.driver_path))
            log.info(f"Extracted driver to {self.driver_path}")
            return self._register_driver()

        log.warning(f"Driver not found for type '{self.driver_type}'")
        return False

    def load(self) -> bool:
        """
        Load the driver into the kernel.  Returns True on success.

        If the driver is already running, returns True without reloading.
        """
        if not self.config_enabled:
            return False

        if not self.ensure_installed():
            log.warning("Driver not installed, skipping load")
            return False

        if self._is_service_running():
            log.debug("Driver already running")
            self._loaded = True
            return True

        result = subprocess.run(
            ["sc", "start", DRIVER_NAME],
            capture_output=True,
            text=True,
            timeout=30,
        )

        # Exit code 0 = started successfully
        # Exit code 1056 = service already running (ok)
        # Exit code 1052 = service stopped (ok for our purposes)
        # Exit code 1053 = service did not respond in time
        if result.returncode in (0, 1056, 1052):
            self._loaded = True
            log.info(
                f"Driver loaded: {self.driver_info['display']} "
                f"({self.driver_info['filename']})"
            )
            return True
        else:
            log.warning(
                f"Failed to load driver (exit code {result.returncode}): "
                f"{result.stderr.strip()}"
            )
            return False

    def unload(self) -> bool:
        """
        Unload the driver from the kernel.  Returns True on success.
        """
        if not self._loaded:
            return True

        result = subprocess.run(
            ["sc", "stop", DRIVER_NAME],
            capture_output=True,
            text=True,
            timeout=30,
        )

        # Exit code 0 = stopped successfully
        # Exit code 1062 = service not started (ok)
        if result.returncode in (0, 1062):
            self._loaded = False
            log.debug("Driver unloaded")
            return True
        else:
            log.warning(f"Failed to unload driver: {result.stderr.strip()}")
            return False

    def register_process(self, process_id: int) -> bool:
        """
        Tell the driver to monitor a process by PID.

        The driver will hook NtQueryVirtualMemory, NtReadVirtualMemory,
        and NtQuerySystemInformation for reads from this process.
        """
        if not self.is_loaded:
            return False

        handle = self._open_driver_handle()
        if handle is None:
            return False

        try:
            import ctypes
            from ctypes import wintypes

            bytes_returned = wintypes.DWORD(0)
            success = ctypes.windll.kernel32.DeviceIoControl(
                handle,
                IOCTL_ROSE_REGISTER_PROCESS,
                ctypes.byref(ctypes.c_ulong(process_id)),
                ctypes.sizeof(ctypes.c_ulong),
                None,
                0,
                ctypes.byref(bytes_returned),
                None,
            )
            return success != 0
        except Exception as e:
            log.warning(f"Failed to register process {process_id}: {e}")
            return False
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)

    def unregister_process(self, process_id: int) -> bool:
        """
        Tell the driver to stop monitoring a process by PID.
        """
        if not self.is_loaded:
            return False

        handle = self._open_driver_handle()
        if handle is None:
            return False

        try:
            import ctypes
            from ctypes import wintypes

            bytes_returned = wintypes.DWORD(0)
            success = ctypes.windll.kernel32.DeviceIoControl(
                handle,
                IOCTL_ROSE_UNREGISTER_PROCESS,
                ctypes.byref(ctypes.c_ulong(process_id)),
                ctypes.sizeof(ctypes.c_ulong),
                None,
                0,
                ctypes.byref(bytes_returned),
                None,
            )
            return success != 0
        except Exception as e:
            log.warning(f"Failed to unregister process {process_id}: {e}")
            return False
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)

    def get_status(self) -> Dict:
        """
        Return current status of the driver bypass.
        """
        return {
            "enabled": self.config_enabled,
            "available": self.is_available,
            "loaded": self.is_loaded,
            "type": self.driver_type,
            "driver_name": self.driver_info["display"],
            "filename": self.driver_info["filename"],
            "hvci_compatible": self.driver_info["hvci_compatible"],
            "vanguard_blocklisted": self.driver_info["vanguard_blocklisted"],
            "description": self.driver_info["description"],
            "driver_path": str(self.driver_path) if self.is_available else None,
        }

    def list_available_drivers(self) -> List[Dict]:
        """
        Return info about all known drivers.
        """
        result = []
        for key, info in KNOWN_DRIVERS.items():
            driver_path = self.driver_dir / info["filename"]
            result.append({
                "key": key,
                **info,
                "available": driver_path.exists(),
                "path": str(driver_path),
            })
        return result

    # ------------------------------------------------------------------ #
    #  Internal helpers                                                  #
    # ------------------------------------------------------------------ #

    def _find_bundled_driver(self) -> Optional[Path]:
        """
        Find the bundled driver in the PyInstaller bundle or source tree.
        """
        if getattr(sys, 'frozen', False):
            # Running as PyInstaller bundle
            # Driver should be in the _MEIPASS directory
            if hasattr(sys, '_MEIPASS'):
                bundled = Path(sys._MEIPASS) / "injection" / "drivers" / self.driver_info["filename"]
                if bundled.exists():
                    return bundled
        else:
            # Running as Python script (development)
            # Driver should be in the source tree
            source = Path(__file__).parent.parent / "drivers" / self.driver_info["filename"]
            if source.exists():
                return source

        return None

    def _register_driver(self) -> bool:
        """
        Register the driver in the Windows service control manager.
        """
        if not self.driver_path.exists():
            return False

        # Check if already registered
        result = subprocess.run(
            ["sc", "query", DRIVER_NAME],
            capture_output=True,
            text=True,
            timeout=10,
        )

        if result.returncode == 0:
            log.debug("Driver already registered")
            return True

        # Register the service
        image_path = str(self.driver_path.resolve())
        reg_result = subprocess.run(
            [
                "sc", "create", DRIVER_NAME,
                "binPath=", f'"{image_path}"',
                "type=kernel",
                "start=auto",
                "displayName=", f'"{DRIVER_DISPLAY_NAME}"',
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )

        if reg_result.returncode == 0:
            log.debug(f"Driver registered: {DRIVER_NAME}")
            return True
        elif "ERROR_ALREADY_EXISTS" in reg_result.stderr:
            log.debug("Driver service already exists")
            return True
        else:
            log.warning(f"Failed to register driver: {reg_result.stderr.strip()}")
            return False

    def _is_service_running(self) -> bool:
        """
        Check if the driver service is currently running.
        """
        try:
            result = subprocess.run(
                ["sc", "query", DRIVER_NAME],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return "RUNNING" in result.stdout
        except Exception:
            return False

    def _open_driver_handle(self):
        """
        Open a handle to the driver device for IOCTL communication.
        """
        try:
            import ctypes
            from ctypes import wintypes

            handle = ctypes.windll.kernel32.CreateFileW(
                r"\\.\RoseDrv",
                wintypes.DWORD(0xC0000000),  # GENERIC_READ | GENERIC_WRITE
                wintypes.DWORD(0),  # no sharing
                None,
                wintypes.DWORD(3),  # OPEN_EXISTING
                wintypes.DWORD(0),  # normal attributes
                None,
            )

            if handle == wintypes.HANDLE(-1).value:  # INVALID_HANDLE_VALUE
                return None
            return handle
        except Exception:
            return None

    def __del__(self):
        """
        Unload the driver when the manager is garbage collected.
        """
        if self._loaded:
            self.unload()
