PY ?= python

.PHONY: help run transient report test repro clean

help:
	@echo "make run        - simulate the base case, write JSON and the profile figure"
	@echo "make transient  - warm-up transient, write its figure and JSON summary"
	@echo "make report     - rebuild the data bundle that feeds docs/index.html"
	@echo "make test       - run the validation suite"
	@echo "make repro      - test, then regenerate every artifact from scratch"

run:
	PYTHONPATH=. MPLCONFIGDIR=$$PWD/.cache/mpl $(PY) scripts/run_case.py

transient:
	PYTHONPATH=. MPLCONFIGDIR=$$PWD/.cache/mpl $(PY) scripts/run_transient.py

report:
	PYTHONPATH=. $(PY) scripts/build_report.py

test:
	PYTHONPATH=. $(PY) -m unittest discover -s tests -v

repro: test
	rm -rf artifacts
	rm -f docs/figures/smr_1d_base_profile.png docs/figures/smr_1d_base_transient.png
	PYTHONPATH=. MPLCONFIGDIR=$$PWD/.cache/mpl $(PY) scripts/run_case.py
	PYTHONPATH=. MPLCONFIGDIR=$$PWD/.cache/mpl $(PY) scripts/run_transient.py
	PYTHONPATH=. $(PY) scripts/build_report.py

clean:
	rm -rf artifacts .cache __pycache__ */__pycache__
