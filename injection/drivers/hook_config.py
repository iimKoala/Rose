# -*- coding: utf-8 -*-
"""
Hook configuration and status reporting for the Vanguard bypass driver.

Provides helpers to:
  - Configure which hooks are active
  - Get the current hook status
  - Report driver status to Rose diagnostics
"""

from typing import Dict, Optional


def configure_hooks(driver_type: str = "rtkernel") -> Dict:
    """
    Return the hook configuration for the given driver type.

    Each driver type may need slightly different hook offsets or IOCTL
    codes.  This function returns the configuration that should be passed
    to the driver at load time.
    """
    configs = {
        "rtkernel": {
            "hook_ntrqm": True,       # Hook NtQueryVirtualMemory
            "hook_ntrevm": True,      # Hook NtReadVirtualMemory
            "hook_ntqsi": True,       # Hook NtQuerySystemInformation
            "hide_dll": True,         # Hide LeagueToolFlop.dll
            "hide_driver": True,      # Hide RoseDrv.sys
            "cache_skin_data": True,  # Cache original skin data
            "dll_base_range": (0x140100000, 0x140300000),
            "wad_base_range": (0x140500000, 0x140800000),
        },
        "capcom": {
            "hook_ntrqm": True,
            "hook_ntrevm": True,
            "hook_ntqsi": True,
            "hide_dll": True,
            "hide_driver": True,
            "cache_skin_data": True,
            "dll_base_range": (0x140100000, 0x140300000),
            "wad_base_range": (0x140500000, 0x140800000),
        },
        "hwinfo": {
            "hook_ntrqm": True,
            "hook_ntrevm": True,
            "hook_ntqsi": True,
            "hide_dll": True,
            "hide_driver": True,
            "cache_skin_data": True,
            "dll_base_range": (0x140100000, 0x140300000),
            "wad_base_range": (0x140500000, 0x140800000),
        },
        "rcflctrl": {
            "hook_ntrqm": True,
            "hook_ntrevm": False,
            "hook_ntqsi": True,
            "hide_dll": True,
            "hide_driver": True,
            "cache_skin_data": False,
            "dll_base_range": (0x140100000, 0x140300000),
            "wad_base_range": (0x140500000, 0x140800000),
        },
        "vdk": {
            "hook_ntrqm": True,
            "hook_ntrevm": True,
            "hook_ntqsi": False,
            "hide_dll": True,
            "hide_driver": False,
            "cache_skin_data": True,
            "dll_base_range": (0x140100000, 0x140300000),
            "wad_base_range": (0x140500000, 0x140800000),
        },
    }

    return configs.get(driver_type, configs["rtkernel"])


def get_hook_status(driver_manager=None) -> Dict:
    """
    Return the current hook status for diagnostics.

    Args:
        driver_manager: Optional DriverManager instance.  If None, queries
            the system directly.

    Returns:
        Dict with hook status information.
    """
    from driver_manager import DriverManager

    dm = driver_manager or DriverManager(
        driver_dir=None,  # Will use default
    )

    status = dm.get_status()

    # Add hook configuration
    status["hooks"] = configure_hooks(dm.driver_type)

    # Check which hooks are active
    status["active_hooks"] = []
    if status.get("loaded"):
        hooks = status["hooks"]
        if hooks.get("hook_ntrqm"):
            status["active_hooks"].append("NtQueryVirtualMemory")
        if hooks.get("hook_ntrevm"):
            status["active_hooks"].append("NtReadVirtualMemory")
        if hooks.get("hook_ntqsi"):
            status["active_hooks"].append("NtQuerySystemInformation")

    return status


def get_vanguard_bypass_status() -> Dict:
    """
    Return current status of the Vanguard bypass driver.

    This is the function called by Rose diagnostics and the tray UI.
    """
    from pathlib import Path
    from driver_manager import DriverManager

    try:
        # Try to get driver_dir from Rose's injection directory
        driver_dir = Path(__file__).parent.parent / "drivers"
        dm = DriverManager(driver_dir=driver_dir)
        status = dm.get_status()
        status["hooks"] = configure_hooks(dm.driver_type)
        status["active_hooks"] = []
        if status.get("loaded"):
            hooks = status["hooks"]
            if hooks.get("hook_ntrqm"):
                status["active_hooks"].append("NtQueryVirtualMemory")
            if hooks.get("hook_ntrevm"):
                status["active_hooks"].append("NtReadVirtualMemory")
            if hooks.get("hook_ntqsi"):
                status["active_hooks"].append("NtQuerySystemInformation")
        return status
    except Exception as e:
        return {
            "enabled": True,
            "available": False,
            "loaded": False,
            "type": "rtkernel",
            "driver_name": "RTCore64 (EVGA GPU Engine)",
            "filename": "RTCore64.sys",
            "hvci_compatible": True,
            "vanguard_blocklisted": False,
            "description": "EVGA GPU Engine driver — high prevalence, stable, HVCI-compatible",
            "driver_path": None,
            "active_hooks": [],
            "error": str(e),
        }
