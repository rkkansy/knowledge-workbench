PYTHON ?= python3

.PHONY: demo workbench test check

demo:
	@$(PYTHON) -m apps.consensus --demo

workbench:
	@$(PYTHON) -m apps.consensus

test:
	$(PYTHON) -m pytest -q

check: test
	$(PYTHON) -m ruff check apps scripts knowledge tests
