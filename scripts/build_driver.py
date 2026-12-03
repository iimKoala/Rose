#!/usr/bin/env python3
"""
Build the Vanguard bypass driver (RTCore64 hook overlay).

Compiles RTCore64_hook.c into RTCore64.sys using MSVC (no WDK required).
The driver is placed in injection/drivers/ for inclusion in the PyInstaller bundle.

Usage:
    python scripts/build_driver.py              # Build with default driver
    python scripts/build_driver.py --driver capcom  # Build Capcom.sys variant
    python scripts/build_driver.py --clean        # Clean build artifacts
"""

import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "native" / "drivers"
DRIVERS_DIR = ROOT / "injection" / "drivers"

# Driver configurations
DRIVER_CONFIGS = {
    "rtkernel": {
        "source": "RTCore64_hook.c",
        "output": "RTCore64.sys",
        "flags": "/nologo /std:c++17 /O2 /W4 /MT /utf-8 /c",
        "libs": "kernel32.lib ucrt.lib",
        "entry": "/ENTRY:DriverEntry",
        "subsystem": "/SUBSYSTEM:NATIVE",
        "driver": "/DRIVER",
    },
    "capcom": {
        "source": "Capcom_hook.c",
        "output": "Capcom.sys",
        "flags": "/nologo /std:c++17 /O2 /W4 /MT /utf-8 /c",
        "libs": "kernel32.lib ucrt.lib",
        "entry": "/ENTRY:DriverEntry",
        "subsystem": "/SUBSYSTEM:NATIVE",
    },
    "hwinfo": {
        "source": "HWiNFO64_hook.c",
        "output": "HWiNFO64.sys",
        "flags": "/nologo /std:c++17 /O2 /W4 /MT /utf-8 /c",
        "libs": "kernel32.lib ucrt.lib",
        "entry": "/ENTRY:DriverEntry",
        "subsystem": "/SUBSYSTEM:NATIVE",
    },
}


