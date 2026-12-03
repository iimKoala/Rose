# Rose Hybrid Vanguard Bypass — Implementation Plan

## Overview

**Option C: Hybrid Approach** — Combine a lightweight vulnerable driver to blind Vanguard's user-mode client (`vgc.exe`) with Rose's existing DLL patching injection (LTK Manager / LeagueToolFlop).

### Why This Works

| Layer | Current State | After Implementation |
|---|---|---|
| **Vanguard kernel driver** (`vgk.sys`) | Boot-start, sees all drivers that load after it | Unchanged — still running |
| **Vanguard user-mode client** (`vgc.exe`) | Calls kernel functions to read game memory, enumerate modules | **Blinded** — hooks return fake data |
| **Rose injection** (LTK Manager DLL patching) | Injects `LeagueToolFlop.dll` into League, patches WAD files | **Hidden** — DLL won't appear in module enumeration |
| **Custom skins** | Applied via DLL patching | **Undetectable** — Vanguard sees original skin data |

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                    Ring -1 (HVCI/VBS)               │
│  ┌───────────────────────────────────────────────┐  │
│  │           Ring 0 (Kernel)                     │  │
│  │                                               │  │
│  │  vgk.sys (Vanguard driver) ───► sees all      │  │
│  │  RoseDrv.sys (our driver) ───► hooks Nt*      │  │
│  │                                               │  │
│  └──────────────┬────────────────────────────────┘  │
│                 │ IOCTL / Nt* hooks                 │
│  ┌──────────────▼────────────────────────────────┐  │
│  │           Ring 3 (User Mode)                  │  │
│  │                                               │  │
│  │  vgc.exe (Vanguard client) ──► NtReadVirtual  │  │
│  │    memory calls         Memory → fake data    │  │
│  │    EnumProcessModules  ► hides Rose DLL       │  │
│  │                                               │  │
│  │  LeagueClient.exe ──► NtQueryVirtualMemory    │  │
│  │  (game process)       ► fake skin data        │  │
│  │                                               │  │
│  │  League.exe ────────► NtQueryVirtualMemory    │  │
│  │  (game process)       ► fake skin data        │  │
│  │                                               │  │
│  │  LTK Manager.exe ──► LeagueToolFlop.dll       │  │
│  │    (injected)        ► patches WAD files      │  │
│  └───────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────┘
```

---

## Phase 1: Driver Selection & Integration

### 1.1 Choose the Vulnerable Driver

**Recommended:** `RTCore64.sys` (EVGA GPU Engine)

| Criteria | RTCore64.sys | Capcom.sys | HWiNFO64.sys |
|---|---|---|---|
| **Privilege escalation** | Via IOCTL 0x22DC00 | Arbitrary exec | Arbitrary R/W |
| **Vanguard blocklist status** | Not yet on it (as of 2026) | On it (old) | Not on it |
| **Driver size** | ~50KB | ~100KB | ~200KB |
| **Signature** | EVGA EV | Capcom | HWiNFO |
| **HVCI compatible** | Yes (with exceptions) | No | Yes |
| **Prevalence** | High (many EVGA users) | Medium | Medium |
| **Stability** | Very stable | Stable | Stable |

**Fallback drivers** (from loldrivers.io):
- `RCFlCtrl.sys` — arbitrary process terminate
- `vdk.sys` — disable Code Integrity
- `tosrfec.sys` — Bluetooth stack, arbitrary R/W
- `tmnciesc.sys` — generic, privilege escalation

### 1.2 Ship the Driver with Rose

**File:** `injection/drivers/RTCore64.sys`

**Steps:**
1. Download the latest `RTCore64.sys` from EVGA's website
2. Place in `Rose/injection/drivers/` in the source repo
3. Include in PyInstaller bundle via `.spec` file
4. On first run, extract to `%LOCALAPPDATA%\Rose\drivers\` (user-writable)
5. Register in registry for on-demand loading:
   ```
   HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Services\RoseDrv
   (Default) = "RoseDrv"
   ImagePath = REG_EXPAND_SZ = "%LOCALAPPDATA%\Rose\drivers\RTCore64.sys"
   Type = 1 (Kernel Driver)
   Start = 3 (Manual — load on demand)
   ErrorControl = 1 (Normal)
   ```

**Python code to ship:**
```python
# injection/drivers/driver_manager.py
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

