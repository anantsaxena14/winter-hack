# SAM custom builds run inside the Python 3.12 Linux build image.
build-ApiFunction build-WorkflowPrecheckFunction build-WorkflowPersistFunction:
	python infrastructure/package_function.py "$(ARTIFACTS_DIR)"

build-SolverFunction:
	python infrastructure/package_function.py "$(ARTIFACTS_DIR)" --solver
