"""Stage only required Python code and dependencies for each SAM function."""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def stage(destination: Path, solver: bool) -> None:
    for package in ("backend", "solver"):
        for path in (ROOT / package).rglob("*.py"):
            relative = path.relative_to(ROOT)
            if not solver and relative.as_posix() in {
                "solver/engine.py",
                "solver/local_search.py",
                "solver/incremental/reoptimizer.py",
                "solver/diagnostics/conflict_analyzer.py",
            }:
                continue
            output = destination / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--solver", action="store_true")
    parser.add_argument("--auth", action="store_true")
    args = parser.parse_args()
    requirements = ["-r", str(ROOT / ("backend/requirements-auth.txt" if args.auth else "backend/requirements.txt"))]
    if args.solver:
        requirements += ["-r", str(ROOT / "solver/requirements.txt")]
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-compile",
            "--platform",
            "manylinux_2_28_x86_64",
            "--platform",
            "manylinux_2_27_x86_64",
            "--platform",
            "manylinux_2_17_x86_64",
            "--python-version",
            "3.12",
            "--only-binary=:all:",
            "--implementation",
            "cp",
            "--target",
            str(args.destination),
            *requirements,
        ],
        check=True,
    )
    stage(args.destination, args.solver)
