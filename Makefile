.PHONY: setup lint test generate check build

setup:
	python -m pip install -e '.[dev]'

lint:
	ruff check src tests scripts

test:
	pytest

generate:
	python scripts/generate_atlas.py
	python scripts/export_schemas.py

check: lint test generate
	fbb sources validate

build:
	python -m pip install build
	python -m build
