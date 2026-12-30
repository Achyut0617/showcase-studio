# Short names for the commands you run most. `make help` lists them.
.PHONY: help install doctor list stages status demo demo-check record record-check export-check verify-preview inspect-preview review-preview verify-release verify-package unpack-package test lint fix check e2e docker sandbox voice-new voice-check voice-consent voice-clean voice-split voice-status voice-export clean

help:            ## show this list
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/ -/'

install:         ## install the app and dev tools into the current Python
	pip install -e ".[dev,fast]"

doctor:          ## check what this machine has and what is missing
	showcase doctor

list:            ## every job and where it stopped
	showcase list

stages:          ## the pipeline's stages in order and which are built
	showcase stages

status:          ## one job's stages: make status JOB=jobs/<job>
	showcase status "$(JOB)"

demo:            ## re-plan one job's demo: make demo JOB=jobs/<job>
	showcase demo "$(JOB)"

demo-check:      ## check a hand-edited demo_script.json: make demo-check JOB=jobs/<job>
	showcase demo "$(JOB)" --check

record:          ## record one job's clips again: make record JOB=jobs/<job>
	showcase record "$(JOB)"

record-check:    ## check one job's clips: make record-check JOB=jobs/<job>
	showcase record "$(JOB)" --check

export-check:    ## check a job before rendering: make export-check JOB=jobs/<job>
	showcase export "$(JOB)" --check

verify-preview:  ## verify a rendered bundle: make verify-preview PREVIEW=video/<preview>
	showcase verify-preview "$(PREVIEW)"

inspect-preview: ## summarize a rendered bundle: make inspect-preview PREVIEW=video/<preview>
	showcase inspect-preview "$(PREVIEW)"

review-preview:  ## generate local HTML review: make review-preview PREVIEW=video/<preview>
	showcase review-preview "$(PREVIEW)"

verify-release:  ## check the approved ZIP: make verify-release JOB=jobs/<job>
	showcase verify-release "$(JOB)"

verify-package:  ## check a shared ZIP without its job: make verify-package ZIP=release.zip
	showcase verify-package "$(ZIP)"

unpack-package:  ## verify and unpack a ZIP: make unpack-package ZIP=release.zip DEST=review
	showcase unpack-package "$(ZIP)" "$(DEST)"

test:            ## run all tests
	pytest -q

lint:            ## check code style
	ruff check .

fix:             ## fix what ruff can fix by itself
	ruff check . --fix

check: lint test ## what CI runs: lint, then all tests

e2e: sandbox      ## run a tiny project in the real sandbox (needs Docker)
	SHOWCASE_E2E=1 pytest -q -s tests/e2e

docker:          ## build the app image and the sandbox image
	docker compose build
	docker build -t showcase-sandbox:base sandbox/

sandbox:         ## build only the sandbox image
	docker build -t showcase-sandbox:base sandbox/

voice-new:       ## start a voice session: make voice-new NAME="Your Name" PROJECT=Revivo
	showcase voice new --name "$(NAME)" $(if $(PROJECT),--project "$(PROJECT)")

voice-check:     ## check every take: make voice-check DIR=voice-samples/<session>/takes
	showcase voice check "$(DIR)"

voice-consent:   ## confirm the consent take: make voice-consent TAKE=voice-samples/<session>/takes/<first take>
	showcase voice consent "$(TAKE)"

voice-clean:     ## remove background noise (needs DeepFilterNet): make voice-clean DIR=voice-samples/<session>/takes
	showcase voice clean "$(DIR)"

voice-split:     ## cut takes into 3-15 s clips: make voice-split DIR=voice-samples/<session>/takes
	showcase voice split "$(DIR)"

voice-status:    ## usable minutes per speaker against the 30-minute goal
	showcase voice status

voice-export:    ## dataset for the cloning tool: make voice-export OUT=voice-dataset
	showcase voice export --out "$(or $(OUT),voice-dataset)"

clean:           ## delete caches and build output (never jobs or voice samples)
	rm -rf .pytest_cache .ruff_cache build dist src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
