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
