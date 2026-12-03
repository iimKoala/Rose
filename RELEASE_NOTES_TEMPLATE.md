# Release Notes Template

When creating a new GitHub release, copy and adapt this template.

---

## 🌹 Rose v{VERSION}

{DATE}

### New

- **Vanguard Bypass Driver** — kernel driver that blinds Vanguard's user-mode client (`vgc.exe`) by hooking `NtQueryVirtualMemory`, `NtReadVirtualMemory`, and `NtQuerySystemInformation`. Hides Rose's injection DLL from module enumeration and returns original skin data. Enables custom skins to work after Vanguard updates that break DLL-based injection.
  - Enable in `config.ini`:
    ```ini
    [Vanguard]
    driver_bypass_enabled = 1
    driver_type = rtkernel
    ```
  - Supported drivers: `rtkernel` (RTCore64), `capcom`, `hwinfo`, `rcflctrl`, `vdk`
  - Build with: `python scripts/build_driver.py`
  - See [SETUP_GUIDE.md](docs/SETUP_GUIDE.md) for details
- {FEATURE_2}
- {FEATURE_3}

### Fixed

- {FIX_1}
- {FIX_2}

### Changed

- {CHANGE_1}

### Known Issues

- {ISSUE_1}

---

### Building from source

```powershell
python scripts/build_all.py
```

### Installing

Download the installer from [Releases](https://github.com/Alban1911/Rose/releases/latest).

---

**Rose** · *League, unlocked.*
