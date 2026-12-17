# Reproduce everything:   make all
# Run the tests:          make test
PY ?= python

.PHONY: all test clean install

install:
	$(PY) -m pip install -r requirements.txt

all:
	PYTHONPATH=src $(PY) -m sqp.pipeline

test:
	$(PY) -m pytest -q

clean:
	rm -rf data/raw data/interim data/clean data/public data/restricted data/survey.duckdb outputs docs/*_report.md docs/codebook.md docs/sampling_memo.md