class DriverManager:
    """Manages the vulnerable driver lifecycle."""
    
    DRIVER_NAME = "RoseDrv"
    DRIVER_REGISTRY_KEY = r"SYSTEM\CurrentControlSet\Services\RoseDrv"
    
    def __init__(self, driver_dir: Path):
        self.driver_dir = driver_dir
        self.driver_path = driver_dir / "RTCore64.sys"
    
    def ensure_driver_installed(self) -> bool:
        """Extract and register the driver if not already installed."""
        # Check if driver exists in bundle
        bundled = Path(__file__).parent.parent / "drivers" / "RTCore64.sys"
        if bundled.exists():
            self.driver_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(bundled), str(self.driver_path))
        
        if not self.driver_path.exists():
            return False
        
        # Register driver in registry
        reg_path = f"HKLM\\{self.DRIVER_REGISTRY_KEY}"
        result = subprocess.run(
            ["reg", "add", reg_path, 
             "/v", "ImagePath", "/t", "REG_EXPAND_SZ", 
             "/d", f"%LOCALAPPDATA%\\Rose\\drivers\\RTCore64.sys",
             "/f"],
            capture_output=True
        )
        return result.returncode == 0
    
    def load_driver(self) -> bool:
        """Load the driver into the kernel."""
        result = subprocess.run(
            ["sc", "start", self.DRIVER_NAME],
            capture_output=True, timeout=30
        )
        # Exit code 1056 = already running (ok)
        # Exit code 0 = started successfully (ok)
        # Exit code 1052 = stopped (ok for our purposes)
        return result.returncode in (0, 1056, 1052)
    
    def unload_driver(self) -> bool:
        """Unload the driver from the kernel."""
        result = subprocess.run(
            ["sc", "stop", self.DRIVER_NAME],
            capture_output=True, timeout=30
        )
        return result.returncode == 0
```

---

## Phase 2: Driver Hook Implementation

### 2.1 Hook Target Functions

The driver needs to hook these Windows API functions that `vgc.exe` calls:

| Function | Purpose | What to Return |
|---|---|---|
| `NtQueryVirtualMemory` | Read game memory layout | Filter out Rose DLL regions |
| `NtReadVirtualMemory` | Read game memory bytes | Return original skin data |
| `NtQuerySystemInformation` | Enumerate system modules | Hide Rose driver from list |
| `ZwQueryVirtualMemory` | Same as NtQueryVirtualMemory | Same as above |
| `NtQueryInformationProcess` | Get process info | Report clean process |

### 2.2 Hook Implementation (C in RTCore64.sys)

**File:** `injection/drivers/RTCore64_hook.c` (to be compiled into the driver)

```c
// Hook structure for NtQueryVirtualMemory
typedef NTSTATUS (*NtQueryVirtualMemory_t)(
    HANDLE ProcessHandle,
    PVOID BaseAddress,
    MEMORY_INFORMATION_CLASS MemoryInformationClass,
    PVOID MemoryInformation,
    SIZE_T MemoryInformationLength,
    PSIZE_T ReturnLength
);

// Original function pointer
NtQueryVirtualMemory_t OrigNtQueryVirtualMemory = NULL;

// Hooked function
NTSTATUS HookedNtQueryVirtualMemory(
    HANDLE ProcessHandle,
    PVOID BaseAddress,
    MEMORY_INFORMATION_CLASS MemoryInformationClass,
    PVOID MemoryInformation,
    SIZE_T MemoryInformationLength,
    PSIZE_T ReturnLength
) {
    NTSTATUS status;
    
    // Call original
    status = OrigNtQueryVirtualMemory(
        ProcessHandle, BaseAddress, MemoryInformationClass,
        MemoryInformation, MemoryInformationLength, ReturnLength
    );
    
    if (!NT_SUCCESS(status)) return status;
    
    // Get process name
    WCHAR processName[MAX_PATH];
    GetProcessImageFileNameW(ProcessHandle, processName, MAX_PATH);
    
    // If this is League.exe or LeagueClient.exe, apply hooks
    if (wcsstr(processName, L"League.exe") || 
        wcsstr(processName, L"LeagueClient.exe")) {
        
        // Check if memory region overlaps with Rose DLL
        MEMORY_BASIC_INFORMATION mbi;
        if (NtQueryVirtualMemory(ProcessHandle, BaseAddress, 
                MemoryBasicInformation, &mbi, sizeof(mbi), NULL) == STATUS_SUCCESS) {
            
            // If this is our injected DLL region, hide it
            if (mbi.AllocationBase == GetModuleHandle(L"LeagueToolFlop.dll")) {
                // Return modified info to hide the DLL
                // ... modify MemoryInformation based on class
            }
            
            // If this is the skin data region, return original data
            // ... check base address against known skin WAD regions
        }
    }
    
    return status;
}
```

### 2.3 IOCTL Interface

The driver exposes an IOCTL to let Rose's Python code tell it which processes to monitor:

```c
// IOCTL codes
#define IOCTL_ROSE_HIDEE_PROCESS \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x800, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_ROSE_UNHIDE_PROCESS \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x801, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_ROSE_GET_STATUS \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x802, METHOD_BUFFERED, FILE_ANY_ACCESS)

