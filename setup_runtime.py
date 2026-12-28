"""First-run setup from bundled, hash-locked Python dependencies."""
import pathlib
import shutil
import struct
import subprocess
import sys
import venv

root = pathlib.Path(__file__).resolve().parent

def main():
    if sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        raise RuntimeError("Install official CPython 3.12 x64 with Python Launcher first.")
    venv.EnvBuilder(with_pip=True).create(root / "runtime")
    python = root / "runtime" / "Scripts" / "python.exe"
    subprocess.run([str(python), "-m", "pip", "--disable-pip-version-check",
        "install", "--no-index", "--find-links", str(root / "wheelhouse"),
        "--only-binary=:all:", "--require-hashes", "-r",
        str(root / "build-requirements-win64.lock")], check=True)
    subprocess.run([str(python), "-m", "pip", "--disable-pip-version-check",
        "install", "--no-index", "--find-links", str(root / "wheelhouse"),
        "--only-binary=:all:", "--no-binary=proxy-tools,srt", "--no-build-isolation", "--require-hashes", "-r",
        str(root / "requirements-win64.lock")], check=True)
    subprocess.run([str(python), "-m", "pip", "check"], check=True)
    engine = shutil.which("ollama.exe")
    if engine:
        (root / "ollama-path.txt").write_text(engine, encoding="utf-8")
if __name__ == "__main__":
    main()
