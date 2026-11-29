PY ?= python

.PHONY: help run transient test repro clean

help:
	@echo "make run        - simulate the base case, write JSON and the profile figure"
	@echo "make transient  - warm-up transient, write its figure and JSON summary"
	@echo "make test       - run the validation suite"
	@echo "make repro      - test, then regenerate every artifact from scratch"

run:
	PYTHONPATH=. MPLCONFIGDIR=$$PWD/.cache/mpl $(PY) scripts/run_case.py

transient:
	PYTHONPATH=. MPLCONFIGDIR=$$PWD/.cache/mpl $(PY) scripts/run_transient.py

test:
	PYTHONPATH=. $(PY) -m unittest discover -s tests -v

repro: test
	rm -rf artifacts docs/figures
	PYTHONPATH=. MPLCONFIGDIR=$$PWD/.cache/mpl $(PY) scripts/run_case.py
	PYTHONPATH=. MPLCONFIGDIR=$$PWD/.cache/mpl $(PY) scripts/run_transient.py

clean:
	rm -rf artifacts .cache __pycache__ */__pycache__
