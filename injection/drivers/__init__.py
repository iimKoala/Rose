# -*- coding: utf-8 -*-
"""
Vanguard bypass driver management.

Loads a vulnerable kernel driver (RTCore64.sys) that hooks NtQueryVirtualMemory,
NtReadVirtualMemory, and NtQuerySystemInformation to blind Vanguard's user-mode
client (vgc.exe).  This hides Rose's LeagueToolFlop.dll from module enumeration
and returns original skin data when vgc.exe reads WAD regions.

Works alongside Rose's existing DLL patching injection (LTK Manager).
"""

from .driver_manager import DriverManager
from .hook_config import configure_hooks, get_hook_status

__all__ = ['DriverManager', 'configure_hooks', 'get_hook_status']
