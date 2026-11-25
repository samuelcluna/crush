#!/usr/bin/env bash
# Vendoriza o CRUSH do Ceph v19.2.7 em third_party/ceph-crush/ para o harness do E3 (S-12).
# Confere com git ls-remote que a tag aponta para o commit esperado e baixa os arquivos
# por esse commit. Uso: scripts/vendor_ceph_crush.sh  (a partir da raiz do repositório)
set -euo pipefail

REPO_URL="https://github.com/ceph/ceph"
TAG="v19.2.7"
COMMIT="9ec952b9f9668e9fa97e29a4c2b51e951674df2a"
RAW="https://raw.githubusercontent.com/ceph/ceph/${COMMIT}"
DEST="third_party/ceph-crush"

actual="$(git ls-remote "${REPO_URL}" "refs/tags/${TAG}^{}" | cut -f1)"
if [[ "${actual}" != "${COMMIT}" ]]; then
  echo "a tag ${TAG} aponta para '${actual}', esperado ${COMMIT}" >&2
  exit 1
fi

mkdir -p "${DEST}/crush" "${DEST}/include"
for f in crush.c crush.h mapper.c mapper.h hash.c hash.h builder.c builder.h crush_compat.h crush_ln_table.h; do
  curl -fsSL "${RAW}/src/crush/${f}" -o "${DEST}/crush/${f}"
done
curl -fsSL "${RAW}/src/include/int_types.h" -o "${DEST}/include/int_types.h"
curl -fsSL "${RAW}/COPYING-LGPL2.1" -o "${DEST}/COPYING.LGPL-2.1"
: > "${DEST}/include/acconfig.h"   # vazio: só existe para compilar fora da árvore do Ceph

cat > "${DEST}/SOURCE" <<SRC
Origem: ${REPO_URL}
Tag: ${TAG}
Commit: ${COMMIT}
Arquivos: src/crush/{crush,mapper,hash,builder}.{c,h}, src/crush/crush_compat.h, src/crush/crush_ln_table.h,
          src/include/int_types.h, COPYING-LGPL2.1 (como COPYING.LGPL-2.1); include/acconfig.h é vazio.
Baixado em: $(date -u +%Y-%m-%d)
Licença: LGPL-2.1 (ver COPYING.LGPL-2.1)
SRC

( cd "${DEST}" && find crush include -type f | LC_ALL=C sort | xargs sha256sum > SHA256SUMS )
echo "vendorizado em ${DEST} (commit ${COMMIT})"
