#!/usr/bin/env python3
"""
Build the Vanguard bypass driver (RTCore64 hook overlay).

Compiles RTCore64_hook.c into RTCore64.sys using the Windows DDK.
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
        "libs": "",
    },
    "capcom": {
        "source": "Capcom_hook.c",
        "output": "Capcom.sys",
        "flags": "/nologo /std:c++17 /O2 /W4 /MT /utf-8 /c",
        "libs": "",
    },
    "hwinfo": {
        "source": "HWiNFO64_hook.c",
        "output": "HWiNFO64.sys",
        "flags": "/nologo /std:c++17 /O2 /W4 /MT /utf-8 /c",
        "libs": "",
    },
}


def find_vcvars() -> Path | None:
    """Find the vcvars64.bat for MSVC x64 build tools."""
    vswhere = Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.exists():
        return None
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
        objects = f'/Fo"{work_dir}\\\\"'
        script = Path(work_dir) / "build.bat"

        lines = [
            "@echo off\r\n",
            f'call "{vcvars}" >nul || exit /b 1\r\n',
            f'cd /d "{SOURCE_DIR}"\r\n',
            f'cl {config["flags"]} {objects} {config["source"]} || exit /b 1\r\n',
            f'link /OUT:"{output_file}" {objects}\\*.obj {config["libs"]} || exit /b 1\r\n',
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
            # Calculate hash for version tracking
            with open(output_file, "rb") as f:
                file_hash = hashlib.sha256(f.read()).hexdigest()[:16]
            print(f"[OK] Built {driver_type}: {output_file} (sha256:{file_hash})")
            return 0
        else:
            print(f"[ERROR] Output file not found: {output_file}")
            return 1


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
