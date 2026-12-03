# Reprodução do CRUSH (Weil et al., SC '06). Veja o README.

CEPH_IMAGE := quay.io/ceph/ceph:v19.2.7-20261009@sha256:3fc0a79f1c671f0e75be24ba77a4ab32227e5ea080e16dfc0840a1dc6c30bf7e
PARAMS_DIR ?= params
RESULTS_DIR ?= results
CRUSHREPRO := uv run python -m crushrepro
INVENTORY ?= infra/ansible/inventory.ini
REPS ?= 3
TF := terraform -chdir=infra/terraform

.PHONY: setup test check-secrets test-docker test-infra harness e1 e2 e2a e2b e2c e2a-pos e3 e3a e3b manifest reproduce infra-catalog inventory infra-up infra-down infra-check ceph-install e4 e4c e4-analyze

setup:
	uv sync --frozen
	docker pull $(CEPH_IMAGE)
	uv run python -c 'import sys; from crushrepro.config import CEPH_VERSION_STRING as want; from crushrepro.crushrun import ceph_version; got = ceph_version(); print(got); sys.exit(0 if got == want else "versão do Ceph diferente de: " + want)'

test:
	uv run pytest -m "not docker and not infra"

test-docker:
	uv run pytest -m docker

test-infra:
	uv run pytest -m infra

harness:
	$(CRUSHREPRO) harness

e1:
	$(CRUSHREPRO) run e1 --params $(PARAMS_DIR)/e1.yaml --out $(RESULTS_DIR)/e1
	$(CRUSHREPRO) plot e1 --results $(RESULTS_DIR)/e1

e2: e2a e2b e2c e2a-pos

e2a e2b e2c:
	$(CRUSHREPRO) run $@ --params $(PARAMS_DIR)/$@.yaml --out $(RESULTS_DIR)/$@
	$(CRUSHREPRO) plot $@ --results $(RESULTS_DIR)/$@

e3: harness e3a e3b

e3a e3b: harness
	$(CRUSHREPRO) run $@ --params $(PARAMS_DIR)/$@.yaml --out $(RESULTS_DIR)/$@
	$(CRUSHREPRO) plot $@ --results $(RESULTS_DIR)/$@

# Higiene do histórico e de paper/ (T34): segredos, rascunhos e material do TCC.
check-secrets:
	uv run pytest -q tests/unit/test_history_hygiene.py

# Manifesto de figuras (AC-13.3): todo PNG de results/ com sha256, pixels e dpi.
manifest:
	$(CRUSHREPRO) manifest --results $(RESULTS_DIR) --out $(RESULTS_DIR)/figures_manifest.csv

# Comando único de E1 a E3 (FR-12), fechando com o manifesto de figuras (T35).
reproduce: setup
	$(MAKE) e1 e2 e3 manifest PARAMS_DIR=$(PARAMS_DIR) RESULTS_DIR=$(RESULTS_DIR)

# T23: só data sources; não cria recursos. A API key vem de TF_VAR_api_key (NFR-4).
infra-catalog:
	@test -n "$$TF_VAR_api_key" || { echo "TF_VAR_api_key não está definida (ex.: source ~/.config/crush/mgc.env)"; exit 1; }
	terraform -chdir=infra/terraform/catalog init -input=false
	terraform -chdir=infra/terraform/catalog plan -input=false

# T25: inventário do Ansible a partir dos outputs do Terraform (não versionado)
inventory:
	@mkdir -p build
	terraform -chdir=infra/terraform output -json > build/tf_output.json
	$(CRUSHREPRO) inventory --tf-output build/tf_output.json --out $(INVENTORY)

# --- E4 na Magalu Cloud. infra-up e infra-down criam e destroem recursos pagos:
# --- só rode depois de autorizar, com CONFIRM=yes. A API key vem só de TF_VAR_api_key (NFR-4).
infra-up:
	@test "$(CONFIRM)" = "yes" || { echo "infra-up cria recursos pagos: exige CONFIRM=yes"; exit 1; }
	@test -n "$$TF_VAR_api_key" || { echo "TF_VAR_api_key não está definida (ex.: source ~/.config/crush/mgc.env)"; exit 1; }
	$(TF) init -input=false
	$(TF) apply -input=false -auto-approve
	$(TF) output nodes

infra-down:
	@test "$(CONFIRM)" = "yes" || { echo "infra-down destrói a infraestrutura: exige CONFIRM=yes"; exit 1; }
	@test -n "$$TF_VAR_api_key" || { echo "TF_VAR_api_key não está definida (ex.: source ~/.config/crush/mgc.env)"; exit 1; }
	$(TF) destroy -input=false -auto-approve

infra-check:
	@out="$$($(TF) state list 2>&1)" || { echo "$$out" | grep -q "No state file" && out=""; }; \
	if [ -n "$$out" ]; then echo "ainda há recursos no estado do Terraform:"; echo "$$out"; exit 1; fi; \
	echo "estado do Terraform vazio; confira também no console que não sobrou VM, volume nem IP"

ceph-install:
	cd infra/ansible && uv run --group infra ansible-playbook -i inventory.ini site.yml

e4:
	@test -n "$(SESSION)" || { echo "defina SESSION=<id> (ex.: SESSION=2026-11-26)"; exit 1; }
	$(CRUSHREPRO) e4 cycle --session $(SESSION) --reps $(REPS)

e4-analyze:
	@test -n "$(SESSION)" || { echo "defina SESSION=<id>"; exit 1; }
	$(CRUSHREPRO) e4 analyze --session $(SESSION)

# E4(c), desejável: só roda se o usuário aprovar no C4 (S-34)
e4c:
	@test -n "$(SESSION)" || { echo "defina SESSION=<id>"; exit 1; }
	$(CRUSHREPRO) e4 e4c --session $(SESSION)

# Sub-experimento do E2a: sensibilidade à posição (S-64, S-67). Só CSV e meta.json.
e2a-pos:
	$(CRUSHREPRO) run e2a_pos --params $(PARAMS_DIR)/e2a_pos.yaml --out $(RESULTS_DIR)/e2a_pos
