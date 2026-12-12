POETRY := poetry run

format:
	$(POETRY)  black .
	$(POETRY)  ruff format .
	$(POETRY)  toml-sort --in-place pyproject.toml

lint:
	$(POETRY)  ruff check . --fix

typecheck:
	$(POETRY)  mypy .

test:
	pytest

gate:
	$(POETRY)  ruff check --no-fix .
	$(POETRY)  python .github/scripts/check_ruff_baseline.py
	npx --yes jscpd@5.4.2 .
	bash .github/scripts/check-file-length.sh

all: format lint typecheck test gate
