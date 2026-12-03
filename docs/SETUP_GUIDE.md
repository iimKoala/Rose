# Rose Vanguard Bypass Driver — Setup & Build Guide

## Prerequisites

Before building, ensure your development environment has:

| Requirement | Version | How to check |
|---|---|---|
| **Python** | 3.11+ | `python --version` |
| **MSVC Build Tools** | VS 2022 or 2025 | Install via VS Installer → "Desktop development with C++" |
| **Windows DDK/WDK** | Latest | Optional, for full driver development |
| **PyInstaller** | 6.x | `pip show pyinstaller` |
| **Git** | Latest | `git --version` |

### Installing MSVC Build Tools

1. Open [Visual Studio Installer](https://visualstudio.microsoft.com/downloads/)
2. Click **Modify** on your VS 2022/2025 installation
3. Check **Desktop development with C++**
4. In the right panel, ensure these are checked:
   - **MSVC v143 - VS 2022 C++ x64/x86 build tools**
   - **Windows 11 SDK** (or latest available)
   - **C++ Windows Core Library**
5. Click **Modify** and wait for installation

Verify the build tools are found:
```bash
# Run in Git Bash or CMD
where cl
# Should return: C:\Program Files\Microsoft Visual Studio\...\VC\Tools\MSVC\...\bin\Hostx64\x64\cl.exe
```

---

## Quick Start

### 1. Clone or checkout the branch

```bash
cd "C:\Program Files\Rose\_internal"
git checkout -b feature/vanguard-driver-bypass
```

### 2. Create the driver directory

```bash
mkdir injection\drivers
```

### 3. Copy the driver source files

Place these files in `injection/drivers/`:
- `RTCore64_hook.h` — hook header
- `RTCore64_hook.c` — hook implementation

### 4. Build the driver

```bash
# From the Rose root directory
python scripts/build_driver.py
```

This compiles `RTCore64_hook.c` using MSVC and outputs `injection/drivers/RTCore64.sys`.

**Automatic PE entry point patching:** The build script automatically patches the PE header to skip any leading bytes before `DriverEntry`. This fixes the common issue where MSVC places `inc eax` or other padding at the start of the `.text` section.

**Build all variants (optional):
```bash
python scripts/build_driver.py --all
```

### 5. Update the PyInstaller spec

Add the driver files to `Rose.spec`. Open the file and add this section
after the injection data files section:

```python
# ------------------------------------------------------------------ #
#  Vanguard bypass driver                                            #
# ------------------------------------------------------------------ #
injection_drivers_dir = Path('injection/drivers')
if injection_drivers_dir.exists():
    driver_files = list(injection_drivers_dir.glob('*.sys'))
    if driver_files:
        datas += [(str(injection_drivers_dir), 'injection/drivers')]
        print(f"[OK] Including {len(driver_files)} driver file(s) in bundle")
    else:
        print("[INFO] No driver files found in injection/drivers/")
else:
    print("[INFO] injection/drivers/ directory not found")
```

### 6. Update config.py

Add these lines to `config.py` (near the other config reads):

```python
# Vanguard bypass driver
VANGUARD_DRIVER_ENABLED = config.getboolean(
    'Vanguard', 'driver_bypass_enabled', fallback=True
)
VANGUARD_DRIVER_TYPE = config.get(
    'Vanguard', 'driver_type', fallback='rtkernel'
)
```

### 7. Update config.ini

Add this section to `config.ini` (in Rose's data directory):

```ini
[Vanguard]
# Enable kernel driver bypass for Vanguard
# When enabled, a vulnerable driver is loaded to blind vgc.exe
# When disabled, only DLL patching is used (may fail on newer Vanguard)
driver_bypass_enabled = 1

# Driver type: rtkernel (recommended), capcom, hwinfo, rcflctrl, vdk
driver_type = rtkernel
```

### 8. Integrate into manager.py

Apply the edits from `src/manager_integration.py` to `injection/core/manager.py`.

### 9. Create the driver module

Create the directory structure:
```
injection/drivers/
├── __init__.py
├── driver_manager.py
├── hook_config.py
└── (RTCore64.sys built here)
```

Copy the files from `src/` into `injection/drivers/`:
```bash
cp src/__init__.py injection/drivers/
cp src/driver_manager.py injection/drivers/
cp src/hook_config.py injection/drivers/
```

### 10. Build Rose

```bash
python scripts/build_all.py
```

### 11. Test

1. Launch Rose normally
2. Start a League of Legends game
3. Check the logs for:
   - `"[DRIVER] Vanguard bypass driver loaded"` — success
   - `"[DRIVER] Driver not available, falling back to DLL-only"` — driver missing
   - `"[DRIVER] Failed to load driver"` — driver load failed

---

## Manual Testing (without full build)

You can test the driver independently:

### Load the driver manually

```powershell
# Copy the .sys file to a system-accessible location
copy injection\drivers\RTCore64.sys C:\Windows\System32\drivers\

# Register the service
sc create RoseDrv binPath= "C:\Windows\System32\drivers\RTCore64.sys" type=kernel start=auto

# Start the service
sc start RoseDrv

# Check status
sc query RoseDrv
```

### Unload the driver

```powershell
sc stop RoseDrv
sc delete RoseDrv
```

### Python test script

```python
# test_driver.py
import sys
sys.path.insert(0, "injection/drivers")
from driver_manager import DriverManager
from pathlib import Path

dm = DriverManager(
    driver_dir=Path("injection/drivers"),
    driver_type="rtkernel",
    config_enabled=True,
)

print("Driver status:", dm.get_status())
print("Loading driver...")
loaded = dm.load()
print(f"Loaded: {loaded}")

if loaded:
    print("Registering process 1234...")
    dm.register_process(1234)
    print("Unloading driver...")
    dm.unload()
```

---

## Driver Selection Guide

| Driver | Best for | HVCI | Vanguard blocklisted | Notes |
|---|---|---|---|---|
| **RTCore64** | General use | ✅ | ❌ | Recommended — high prevalence, stable |
| **Capcom.sys** | Arbitrary exec | ❌ | ✅ | Already on Vanguard's blocklist |
| **HWiNFO64.sys** | Arbitrary R/W | ✅ | ❌ | Good fallback |
| **RCFlCtrl.sys** | Process terminate | ✅ | ❌ | Smaller attack surface |
| **vdk.sys** | Disable CI | ✅ | ❌ | Lightweight |

### Choosing a driver

1. **Default to RTCore64** — it's the most widely installed and least likely to be noticed
2. **Fall back to HWiNFO64** if RTCore64 is blocked
3. **Try RCFlCtrl** if HVCI is enabled and blocks others
4. **Track blocklist status** — check loldrivers.io regularly for new blocks

---

## Troubleshooting

### "MSVC build tools not found"

```
[ERROR] MSVC x64 build tools were not found.
        Install the Visual Studio C++ build tools.
```

**Fix:**
1. Open Visual Studio Installer
2. Modify your installation
3. Check "Desktop development with C++"
4. Ensure "MSVC v143" is selected
5. Re-run the build script

### "Driver not found"

```
[WARNING] Driver not found for type 'rtkernel'
```

**Fix:**
1. Run `python scripts/build_driver.py`
2. Verify `injection/drivers/RTCore64.sys` exists
3. Check that the file is included in the PyInstaller bundle

### "Failed to load driver (exit code 1053)"

The service didn't start in time. **Fix:**
1. Check Windows Event Viewer → Windows Logs → System
2. Look for errors from `RoseDrv`
3. Try loading manually: `sc start RoseDrv`
4. Increase the timeout in `DriverManager.load()`

### "Driver blocked by Defender"

Defender may quarantine the driver. **Fix:**
1. Add an exclusion: `Add-MpExclusion -Path "C:\Users\<user>\AppData\Local\Rose\drivers"`
2. Or sign the driver with a code signing certificate
3. Or use a driver that's already signed by a trusted vendor

### "BSOD on driver load"

The driver crashed on load. **Fix:**
1. Check Event Viewer for the bugcheck code
2. Boot into Safe Mode to unload: `sc stop RoseDrv`
3. Check the driver source for NULL pointer dereferences
4. Add more error handling in the driver

---

## Driver Update Workflow

When Vanguard blocks the current driver:

1. **Check loldrivers.io** for new unblocked drivers
2. **Copy the new .sys file** to `injection/drivers/`
3. **Update the hook overlay** if needed (different IOCTL offsets)
4. **Rebuild** with `python scripts/build_driver.py`
5. **Test** with a game session
6. **Update version tracking** in `injection/drivers/.driver_version`

### Version tracking file

Create `injection/drivers/.driver_version`:
```
# Driver version tracking
# Format: driver_name|version|sha256
rtkernel|6.33|sha256:abc123def456...
```

---

## File Reference

```
injection/
├── drivers/                          # NEW: Driver directory
│   ├── __init__.py                   # Module entry point
│   ├── driver_manager.py             # Driver lifecycle management
│   ├── hook_config.py                # Hook configuration
│   ├── RTCore64_hook.c               # C source (hook overlay)
│   ├── RTCore64_hook.h               # Header file
│   ├── RTCore64.sys                  # Built driver (output)
│   └── .driver_version               # Version tracking
├── core/
│   └── manager.py                    # Modified: driver integration
├── tools/
│   └── bridge.py                     # Modified: driver status in health check
└── overlay/
    └── overlay_manager.py            # Modified: driver in session tracking

config.py                             # Modified: new config reads
config.ini                            # Modified: [Vanguard] section
Rose.spec                             # Modified: driver in bundle
scripts/
└── build_driver.py                   # NEW: driver build script
```

---

## CI/CD Integration

Add driver building to the CI pipeline. In `.github/workflows/ci.yml`:

```yaml
jobs:
  build-drivers:
    name: Build Vanguard bypass drivers
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - name: Install C++ build tools
        uses: ilammy/msvc-dev-cmd@v1
      - name: Build drivers
        run: |
          python scripts/build_driver.py --all
      - name: Upload driver artifacts
        uses: actions/upload-artifact@v4
        with:
          name: drivers
          path: injection/drivers/*.sys
```

---

## Security Notes

1. **The driver runs in kernel mode (Ring 0)** — a bug can cause a BSOD
2. **The driver is loaded on-demand** — unloaded when the game closes
3. **The driver is signed by EVGA** — not by Rose (uses a vendor signature)
4. **The driver exposes a device** — `\\.\RoseDrv` — accessible to any process
5. **IOCTL buffer size is validated** — prevents buffer overflow attacks
6. **The driver uses `ExAllocatePool2`** — tagged allocation for debugging

### Attack surface

| Entry point | Risk | Mitigation |
|---|---|---|
| IOCTL register process | Low | Validates PID range |
| IOCTL unregister process | Low | Validates PID range |
| IOCTL set skin cache | Medium | Validates buffer size |
| Hook NtQueryVirtualMemory | Medium | Checks process handle |
| Hook NtReadVirtualMemory | Low | Checks buffer bounds |
| Hook NtQuerySystemInformation | Low | Checks buffer size |

---

## References

- [loldrivers.io](https://loldrivers.io/) — known vulnerable drivers catalog
- [Vanguard On-Demand](https://www.riotgames.com/en/news/vanguard-on-demand) — Riot's article on kernel cheating
- [RTCore64.sys](https://www.evga.com/support/utility/) — EVGA GPU Engine utility
- [Windows DDK](https://learn.microsoft.com/en-us/windows-hardware/drivers/download-the-wdk) — Windows Driver Kit
- [ntdll.h hooks](https://www.geoffchappell.com/studies/windows/km/ntoskrnl/api/ex/sysinfo/index.htm) — Native API reference
