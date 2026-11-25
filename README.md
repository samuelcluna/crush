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

### E2c: mudança de peso, straw contra straw2

O peso do osd.0 passa de 1,0 para 0,5, 1,5 ou 2,0. Isso é feito num bucket de 16 itens (pesos 1,0 e 2,0 alternados) e na hierarquia da Fig. 5. As séries são straw com `straw_calc_version 0` (o cálculo original), straw com `straw_calc_version 1` e straw2. Saídas em `results/e2c/`: `e2c.csv`, `e2c_diff.csv` (straw2 contra cada straw, em valor absoluto e relativo), `meta.json` e `fig_e2c.png` (dois painéis, 7,0 polegadas de largura, para `figure*`).

### Execução

Os CSVs do E2 são determinísticos, como os do E1. O E2a completo levou cerca de 3 min numa máquina de 12 CPUs, com até 4 containers em paralelo.

Teste rápido com parâmetros reduzidos:

```
make e2 PARAMS_DIR=params/smoke RESULTS_DIR=/tmp/crush-smoke
```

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
