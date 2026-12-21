"""Build and verify the hardened local Python and JavaScript Docker sandbox images."""

import shutil
import subprocess
import sys
from pathlib import Path

from backend.config import settings

ROOT_DIR = Path(__file__).resolve().parent.parent.parent

IMAGES = [
    (settings.SANDBOX_PYTHON_IMAGE, ROOT_DIR / "sandbox-images" / "python-runner.Dockerfile"),
    (settings.SANDBOX_JS_IMAGE, ROOT_DIR / "sandbox-images" / "js-runner.Dockerfile"),
]


def main() -> int:
    if shutil.which("docker") is None:
        print("ERROR: Docker CLI not found in PATH. Install Docker Desktop or Docker Engine first.")
        return 1

    for tag, dockerfile in IMAGES:
        print(f"Building {tag} from {dockerfile}...")
        cmd = ["docker", "build", "-t", tag, "-f", str(dockerfile), str(ROOT_DIR)]
        result = subprocess.run(cmd, check=False)
        if result.returncode != 0:
            print(f"ERROR: Failed to build {tag} (exit code {result.returncode}).")
            return result.returncode

        inspect = subprocess.run(["docker", "image", "inspect", tag], stdout=subprocess.DEVNULL, check=False)
        if inspect.returncode != 0:
            print(f"ERROR: Image {tag} not found after build.")
            return 1
        print(f"OK: {tag} ready.")

    print("All sandbox runner images built and verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
