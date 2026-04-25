"""Build SwiftGet executable with PyInstaller."""

from __future__ import annotations

import subprocess
import sys


def main() -> int:
    """Run PyInstaller with the project build configuration."""
    command = [
        "pyinstaller",
        "--onefile",
        "--windowed",
        "--name",
        "SwiftGet",
        "--icon",
        "assets/icons/app.ico",
        "--add-data",
        "assets:assets",
        "main.py",
    ]

    print("Running PyInstaller with:")
    print("  --onefile            Build a single bundled executable file.")
    print("  --windowed           Disable console window for GUI app launch.")
    print("  --name SwiftGet      Set output executable name to SwiftGet.")
    print("  --icon .../app.ico   Embed the app icon in the executable.")
    print("  --add-data assets:assets")
    print("                       Include assets folder in packaged output.")
    print("  main.py              Use main.py as the application entry point.")
    print("")
    print("Command:", " ".join(command))

    completed = subprocess.run(command, check=False)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())

# END OF FILE
