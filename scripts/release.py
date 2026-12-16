"""Package an immutable Git revision and verify the extracted app in a fresh venv."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = (
    "backend",
    "frontend",
    "deploy",
    "scripts",
    "requirements.txt",
    "requirements.lock",
    "README.md",
    "docs",
    "benchmark",
    "tests",
    "ROADMAP.md",
    "CHANGELOG.md",
    "AGENTS.md",
    ".env.example",
    ".gitignore",
)


def release(offline):
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    name = f"praktika-{commit[:12]}.tar.gz"
    with tempfile.TemporaryDirectory(prefix="verify-", dir=out) as tmp:
        archive = Path(tmp) / name
        subprocess.run(
            [
                "git",
                "archive",
                "--prefix=praktika/",
                "--format=tar.gz",
                "-o",
                archive,
                commit,
                *INCLUDE,
            ],
            cwd=ROOT,
            check=True,
        )
        with tarfile.open(archive) as tar:
            for entry in tar:
                path = Path(entry.name)
                if not (entry.isfile() or entry.isdir()) or any(
                    x in (".venv", "__pycache__", "data", ".git")
                    or (x.startswith(".env") and x != ".env.example")
                    or x.endswith((".key", ".pem", ".sqlite", ".db", ".log"))
                    for x in path.parts
                ):
                    raise RuntimeError(f"Unexpected member {entry.name}")
            tar.extractall(tmp, filter="data")
        app = Path(tmp) / "praktika"

        def run(*cmd):
            subprocess.run(cmd, check=True, cwd=app, timeout=120)

        run("uv", "venv", "--python", "3.14", "--no-python-downloads")
        python = app / ".venv/bin/python"
        run(
            "uv",
            "pip",
            "install",
            "--python",
            python,
            "--require-hashes",
            "--only-binary=:all:",
            "-r",
            "requirements.lock",
            *(["--offline"] if offline else []),
        )
        run("uv", "pip", "check", "--python", python)
        run(python, "-m", "unittest", "-q")
        run("node", "--check", "frontend/app.js")
        for test in sorted((app / "tests").glob("*.test.js")):
            run("node", test)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        archive.replace(out / name)
        (out / (name + ".sha256")).write_text(f"{digest}  {name}\n")
        print(commit, out / name, digest, sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    release(parser.parse_args().offline)