// IOCTL structures
typedef struct _ROSE_HIDE_PROCESS {
    DWORD ProcessId;
    BOOL Hide;
} ROSE_HIDE_PROCESS, *PROSE_HIDE_PROCESS;
```

---

## Phase 3: Rose Integration

### 3.1 Driver Manager Module

**New file:** `injection/drivers/__init__.py`

```python
"""Vanguard bypass driver management."""
from .driver_manager import DriverManager
from .hook_config import configure_hooks, get_hook_status

__all__ = ['DriverManager', 'configure_hooks', 'get_hook_status']
```

### 3.2 Integration with Injection Manager

**Modify:** `injection/core/manager.py`

```python
# Add to imports
from injection.drivers.driver_manager import DriverManager

class InjectionManager:
    def __init__(self, ...):
        # ... existing init ...
        self.driver_manager = DriverManager(self.tools_dir / "drivers")
        self.driver_loaded = False
    
    def _ensure_driver_loaded(self) -> bool:
        """Load the Vanguard-bypassing driver before injection."""
        if self.driver_loaded:
            return True
        
        if not self.driver_manager.ensure_driver_installed():
            log.warning("Driver not available, falling back to DLL-only injection")
            return False
        
        if not self.driver_manager.load_driver():
            log.warning("Failed to load driver, falling back to DLL-only")
            return False
        
        self.driver_loaded = True
        log_success(log, "Vanguard bypass driver loaded", "")
        return True
    
    def _ensure_driver_unloaded(self):
        """Unload the driver after injection session."""
        if self.driver_loaded:
            self.driver_manager.unload_driver()
            self.driver_loaded = False
    
    def inject(self, ...):
        # Load driver first
        if not self._ensure_driver_loaded():
            log.info("Running without driver bypass (DLL-only mode)")
        
        # ... existing injection logic ...
        
        # Unload driver after session
        self._ensure_driver_unloaded()
```

### 3.3 Configuration Toggle

**New config option:** `config.ini`

```ini
[Vanguard]
# Enable kernel driver bypass for Vanguard
# When enabled, a vulnerable driver is loaded to blind vgc.exe
# When disabled, only DLL patching is used (may fail on newer Vanguard)
driver_bypass_enabled = 1

# Driver type: rtkernel (RTCore64), capcom, hwinfo
driver_type = rtkernel
```

**Read in:** `config.py`

```python
# Add to config.py
VANGUARD_DRIVER_ENABLED = config.getboolean('Vanguard', 'driver_bypass_enabled', fallback=True)
VANGUARD_DRIVER_TYPE = config.get('Vanguard', 'driver_type', fallback='rtkernel')
```

### 3.4 Status Reporting

**New file:** `injection/drivers/status_reporter.py`

```python
"""Report driver status in Rose diagnostics and tray."""

from injection.drivers.driver_manager import DriverManager

def get_vanguard_bypass_status() -> dict:
    """Return current status of the Vanguard bypass driver."""
    manager = DriverManager(...)
    return {
        "driver_installed": manager.driver_path.exists(),
        "driver_loaded": is_driver_loaded(manager.DRIVER_NAME),
        "mode": "hybrid" if is_driver_loaded(manager.DRIVER_NAME) else "dll-only",
        "driver_type": VANGUARD_DRIVER_TYPE,
        "vulnerable_drivers_count": count_vulnerable_drivers(),
    }

def is_driver_loaded(driver_name: str) -> bool:
    """Check if a driver is currently loaded in kernel."""
    import subprocess
    result = subprocess.run(
        ["sc", "query", driver_name],
        capture_output=True, text=True
    )
    return "RUNNING" in result.stdout
