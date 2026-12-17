# SAM custom builds target Python 3.12 Linux x86_64 wheels.
build-FirebaseAuthorizerFunction build-ApiFunction:
	python infrastructure/package_function.py "$(ARTIFACTS_DIR)" --auth

build-WorkflowPrecheckFunction build-WorkflowPersistFunction:
	python infrastructure/package_function.py "$(ARTIFACTS_DIR)"

build-SolverFunction:
	python infrastructure/package_function.py "$(ARTIFACTS_DIR)" --solver