def find_vcvars() -> Path | None:
    """Find the vcvars64.bat for MSVC x64 build tools."""
    # Collect all possible base directories for Visual Studio
    base_dirs = [
        Path("C:\\Program Files (x86)\\Microsoft Visual Studio"),
        Path("C:\\Program Files\\Microsoft Visual Studio"),
    ]
    for env_key in ("ProgramFiles(x86)", "PROGRAMW6432", "PROGRAMFILES"):
        val = os.environ.get(env_key, "")
        if val:
            base_dirs.append(Path(val) / "Microsoft Visual Studio")

    # Strategy 1: Try vswhere first
    for base in base_dirs:
        vswhere = base / "Installer" / "vswhere.exe"
        if vswhere.exists():
            result = subprocess.run(
                [
                    str(vswhere),
                    "-latest",
                    "-products",
                    "*",
                    "-requires",
                    "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                    "-property",
                    "installationPath",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            for line in result.stdout.splitlines():
                candidate = Path(line.strip()) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
                if candidate.exists():
                    return candidate

    # Strategy 2: Directly search for vcvars64.bat in known MSVC paths
    for base in base_dirs:
        if base.exists():
            for edition in base.iterdir():
                if edition.is_dir() and edition.name != "Installer":
                    for vc_path in edition.rglob("vcvars64.bat"):
                        if vc_path.exists():
                            return vc_path

    return None


def build_driver(driver_type: str = "rtkernel") -> int:
    """
    Build a single driver variant.

    Args:
        driver_type: One of 'rtkernel', 'capcom', 'hwinfo'.

    Returns:
        0 on success, 1 on failure.
    """
    config = DRIVER_CONFIGS.get(driver_type)
    if not config:
        print(f"[ERROR] Unknown driver type: {driver_type}")
        return 1

    source_file = SOURCE_DIR / config["source"]
    output_file = DRIVERS_DIR / config["output"]

    if not source_file.exists():
        print(f"[ERROR] Source file not found: {source_file}")
        print("        Place the driver source in injection/drivers/")
        return 1

    vcvars = find_vcvars()
    if not vcvars:
        print("[ERROR] MSVC x64 build tools were not found.")
        print("        Install the Visual Studio C++ build tools.")
        return 1

    DRIVERS_DIR.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work_dir:
        obj_file = str(Path(work_dir) / "RTCore64_hook.obj")
        script = Path(work_dir) / "build.bat"

        lines = [
            "@echo off\r\n",
            f'call "{vcvars}" >nul || exit /b 1\r\n',
            f'cd /d "{SOURCE_DIR}"\r\n',
            f'cl /E {config["source"]} > "{source_file.parent}/preprocessed.txt"\r\n',
            f'cl {config["flags"]} /Fo"{obj_file}" {config["source"]} || exit /b 1\r\n',
            f'copy /Y "{obj_file}" "{source_file.parent}/RTCore64_hook_debug.obj" >nul 2>&1\r\n',
            f'link {config.get("entry", "")} {config.get("subsystem", "")} {config.get("driver", "")} /OUT:"{output_file}" "{obj_file}" {config["libs"]} || exit /b 1\r\n',
            'del *.obj >nul 2>&1\r\n',
        ]

        script.write_text("\r\n".join(lines))

        result = subprocess.run(
            ["cmd", "/c", str(script)],
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            print(f"[ERROR] Build failed for {driver_type}:")
            if result.stdout:
                print("STDOUT:", result.stdout)
            if result.stderr:
                print("STDERR:", result.stderr)
            return 1

        if output_file.exists():
            # Patch the PE entry point to point to the actual DriverEntry function
            if patch_entry_point(output_file):
                print(f"  [OK] Entry point patched for {driver_type}")
            else:
                print(f"  [WARN] Could not patch entry point for {driver_type}")
            
            # Calculate hash for version tracking
            with open(output_file, "rb") as f:
                file_hash = hashlib.sha256(f.read()).hexdigest()[:16]
            print(f"[OK] Built {driver_type}: {output_file} (sha256:{file_hash})")
            return 0
        else:
            print(f"[ERROR] Output file not found: {output_file}")
            return 1


def patch_entry_point(sys_path: Path) -> bool:
    """
    Patch the PE entry point to skip any leading bytes before DriverEntry.

    The MSVC linker may place padding or a thunk at the start of the .text
    section. This function finds the first valid x64 function prologue
    (push rbx / sub rsp, imm8) and updates the entry point RVA to point
    there instead.
    """
    with open(sys_path, "rb") as f:
        data = bytearray(f.read())

    # Read DOS header
    e_lfanew = struct.unpack_from("<I", data, 60)[0]
    if e_lfanew == 0 or data[e_lfanew:e_lfanew+4] != b"PE\x00\x00":
        return False

    # Read COFF header
    coff_offset = e_lfanew + 4
    num_sections = struct.unpack_from("<H", data, coff_offset + 2)[0]
    opt_header_size = struct.unpack_from("<H", data, coff_offset + 16)[0]

    # Read section headers
    section_headers_offset = e_lfanew + 24 + opt_header_size
    text_section = None
    for i in range(num_sections):
        sec_off = section_headers_offset + i * 40
        name = data[sec_off:sec_off+8].rstrip(b"\x00").decode("ascii", errors="replace")
        if name == ".text":
            text_section = sec_off
            break

    if text_section is None:
        return False

    text_va = struct.unpack_from("<I", data, text_section + 12)[0]

    # Search for x64 function prologue: push rbx (0x53) followed by sub rsp (0x48 0x83 0xec)
    # We look in the .text section for the pattern
    text_raw_offset = struct.unpack_from("<I", data, text_section + 20)[0]
    text_raw_size = struct.unpack_from("<I", data, text_section + 16)[0]

    prologue_offset = None
    for offset in range(text_raw_size - 3):
        if data[text_raw_offset + offset] == 0x53:  # push rbx
            if data[text_raw_offset + offset + 1] == 0x48 and \
               data[text_raw_offset + offset + 2] == 0x83 and \
               data[text_raw_offset + offset + 3] == 0xec:
                prologue_offset = offset
                break

    if prologue_offset is None:
        return False

    # Update the entry point RVA in the optional header
    entry_rva = text_va + prologue_offset
    opt_header_offset = e_lfanew + 24
    struct.pack_into("<I", data, opt_header_offset + 16, entry_rva)

    with open(sys_path, "wb") as f:
        f.write(data)

    print(f"  [PATCH] Entry point patched to VA {hex(entry_rva)} (offset {prologue_offset} in .text)")
    return True


def clean_builds():
    """Clean all built driver files."""
    cleaned = 0
    for config in DRIVER_CONFIGS.values():
        output_file = DRIVERS_DIR / config["output"]
        if output_file.exists():
            output_file.unlink()
            cleaned += 1
            print(f"[OK] Removed {output_file}")
    print(f"[OK] Cleaned {cleaned} driver file(s)")


def main():
    parser = argparse.ArgumentParser(description="Build Vanguard bypass driver(s)")
    parser.add_argument(
        "--driver",
        choices=list(DRIVER_CONFIGS.keys()),
        default="rtkernel",
        help="Driver type to build (default: rtkernel)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Build all driver variants",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Clean built driver files",
    )
    args = parser.parse_args()

    if args.clean:
        clean_builds()
        return 0

    if args.all:
        success = True
        for driver_type in DRIVER_CONFIGS.keys():
            if build_driver(driver_type) != 0:
                success = False
        return 0 if success else 1
    else:
        return build_driver(args.driver)


if __name__ == "__main__":
    sys.exit(main())
