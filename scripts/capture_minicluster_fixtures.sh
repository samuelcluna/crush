#!/usr/bin/env bash
# Mini cluster Ceph 19.2.7 offline dentro da imagem pinada (T27; grupo A da spec):
# 1 mon e 1 mgr em 127.0.0.1, 6 OSDs memstore em 3 hosts (osd.5 com peso CRUSH 0),
# pool rbd com 128 PGs e size 3, balancer desligado. Captura o estado, a previsão do
# osdmaptool e o resultado da adição do osd.5 e da remoção do osd.0 (peso 0).
# Uso: scripts/capture_minicluster_fixtures.sh <dir-de-saída>
# Roda como root dentro do container (os daemons precisam) e devolve os arquivos ao uid de quem chamou.
set -euo pipefail

OUT="${1:?uso: $0 <dir-de-saída>}"
IMAGE="${CEPH_IMAGE:-quay.io/ceph/ceph:v19.2.7-20261009@sha256:3fc0a79f1c671f0e75be24ba77a4ab32227e5ea080e16dfc0840a1dc6c30bf7e}"
mkdir -p "${OUT}"
OUT="$(cd "${OUT}" && pwd)"

docker run -i --rm --network none -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" -v "${OUT}:/out" \
  --entrypoint bash "${IMAGE}" -s <<'INNER'
set -euo pipefail
D=/tmp/mc
mkdir -p "$D/run" /out/add /out/remove
trap 'chown -R "${HOST_UID}:${HOST_GID}" /out' EXIT
FSID=$(uuidgen)
cat > "$D/ceph.conf" <<CONF
[global]
fsid = $FSID
mon_host = v2:127.0.0.1:3300
public_network = 127.0.0.0/8
auth_cluster_required = none
auth_service_required = none
auth_client_required = none
# sem autenticação no laboratório offline: o aviso de global_id não se aplica
mon_warn_on_insecure_global_id_reclaim_allowed = false
osd_pool_default_size = 3
osd_pool_default_min_size = 2
osd_pool_default_pg_autoscale_mode = off
osd_crush_chooseleaf_type = 1
osd_crush_update_on_start = false
osd_objectstore = memstore
memstore_device_bytes = 268435456
mon_max_pg_per_osd = 500
log_file = $D/\$name.log
run_dir = $D/run
admin_socket = $D/run/\$name.asok
pid_file = $D/run/\$name.pid
[mon]
mon_data = $D/mon.\$id
[mgr]
mgr_data = $D/mgr.\$id
[osd]
osd_data = $D/osd.\$id
CONF
export CEPH_CONF="$D/ceph.conf"

monmaptool --create --add a v2:127.0.0.1:3300 --fsid "$FSID" "$D/monmap" >/dev/null
ceph-mon --mkfs -i a --monmap "$D/monmap"
ceph-mon -i a
mkdir -p "$D/mgr.x"
ceph-mgr -i x
for i in 0 1 2 3 4 5; do
  u=$(uuidgen); id=$(ceph osd new "$u"); mkdir -p "$D/osd.$id"
  ceph-osd -i "$id" --mkfs --osd-uuid "$u" >/dev/null 2>&1
  ceph-osd -i "$id" 2>/dev/null
done
for h in 1 2 3; do
  ceph osd crush add-bucket "h$h" host >/dev/null
  ceph osd crush move "h$h" root=default >/dev/null
done
W=0.01949
ceph osd crush add osd.0 $W host=h1 >/dev/null; ceph osd crush add osd.1 $W host=h1 >/dev/null
ceph osd crush add osd.2 $W host=h2 >/dev/null; ceph osd crush add osd.3 $W host=h2 >/dev/null
ceph osd crush add osd.4 $W host=h3 >/dev/null; ceph osd crush add osd.5 0 host=h3 >/dev/null

# o balancer vem ativo num cluster novo: registra antes de desligar
for t in $(seq 1 60); do ceph balancer status -f json > /out/balancer_status_active.json 2>/dev/null && break; sleep 2; done
ceph balancer off
ceph balancer status -f json > /out/balancer_status.json
ceph osd pool create rbd 128 128 replicated >/dev/null 2>&1
ceph osd pool set rbd pg_autoscale_mode off >/dev/null
ceph osd pool application enable rbd rbd >/dev/null

