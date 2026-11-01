"""Launch the real packaged Qt application and require a clean, timed exit."""
import subprocess
import sys
from pathlib import Path


if __name__ == "__main__":
    exe = Path(sys.argv[1]).resolve()
    result = subprocess.run([str(exe), "--smoke-test"], cwd=exe.parent, timeout=30)
    if result.returncode:
        raise SystemExit(f"EXE smoke test failed: exit code {result.returncode}")
    print("EXE smoke test passed: Qt window initialized and exited normally")
