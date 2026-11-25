# Reprodução do CRUSH (Weil et al., SC '06). Veja o README.

CEPH_IMAGE := quay.io/ceph/ceph:v19.2.7-20261009@sha256:3fc0a79f1c671f0e75be24ba77a4ab32227e5ea080e16dfc0840a1dc6c30bf7e
PARAMS_DIR ?= params
RESULTS_DIR ?= results
CRUSHREPRO := uv run python -m crushrepro

.PHONY: setup test test-docker e1 e2 e2a e2b e2c

setup:
	uv sync --frozen
	docker pull $(CEPH_IMAGE)
	uv run python -c 'import sys; from crushrepro.config import CEPH_VERSION_STRING as want; from crushrepro.crushrun import ceph_version; got = ceph_version(); print(got); sys.exit(0 if got == want else "versão do Ceph diferente de: " + want)'

test:
	uv run pytest -m "not docker and not infra"

test-docker:
	uv run pytest -m docker

e1:
	$(CRUSHREPRO) run e1 --params $(PARAMS_DIR)/e1.yaml --out $(RESULTS_DIR)/e1
	$(CRUSHREPRO) plot e1 --results $(RESULTS_DIR)/e1

e2: e2a e2b e2c

e2a e2b e2c:
	$(CRUSHREPRO) run $@ --params $(PARAMS_DIR)/$@.yaml --out $(RESULTS_DIR)/$@
	$(CRUSHREPRO) plot $@ --results $(RESULTS_DIR)/$@
