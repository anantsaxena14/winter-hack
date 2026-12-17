"""Build SAM artifacts into .aws-sam/build cross-platform without requiring GNU make."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = ROOT / ".aws-sam" / "build"

FUNCTIONS = [
    ("FirebaseAuthorizerFunction", False, True),
    ("ApiFunction", False, True),
    ("WorkflowPrecheckFunction", False, False),
    ("SolverFunction", True, False),
    ("WorkflowPersistFunction", False, False),
]


def build_sam_artifacts() -> None:
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    package_script = ROOT / "infrastructure" / "package_function.py"
    for name, include_solver, include_auth in FUNCTIONS:
        dest = BUILD_DIR / name
        cmd = [sys.executable, str(package_script), str(dest)]
        if include_solver:
            cmd.append("--solver")
        if include_auth:
            cmd.append("--auth")
        print(f"Packaging {name} (solver={include_solver}, auth={include_auth})...")
        subprocess.run(cmd, check=True)

    shutil.copytree(ROOT / "infrastructure" / "workflows", BUILD_DIR / "workflows")

    raw_template = (ROOT / "infrastructure" / "template.yaml").read_text(encoding="utf-8")
    lines = raw_template.splitlines()
    out_lines: list[str] = []
    current_resource = ""
    func_names = {name for name, _, _ in FUNCTIONS}
    skip_metadata = False

    for line in lines:
        stripped = line.strip()
        if line.startswith("  ") and not line.startswith("    ") and stripped.endswith(":"):
            current_resource = stripped[:-1]
            skip_metadata = False
        if current_resource in func_names:
            if stripped == "Metadata:":
                skip_metadata = True
                continue
            if skip_metadata and stripped.startswith("BuildMethod:"):
                skip_metadata = False
                continue
            skip_metadata = False
            if stripped == "CodeUri: ../":
                indent = line[: len(line) - len(line.lstrip())]
                out_lines.append(f"{indent}CodeUri: {current_resource}")
                continue
        out_lines.append(line)

    (BUILD_DIR / "template.yaml").write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"Built SAM artifacts successfully in {BUILD_DIR}")


if __name__ == "__main__":
    build_sam_artifacts()
