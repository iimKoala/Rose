# Vanguard Bypass Driver Module

Kernel driver that blinds Vanguard's user-mode client (`vgc.exe`) to allow Rose's custom skin injection to work even after Vanguard updates break DLL-based injection.

## How it works

The driver hooks three Windows native API functions:

| Function | What it does | Why it matters |
|---|---|---|
| `NtQueryVirtualMemory` | Enumerates memory regions | Hides `LeagueToolFlop.dll` from Vanguard's module scan |
| `NtReadVirtualMemory` | Reads game memory bytes | Returns original skin data instead of patched data |
| `NtQuerySystemInformation` | Lists loaded drivers | Hides `RoseDrv.sys` from Vanguard's driver check |

## Files

| File | Purpose |
|---|---|
| `RTCore64_hook.c` | C source — hook overlay for RTCore64.sys |
| `RTCore64_hook.h` | C header — hook definitions |
| `driver_manager.py` | Python — driver lifecycle (load/unload/register) |
| `hook_config.py` | Python — hook configuration & status |
| `.driver_version` | Version tracking |

## Building

```bash
# Build the driver (requires MSVC)
python scripts/build_driver.py

# Build all variants
python scripts/build_driver.py --all
```

## Configuration

In `config.ini`:

```ini
[Vanguard]
driver_bypass_enabled = 1
driver_type = rtkernel
```

Supported driver types: `rtkernel`, `capcom`, `hwinfo`, `rcflctrl`, `vdk`

## Testing

```python
# Quick test
python -c "
from injection.drivers.driver_manager import DriverManager
dm = DriverManager(None, 'rtkernel', True)
print(dm.get_status())
print('Load:', dm.load())
"
```

## References

- [loldrivers.io](https://loldrivers.io/) — vulnerable driver catalog
- [Vanguard On-Demand](https://www.riotgames.com/en/news/vanguard-on-demand) — Riot's kernel cheating article