cat > "$D/wait.py" <<'PY'
"""Espera o fim do rebalanceamento com a verificação tripla de S-31."""
import json, re, subprocess, sys, time

pool, epoch_before = int(sys.argv[1]), int(sys.argv[2])
line = re.compile(r"^(\d+\.[0-9a-f]+) raw \(\[[\d,]*\], p-?\d+\) up \(\[([\d,]*)\], p-?\d+\)")
def sh(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout
for _ in range(300):
    epoch = json.loads(sh("ceph", "osd", "dump", "-f", "json"))["epoch"]
    pgs = [pg for pg in json.loads(sh("ceph", "pg", "dump", "pgs_brief", "-f", "json"))["pg_stats"]
           if pg["pgid"].startswith(f"{pool}.")]
    sh("ceph", "osd", "getmap", "-o", "/tmp/mc/current.bin")
    computed = {}
    for l in sh("osdmaptool", "/tmp/mc/current.bin", "--test-map-pgs-dump-all", "--pool", str(pool)).splitlines():
        m = line.match(l)
        if m:
            computed[m.group(1)] = [int(o) for o in m.group(2).split(",") if o]
    clean = all(pg["state"] == "active+clean" for pg in pgs)
    same = {pg["pgid"]: pg["up"] for pg in pgs} == computed
    if epoch > epoch_before and clean and same and len(pgs) > 0:
        sys.exit(0)
    time.sleep(2)
sys.exit("timeout esperando active+clean")
PY

python3 "$D/wait.py" 2 0
rados -p rbd bench 20 write -b 1048576 --max-objects 48 --no-cleanup >/dev/null 2>&1
python3 "$D/wait.py" 2 0

ceph versions -f json > /out/versions.json
ceph osd pool ls detail -f json > /out/pool_ls_detail.json
ceph osd dump -f json > /out/osd_dump.json
ceph pg stat -f json > /out/pg_stat.json
ceph -s -f json > /out/status.json

act() {  # act <nome> <osd> <peso novo>
  local dir="/out/$1" osd="$2" w="$3" epoch
  ceph osd getmap -o "$dir/osdmap_before.bin" 2>/dev/null
  ceph pg dump pgs_brief -f json > "$dir/pgs_before.json" 2>/dev/null
  ceph osd df -f json > "$dir/osd_df_before.json"
  osdmaptool "$dir/osdmap_before.bin" --test-map-pgs-dump-all --pool 2 > "$dir/unadjusted.txt" 2>/dev/null
  osdmaptool "$dir/osdmap_before.bin" --adjust-crush-weight "$osd:$w" --test-map-pgs-dump-all --pool 2 \
    > "$dir/predicted.txt" 2>/dev/null
  epoch=$(ceph osd dump -f json | python3 -c 'import json,sys; print(json.load(sys.stdin)["epoch"])')
  local w_before
  w_before=$(ceph osd df -f json | python3 -c "import json,sys; print([n['crush_weight'] for n in json.load(sys.stdin)['nodes'] if n['id']==$osd][0])")
  ceph osd crush reweight "osd.$osd" "$w" >/dev/null
  python3 "$D/wait.py" 2 "$epoch"
  ceph pg dump pgs_brief -f json > "$dir/pgs_after.json" 2>/dev/null
  ceph osd df -f json > "$dir/osd_df_after.json"
  ceph osd getmap -o "$dir/osdmap_after.bin" 2>/dev/null
  printf '{"osd": %s, "w_before": %s, "w_after": %s, "epoch_before": %s}\n' "$osd" "$w_before" "$w" "$epoch" \
    > "$dir/action.json"
}

# w_vol = peso CRUSH do osd.4 lido no osdmap (16.16), como no E4
W_VOL=$(ceph osd df -f json | python3 -c "import json,sys; print([n['crush_weight'] for n in json.load(sys.stdin)['nodes'] if n['id']==4][0])")
act add 5 "$W_VOL"
act remove 0 0
echo "mini cluster: capturas em /out"
INNER
