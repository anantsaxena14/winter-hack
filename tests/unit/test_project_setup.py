"""Phase 1 smoke tests verifying project structure and core dependencies."""

from pathlib import Path

from ortools.sat.python import cp_model
import boto3
import pydantic

from solver.engine import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[2]


def test_required_directories_exist() -> None:
    expected = [
        "frontend/src/components",
        "frontend/src/pages",
        "frontend/src/layouts",
        "frontend/src/features",
        "frontend/src/hooks",
        "frontend/src/services",
        "frontend/src/types",
        "frontend/src/styles",
        "backend/handlers",
        "backend/services",
        "backend/repositories",
        "backend/models",
        "backend/validators",
        "solver/constraints",
        "solver/objectives",
        "solver/preprocessing",
        "solver/diagnostics",
        "solver/incremental",
        "infrastructure/workflows",
        "infrastructure/configuration",
        "tests/unit",
        "tests/integration",
        "tests/edge_cases",
        "tests/benchmarks",
        "datasets/synthetic",
        "datasets/samples",
        "scripts",
        "docs",
        ".github/workflows",
    ]
    for rel_path in expected:
        assert (ROOT / rel_path).is_dir(), f"Missing directory: {rel_path}"


def test_solver_requirements_decoupled_from_aws() -> None:
    lines = (ROOT / "solver" / "requirements.txt").read_text(encoding="utf-8").splitlines()
    pkgs = [
        line.split("#", 1)[0].strip().lower()
        for line in lines
        if line.strip() and not line.strip().startswith("#")
    ]
    assert any(p.startswith("ortools") for p in pkgs)
    assert any(p.startswith("pydantic") for p in pkgs)
    assert not any("boto3" in p or "botocore" in p for p in pkgs)


def test_core_packages_and_cpsat_runtime() -> None:
    assert ENGINE_VERSION
    assert pydantic.__version__
    assert boto3.__version__

    model = cp_model.CpModel()
    x = model.new_bool_var("x")
    model.maximize(x)
    solver = cp_model.CpSolver()
    status = solver.solve(model)
    assert status == cp_model.OPTIMAL
    assert solver.value(x) == 1
