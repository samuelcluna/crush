# crush

Reprodução e evolução experimental do artigo *CRUSH: controlled, scalable, decentralized placement of replicated data* (Weil, Brandt, Miller e Maltzahn, SC '06, DOI 10.1145/1188455.1188582), feita como projeto individual da disciplina Provisionamento e Orquestração de Infraestrutura.

O repositório guarda o código, os parâmetros, os resultados (CSVs e gráficos) e os materiais de referência. O texto do artigo é escrito fora daqui; só o PDF final entra em `paper/`.

## Pré-requisitos

Os experimentos locais (E1 a E3) precisam de:

- Linux x86_64;
- Docker, com o usuário no grupo `docker` (todo binário do Ceph roda dentro da imagem oficial, fixada pelo digest);
- GNU Make;
- git;
- [uv](https://docs.astral.sh/uv/), que instala o Python 3.12 e as dependências fixadas no `uv.lock`.

Nada do Ceph precisa estar instalado no sistema. A imagem usada é `quay.io/ceph/ceph:v19.2.7-20261009@sha256:3fc0a79f1c671f0e75be24ba77a4ab32227e5ea080e16dfc0840a1dc6c30bf7e` (Ceph 19.2.7, squid).

## Preparação

```
make setup
```

O alvo roda `uv sync --frozen`, baixa a imagem pelo digest e confere que `ceph --version` dentro dela é `ceph version 19.2.7 (9ec952b9f9668e9fa97e29a4c2b51e951674df2a) squid (stable)`.

## E1: distribuição dos dados (Seção 4.1 do artigo)

```
make e1
```

O E1 conta quantas réplicas cada OSD recebe e compara com o esperado por peso, N × R × wᵢ / W. Cada cenário é um único bucket do tipo testado, com 3 réplicas e N = 100000 entradas (x de 0 a 99999). Os 13 cenários estão em `params/e1.yaml`:

- uniform com 100 OSDs, só com pesos iguais;
- list, straw e straw2 com 100 OSDs, com pesos iguais e com pesos mistos (1,0 nos OSDs pares e 2,0 nos ímpares);
- tree com 64 OSDs, nos mesmos dois perfis. O Ceph 19.2.7 não monta bucket tree com mais de 64 itens (`num_nodes` é `__u8` em `src/crush/crush.h`), e o gerador recusa esses mapas antes de chamar o Docker;
- straw2 com 10 e 1000 OSDs, nos dois perfis.

Para cada cenário, o gerador escreve o mapa em texto com tunables jewel. O `crushtool` da imagem compila o mapa e calcula os mapeamentos com `--test --show-mappings`. Depois a análise aplica o teste χ² de aderência com α = 0,05.

Saídas em `results/e1/`:

- `<cenário>.csv`: peso, contagem observada e contagem esperada por OSD. O nome do cenário segue `<alg>-n<OSDs>-<hom|het>`, por exemplo `straw2-n100-het`;
- `e1_summary.csv`: χ², graus de liberdade, p-valor, veredito ("compatível" se p ≥ 0,05), razão entre variância observada e binomial, coeficiente de variação, razão máx/média e mapeamentos com menos de 3 OSDs;
- `e1_by_weight.csv`: média, mínimo e máximo da utilização normalizada Oᵢ / Eᵢ por valor de peso, que separa os OSDs leves dos pesados;
- `meta.json`: versão do Ceph, tunables lidos do mapa compilado, N, réplicas, intervalo de x, hash do arquivo de parâmetros, commit do git e hardware da máquina;
- `fig_e1_<cenário>.png` e `fig_e1_summary.png`: gráficos em PNG a 300 dpi e 3,4 × 2,5 polegadas, prontos para `\includegraphics[width=\linewidth]{...}`.

O mapeamento do CRUSH é determinístico: duas execuções com os mesmos parâmetros produzem CSVs idênticos byte a byte. Horário e commit ficam só no `meta.json`.

Para um teste rápido, com N = 1000 e dois cenários, use os parâmetros reduzidos e outro diretório de saída:

```
make e1 PARAMS_DIR=params/smoke RESULTS_DIR=/tmp/crush-smoke
```

## E2: movimentação de dados (Seção 4.2 do artigo)

```
make e2
```

O alvo roda o E2a, o E2b e o E2c (também disponíveis em separado, como `make e2a`). Os três medem quantas réplicas mudam de OSD quando o cluster muda, com 3 réplicas e N = 100000 entradas. A métrica principal é o movement factor: a fração de réplicas movidas dividida pelo mínimo teórico Δw / W, com W do maior dos dois sistemas. O valor 1 é o ótimo, como nas Figs. 5 e 6 do artigo. Cada CSV também traz a fração de entradas remapeadas e o fator calculado pela distância de variação total (`movement_factor_tv`).

### E2a: hierarquia de 7290 devices (Fig. 5)

A base é a hierarquia do artigo: 9 rows × 9 cabinets × 9 shelves × 10 devices, com 7290 devices e todos os buckets do tipo testado (tree, list, straw ou straw2). A regra é `chooseleaf` por shelf. O E2a adiciona ou remove 10, 30, 90, 270, 810, 2430 e 7290 devices, em shelves inteiras. As shelves novas entram em rodízio entre os cabinets. As removidas são sorteadas com o seed 20061111 (`params/common.yaml`), e o ponto 7290 da remoção sai do cluster dobrado. RUSH_P é emulado por uma root list com 729 shelves uniform. O RUSH_T é emulado em dois níveis (27 subárvores tree de 27 shelves), porque o Ceph 19.2.7 não monta bucket tree com mais de 64 itens. No gráfico, as duas emulações aparecem marcadas como emulação. Saídas em `results/e2a/`: `e2a.csv`, `meta.json` e `fig_e2a_fig5.png`.

### E2b: bucket isolado (Fig. 6)

É um único bucket com 4 a 64 itens de peso 1,0, que ganha ou perde um item. Há 11 séries: adição e remoção em uniform, tree, straw e straw2; adição e remoção na cabeça do list; remoção na cauda do list. A série `tree-add` vai só até 60 itens, porque com 64 a adição passaria do limite do tree. A adição em uniform é uma reconstrução do bucket, porque o Ceph 19.2.7 não faz adição incremental em uniform. Saídas em `results/e2b/`: `e2b.csv`, `meta.json` e `fig_e2b_fig6.png` (Y em escala log).

### Sub-experimento do E2a: sensibilidade à posição

`make e2a-pos` (que também roda dentro do `make e2`) acrescenta pontos ao E2a sem mudar as séries dele. Os pontos servem para explicar duas diferenças em relação à Fig. 5:

- no RUSH_P, a remoção das shelves mais antigas, na cauda da root list, com k = 10, 30 e 90 (no E2a, as shelves removidas são sorteadas);
- na hierarquia com list e com tree, uma shelf nova num cabinet fixo, `cab0-0`, `cab4-4` ou `cab8-8`, com k = 10 (no E2a, o rodízio põe a primeira shelf em `cab0-0`).

Saídas em `results/e2a_pos/`: `e2a_pos.csv`, com o mesmo esquema de movimentação mais `k`, `base_devices` e `position`, e `meta.json`.

### E2c: mudança de peso, straw contra straw2

O peso do osd.0 passa de 1,0 para 0,5, 1,5 ou 2,0. Isso é feito num bucket de 16 itens (pesos 1,0 e 2,0 alternados) e na hierarquia da Fig. 5. As séries são straw com `straw_calc_version 0` (o cálculo original), straw com `straw_calc_version 1` e straw2. Saídas em `results/e2c/`: `e2c.csv`, `e2c_diff.csv` (straw2 contra cada straw, em valor absoluto e relativo), `meta.json` e `fig_e2c.png` (dois painéis, 7,0 polegadas de largura, para `figure*`).

### Execução

Os CSVs do E2 são determinísticos, como os do E1. O E2a completo levou cerca de 3 min numa máquina de 12 CPUs, com até 4 containers em paralelo.

Teste rápido com parâmetros reduzidos:

```
make e2 PARAMS_DIR=params/smoke RESULTS_DIR=/tmp/crush-smoke
```

## E3: tempo de mapeamento (Seção 4.3 do artigo)

```
make e3
```

O alvo compila o harness (`make harness`) e roda o E3a e o E3b. Os tempos não vêm do `crushtool`, e sim de um programa em C, `harness/crush_bench.c`, compilado com o gcc da própria imagem pinada sobre o CRUSH do Ceph v19.2.7 vendorizado em `third_party/ceph-crush/` (commit `9ec952b9`, licença LGPL-2.1; `scripts/vendor_ceph_crush.sh` refaz a cópia e confere o commit da tag).

O mapa medido é o mesmo que o `crushtool` compila: gerador, `crushtool -c`, `crushtool --dump` e conversão para a entrada do harness. Antes de medir, o modo `map` do harness precisa reproduzir exatamente o `crushtool --test --show-mappings` de cada mapa nos primeiros 1000 x; se algum divergir, o E3 para.

### Como o tempo é medido

O tempo é medido dentro do harness. O workspace do CRUSH é inicializado uma vez, e só o laço de chamadas é cronometrado, com `clock_gettime(CLOCK_MONOTONIC)`. O início do processo, a leitura do mapa e a subida do container ficam fora da medição, então o overhead de inicialização não entra nos números. Cada ponto tem 1 repetição de aquecimento, descartada, e 10 repetições de 10⁶ chamadas. O CSV traz a média e o desvio padrão (ddof = 1) do tempo por chamada. As medições rodam em sequência, um container por vez, para uma não interferir na outra.

### E3a: tempo por tamanho de cluster (Fig. 7)

Hierarquias de buckets com 8 itens, com folhas uniform e 64, 512, 4096 e 32768 devices; 3 réplicas e regra `chooseleaf` por folha. As séries são CRUSH tree, list, straw e straw2, mais as emulações de RUSH_P (root list) e RUSH_T (em dois níveis, por causa do limite de 64 itens do tree). O harness mede `crush_do_rule`. Saídas em `results/e3a/`: `e3a.csv`, `e3a_reps.csv` (cada repetição, com o aquecimento), `meta.json` (com a versão do gcc, as flags e o sha256 do binário) e `fig_e3a_fig7.png`.

### E3b: tempo de c(r, x) por tamanho de bucket (Fig. 8)

Um único bucket com 4 a 40 itens, de cada tipo (uniform, tree, list, straw e straw2), com 1 réplica. O harness mede `crush_bucket_choose`, que é o c(r, x) da implementação atual; a interpretação da regra fica de fora. Saídas em `results/e3b/`: `e3b.csv`, `e3b_reps.csv`, `meta.json` e `fig_e3b_fig8.png`.

Os tempos dependem da máquina. A comparação com o artigo é de forma das curvas, não de valores absolutos. Num Intel i7-9750H com 12 CPUs, o `make e3` completo levou cerca de 52 min; só a série RUSH_P com 32768 devices respondeu por cerca de 34 min (cerca de 184 µs por mapeamento).

## E4: validação num cluster real (Magalu Cloud)

O E4 confere se a fração de PGs remapeados prevista a partir do mapa do cluster bate com a observada, PG a PG, e mede o tempo e os bytes do rebalanceamento. O cluster tem 3 VMs (2 vCPU, 4 GB, Ubuntu 24.04) na região br-se1 (zona br-se1-a), cada uma com 2 volumes NVMe de 20 GB. Ele roda Ceph 19.2.7 instalado com cephadm, com a mesma imagem dos experimentos locais. São 5 OSDs ativos e o osd.5 de reserva, com peso CRUSH 0. O pool `rbd` tem 128 PGs, 3 réplicas e 5 GiB de dados, com o balancer e o autoscaler desligados.

A infraestrutura custa cerca de R$ 0,48 por hora enquanto estiver de pé (3 VMs BV2-4-20 e 6 volumes, preços de outubro de 2026). Destrua tudo ao fim de cada sessão.

### Pré-requisitos

Além dos pré-requisitos dos experimentos locais:

- Terraform 1.11 ou mais novo no PATH;
- OpenSSH, com um par de chaves SSH. A chave privada fica carregada no agente (`ssh-add ~/.ssh/id_ed25519`), e a pública vai para as VMs;
- uma conta na Magalu Cloud com API key;
- o Ansible vem do grupo `infra` do `uv.lock` (`uv sync --group infra`).

### Variáveis de ambiente

A API key nunca vai para arquivo nem para o git. Ela só entra pela variável `TF_VAR_api_key`, por exemplo a partir de um arquivo fora do repositório:

```
source ~/.config/crush/mgc.env              # exporta TF_VAR_api_key
export TF_VAR_admin_cidr="<seu IP público>/32"   # único IP liberado para SSH
export TF_VAR_ssh_public_key_path=~/.ssh/id_ed25519.pub
```

### Sessão de nuvem, na ordem

```
make infra-catalog                          # opcional: confere os nomes do catálogo (só data sources)
make infra-up CONFIRM=yes                   # cria VMs, volumes e IPs; mostra os IPs no fim
make inventory                              # infra/ansible/inventory.ini (não versionado)
make ceph-install                           # cephadm, OSDs, pool rbd e 5 GiB de dados
make e4 SESSION=<id>                        # 3 ciclos de adição, remoção e restauração (REPS=3)
make e4c SESSION=<id>                       # E4(c): straw contra straw2 com reweight do osd.2
make e4-analyze SESSION=<id>                # results/e4/*.csv, meta.json e PNGs (inclui fig_e4c.png)
make infra-down CONFIRM=yes                 # destrói tudo
make infra-check                            # falha se ainda houver recurso no estado do Terraform
```

`infra-up` e `infra-down` recusam rodar sem `CONFIRM=yes`. `infra-up` também recusa sem `TF_VAR_api_key`. Ao fim de cada sessão, destrua a infraestrutura com `make infra-down CONFIRM=yes`, rode `make infra-check` e confira no console da Magalu que não sobrou VM, volume nem IP público.

### Nota: 400 intermitente na API da br-se1 (S-70, S-72)

Na br-se1, a API da Magalu devolve de vez em quando um 400 em leituras (GET) de recursos que existem. Um `make infra-up` que cria tudo de uma vez pode parar no meio, e um destroy com refresh pode falhar antes de apagar qualquer coisa. Os alvos do Makefile continuam como estão (S-73). O procedimento abaixo funcionou no apply de 2026-11-26 e no destroy de 2026-11-28. Ele é rodado à mão, com as mesmas variáveis de ambiente:

```
terraform -chdir=infra/terraform init -input=false
# apply em etapas, uma de cada vez, sempre com -parallelism=1 (S-70)
terraform -chdir=infra/terraform apply -input=false -parallelism=1 -target=mgc_ssh_keys.lab -target=mgc_network_security_groups.lab -target=mgc_network_security_groups_rules.egress -target=mgc_network_security_groups_rules.ssh_admin
terraform -chdir=infra/terraform apply -input=false -parallelism=1 -target=mgc_network_public_ips.node
terraform -chdir=infra/terraform apply -input=false -parallelism=1 -target=mgc_virtual_machine_instances.node
terraform -chdir=infra/terraform apply -input=false -parallelism=1 -target=mgc_network_security_groups_rules.ceph_internal -target=mgc_block_storage_volumes.osd
terraform -chdir=infra/terraform apply -input=false -parallelism=1 -target=mgc_block_storage_volume_attachment.osd -target=mgc_network_public_ips_attach.node
terraform -chdir=infra/terraform apply -input=false -parallelism=1
```

Se uma etapa falhar antes de criar algo, repita o mesmo comando com `-refresh=false` (S-72). Se falhar depois de criar um recurso que ficou fora do state, pegue o id no console e traga o recurso de volta com import, por exemplo:

```
terraform -chdir=infra/terraform import -input=false 'mgc_virtual_machine_instances.node[1]' <id>
terraform -chdir=infra/terraform import -input=false 'mgc_block_storage_volumes.osd[4]' <id>
```

Depois repita a etapa com `-refresh=false`. O plano não pode propor substituir nem destruir o recurso importado. O `mgc_block_storage_volume_attachment` não tem import no provider 0.56.0: se o órfão for um attachment, desanexe o volume no console, sem apagá-lo, e repita a etapa 5.

Para destruir, use `-refresh=false` já na primeira tentativa (S-72). Com refresh, o destroy de 2026-11-28 falhou várias vezes num 400 de leitura; sem refresh, passou de primeira:

```
terraform -chdir=infra/terraform destroy -input=false -parallelism=1 -refresh=false
make infra-check
```

### O que o E4 mede

Cada ciclo faz três passos:

- (a) adição: o peso CRUSH do osd.5 vai de 0 ao peso de um volume;
- (b) remoção: o peso do osd.0 vai a 0;
- (c) restauração, que não é medida.

Antes de cada ação medida, o orquestrador confere a saúde do cluster, o balancer desligado e a ausência de upmap e pg_temp. Ele baixa o osdmap e prevê os up sets com o `osdmaptool` da imagem local, sem `--mark-up-in`. Depois roda o `ceph osd crush reweight` e consulta o cluster até três condições valerem juntas: epoch novo, todos os PGs `active+clean` e up sets iguais aos do osdmap atual.

A checagem de saúde aceita `HEALTH_OK` e também `HEALTH_WARN` quando o único aviso é `BLUESTORE_SLOW_OP_ALERT` (S-71). Esse aviso apareceu nos volumes de bloco da Magalu durante as duas sessões. Qualquer outro aviso, `HEALTH_WARN` sem checks ou `HEALTH_ERR` aborta a ação. O aviso tolerado fica registrado em `health_warnings_tolerated`, no `action.json`.

Entre uma consulta e outra há uma pausa nominal de 5 s, mas cada amostra também faz três leituras por SSH com `cephadm shell` e roda o `osdmaptool` local. Nos `poll.csv` da sessão 2026-11-27, o intervalo efetivo entre amostras foi de 14 a 16 s, e a primeira amostra saiu de 7 a 9 s depois do início da ação. Na prática, o tempo de rebalanceamento tem resolução de cerca de 15 s: a diferença entre repetições da mesma ação (por exemplo, 52,5 s contra 66,1 s na adição) cabe num passo de amostragem e não deve ser lida como variação do rebalanceamento.

O E4(c) (`make e4c SESSION=<id>`) roda na mesma sessão, depois dos ciclos. Ele troca o algoritmo dos 3 hosts para straw, faz o reweight do osd.2 para metade do peso e de volta, repete tudo com straw2 e compara as frações remapeadas em `fig_e4c.png`.

Os dados brutos ficam em `results/e4/raw/<sessão>/<ação>-<rep>/`: osdmap, crushmap, `pgs_brief`, `osd df`, `ceph -s`, `osd tree`, a previsão, o `poll.csv` e o `action.json`. Esses arquivos são versionados.

Procedência do código da sessão 2026-11-27: os ciclos do E4 rodaram no commit `acfad77`, e o E4(c) e o `make e4-analyze` rodaram em `15e3adb`. O `git_commit` do `results/e4/raw/2026-11-27/meta.json` é `15e3adb`, porque o `e4-analyze` regrava esse arquivo. Fora de `results/`, os dois commits têm o mesmo código (`git diff acfad77 15e3adb -- . ':!results'` vem vazio), então os ciclos e o E4(c) usaram o mesmo código.

## Reprodução de E1 a E3

```
make reproduce
```

Num clone novo, com os pré-requisitos instalados, esse comando faz o `make setup` e roda `make e1`, `make e2`, `make e3` e `make manifest`, sem passo manual. O `make manifest` grava `results/figures_manifest.csv`, com sha256, tamanho em pixels e dpi de cada PNG. Ele sobrescreve `results/`. Os CSVs de E1 e E2 saem idênticos aos versionados; os tempos do E3 variam de máquina para máquina. Para um teste rápido: `make reproduce PARAMS_DIR=params/smoke RESULTS_DIR=/tmp/crush-smoke`.

## Testes

```
make test          # unitários, sem Docker
make test-docker   # integração, com a imagem do Ceph
```

## Estrutura

- `src/crushrepro/`: pacote Python (geração de mapas, execução no container do Ceph, métricas e gráficos).
- `params/`: parâmetros versionados de cada experimento; `params/smoke/` tem versões reduzidas para os testes.
- `results/`: CSVs, `meta.json` e PNGs de cada experimento.
- `tests/`: testes unitários e de integração (pytest).
- `references/`: o artigo original (`weil-sc06.pdf`) e a proposta enviada ao professor.