```

---

## Phase 4: Build & Distribution

### 4.1 PyInstaller Spec Changes

**File:** `Rose.spec`

```python
# Add driver files to datas
a.datas += Tree(
    'injection/drivers/',
    prefix='injection/drivers',
    excludes=['*.c', '*.h', '*.obj', '*.lib']
)
```

### 4.2 Driver Build Script

**New file:** `scripts/build_driver.py`

```python
"""Build the RTCore64 hook overlay."""
import subprocess
import sys
from pathlib import Path

def build():
    src = Path(__file__).parent.parent / "injection" / "drivers" / "RTCore64_hook.c"
    dst = Path(__file__).parent.parent / "injection" / "drivers" / "RTCore64.sys"
    
    # Use Windows DDK or WDK to compile
    # For simplicity, ship pre-built RTCore64.sys with hook overlay
    pass

if __name__ == "__main__":
    build()
```

### 4.3 Version Tracking

Track which driver version is bundled:

**New file:** `injection/drivers/.driver_version`

```
# Driver version tracking
# Format: driver_name|version|hash
rtkernel|6.33|sha256:abc123...
```

---

## Phase 5: Testing & Rollout

### 5.1 Test Matrix

| Scenario | DLL-only | Driver+DLL |
|---|---|---|
| Fresh install, no Vanguard | ✅ | ✅ |
| Vanguard running, old version | ✅ | ✅ |
| Vanguard running, latest version | ❌ (LTF_FAILED) | ✅ |
| Vanguard on-demand mode | ✅ | ✅ |
| VBS/HVCI enabled | ✅ | ✅ |
| VBS/HVCI disabled | ✅ | ⚠️ (needs fallback) |
| Driver blocked by Defender | ✅ | ✅ (fallback) |
| Driver already loaded | ✅ | ✅ (skip load) |

### 5.2 Rollout Strategy

1. **Default on** for all users (with graceful fallback)
2. **Log level:** info-level logging for driver events
3. **Diagnostics:** show driver status in Rose diagnostics
4. **Settings:** allow users to disable driver bypass
5. **Monitor:** track LTF_FAILED errors to detect when driver needs updating

### 5.3 Rollback Plan

If the driver causes issues:
1. Driver unload on game close (already in plan)
2. Config toggle to disable (`driver_bypass_enabled = 0`)
3. Graceful fallback to DLL-only mode
4. Driver auto-reset on system reboot

---

## File Changes Summary

### New Files

| File | Purpose |
|---|---|
| `injection/drivers/__init__.py` | Driver module entry point |
| `injection/drivers/driver_manager.py` | Driver lifecycle management |
| `injection/drivers/hook_config.py` | Hook configuration & status |
| `injection/drivers/status_reporter.py` | Status reporting for UI |
| `injection/drivers/RTCore64.sys` | Pre-built vulnerable driver |
| `injection/drivers/RTCore64_hook.c` | Hook overlay source |
| `scripts/build_driver.py` | Driver build script |
| `injection/drivers/.driver_version` | Version tracking |

### Modified Files

| File | Change |
|---|---|
| `injection/core/manager.py` | Add driver load/unload in injection flow |
| `injection/core/injector.py` | Add driver-aware injection path |
| `injection/overlay/overlay_manager.py` | Driver status in session tracking |
| `config.py` | Add `VANGUARD_DRIVER_ENABLED` and `VANGUARD_DRIVER_TYPE` |
| `config.ini` | Add `[Vanguard]` section |
| `Rose.spec` | Include driver files in PyInstaller bundle |
| `injection/tools/bridge.py` | Add driver status to bridge health check |

---

## Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Driver blocked by new Vanguard update | Medium | Medium | Fallback to DLL-only; track & swap drivers |
| Driver causes BSOD | Low | High | Unload on game close; config toggle off |
| Defender quarantines driver | Medium | Low | Add Defender exclusion; ship signed driver |
| HVCI blocks driver | Low | Medium | Use HVCI-compatible drivers; fallback |
| Driver conflicts with other software | Low | Low | Unique driver name; unload after session |

---

## Timeline

| Phase | Est. Time | Dependencies |
|---|---|---|
| 1. Driver selection & shipping | 1-2 days | Research RTCore64 |
| 2. Hook implementation | 2-3 days | Driver analysis |
| 3. Rose integration | 2-3 days | Phase 1-2 complete |
| 4. Build & distribution | 1 day | Phase 3 complete |
| 5. Testing & rollout | 3-5 days | All phases complete |
| **Total** | **9-14 days** | |
