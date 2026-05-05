.RECIPEPREFIX := >
PYTHON ?= python
APP ?= research_safari.main:app
HOST ?= 0.0.0.0
PORT ?= 8010

.PHONY: install install-dev init-db smoke check dev

install:
>$(PYTHON) -m pip install -r requirements.txt

install-dev:
>$(PYTHON) -m pip install -r requirements-dev.txt

init-db:
>$(PYTHON) scripts/init_db.py

smoke:
>$(PYTHON) scripts/smoke_creature_extractor.py

check:
>$(PYTHON) -m compileall backend scripts

dev:
>PYTHONPATH=backend uvicorn $(APP) --reload --host $(HOST) --port $(PORT)
