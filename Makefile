.PHONY: verify test lint prepare-assets typecheck render still

PYTHON ?= python3

verify:
	$(PYTHON) tools/verify_project.py

test:
	$(PYTHON) -m unittest discover -s tests -v

lint:
	$(PYTHON) -m py_compile tools/*.py
	@if command -v shellcheck >/dev/null 2>&1; then shellcheck tools/prepare_assets.sh; fi

prepare-assets:
	bash tools/prepare_assets.sh

typecheck:
	cd mv && npm run typecheck

render:
	cd mv && npm run render

still:
	cd mv && npm run still
