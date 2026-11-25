/*
 * crush_bench: harness do E3 (S-12) sobre o CRUSH do Ceph v19.2.7 vendorizado.
 *
 *   crush_bench map          <input> --replicas R --min-x A --max-x B
 *       uma linha por x: "x <x> [a,b,c]"
 *   crush_bench bench-rule   <input> --replicas R --n N --reps K --warmup W
 *   crush_bench bench-bucket <input> --bucket <id> --n N --reps K --warmup W
 *       uma linha por execução: "rep <i> warmup <0|1> n <N> elapsed_ns <t> chk <soma>"
 *
 * A entrada vem de crushrepro.harness.dump_to_input. O mapa é montado com a API de
 * builder.h; o workspace é inicializado uma vez; só o laço de chamadas é cronometrado
 * (CLOCK_MONOTONIC). O início do processo, a leitura do mapa e o container ficam fora.
 *
 * mapper.c é incluído para dar acesso à função estática crush_bucket_choose.
 */
#define _GNU_SOURCE
#include "crush/mapper.c"
#include "crush/builder.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <limits.h>

static void die(const char *msg)
{
	fprintf(stderr, "crush_bench: %s\n", msg);
	exit(2);
}

static struct crush_map *load_map(const char *path, int *max_devices)
{
	FILE *f = fopen(path, "r");
	if (!f)
		die("não consegui abrir a entrada");
	struct crush_map *m = crush_create();
	if (!m)
		die("crush_create falhou");
	char *line = NULL;
	size_t cap = 0;
	struct crush_rule *rule = NULL;
	int rule_id = -1, rule_steps = 0, step_pos = 0;

	while (getline(&line, &cap, f) > 0) {
		char *p = line;
		int consumed;
		if (strncmp(p, "tunables ", 9) == 0) {
			int t[8];
			if (sscanf(p + 9, "%d %d %d %d %d %d %d %d", &t[0], &t[1], &t[2], &t[3],
				   &t[4], &t[5], &t[6], &t[7]) != 8)
				die("linha tunables inválida");
			m->choose_local_tries = t[0];
			m->choose_local_fallback_tries = t[1];
			m->choose_total_tries = t[2];
			m->chooseleaf_descend_once = t[3];
			m->chooseleaf_vary_r = t[4];
			m->chooseleaf_stable = t[5];
			m->straw_calc_version = t[6];
			m->allowed_bucket_algs = t[7];
		} else if (strncmp(p, "max_devices ", 12) == 0) {
			*max_devices = atoi(p + 12);
		} else if (strncmp(p, "bucket ", 7) == 0) {
			int id, alg, hash, type, size;
			if (sscanf(p + 7, "%d %d %d %d %d%n", &id, &alg, &hash, &type, &size, &consumed) != 5)
				die("linha bucket inválida");
			p += 7 + consumed;
			int *items = malloc(sizeof(int) * (size ? size : 1));
			int *weights = malloc(sizeof(int) * (size ? size : 1));
			for (int i = 0; i < size; i++) {
				if (sscanf(p, " %d:%d%n", &items[i], &weights[i], &consumed) != 2)
					die("item de bucket inválido");
				p += consumed;
			}
			struct crush_bucket *b = crush_make_bucket(m, alg, hash, type, size, items, weights);
			if (!b)
				die("crush_make_bucket falhou");
			int idout;
			if (crush_add_bucket(m, id, b, &idout) < 0 || idout != id)
				die("crush_add_bucket falhou");
			free(items);
			free(weights);
		} else if (strncmp(p, "rule ", 5) == 0) {
			if (sscanf(p + 5, "%d %d", &rule_id, &rule_steps) != 2)
				die("linha rule inválida");
			rule = crush_make_rule(rule_steps, 1 /* replicated */);
			step_pos = 0;
		} else if (strncmp(p, "step ", 5) == 0) {
			int op, a1, a2;
			if (!rule || sscanf(p + 5, "%d %d %d", &op, &a1, &a2) != 3)
				die("linha step inválida");
			crush_rule_set_step(rule, step_pos++, op, a1, a2);
			if (step_pos == rule_steps) {
				if (crush_add_rule(m, rule, rule_id) != rule_id)
					die("crush_add_rule falhou");
				rule = NULL;
			}
		}
	}
	free(line);
	fclose(f);
	crush_finalize(m);
	return m;
}

static long arg_long(int argc, char **argv, const char *name, long fallback)
{
	for (int i = 3; i + 1 < argc; i++)
		if (strcmp(argv[i], name) == 0)
			return strtol(argv[i + 1], NULL, 10);
	if (fallback == LONG_MIN)
		die("argumento obrigatório ausente");
	return fallback;
}

static long long now_ns(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (long long)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

int main(int argc, char **argv)
{
	if (argc < 3)
		die("uso: crush_bench {map|bench-rule|bench-bucket} <input> [opções]");
	const char *mode = argv[1];
	int max_devices = 0;
	struct crush_map *m = load_map(argv[2], &max_devices);
	if (max_devices < m->max_devices)
		max_devices = m->max_devices;

	__u32 *weights = malloc(sizeof(__u32) * (max_devices ? max_devices : 1));
	for (int i = 0; i < max_devices; i++)
		weights[i] = 0x10000;

	if (strcmp(mode, "map") == 0) {
		int replicas = (int)arg_long(argc, argv, "--replicas", LONG_MIN);
		long x_min = arg_long(argc, argv, "--min-x", LONG_MIN);
		long x_max = arg_long(argc, argv, "--max-x", LONG_MIN);
		void *cwin = malloc(crush_work_size(m, replicas));
		crush_init_workspace(m, cwin);
		int *result = malloc(sizeof(int) * replicas);
		for (long x = x_min; x <= x_max; x++) {
			int n = crush_do_rule(m, 0, (int)x, result, replicas, weights, max_devices, cwin, NULL);
			printf("x %ld [", x);
			for (int i = 0; i < n; i++)
				printf(i ? ",%d" : "%d", result[i]);
			printf("]\n");
		}
		return 0;
	}

	long n = arg_long(argc, argv, "--n", LONG_MIN);
	long reps = arg_long(argc, argv, "--reps", LONG_MIN);
	long warmup = arg_long(argc, argv, "--warmup", 0);

	if (strcmp(mode, "bench-rule") == 0) {
		int replicas = (int)arg_long(argc, argv, "--replicas", LONG_MIN);
		void *cwin = malloc(crush_work_size(m, replicas));
		crush_init_workspace(m, cwin);
		int *result = malloc(sizeof(int) * replicas);
		for (long rep = 0; rep < warmup + reps; rep++) {
			unsigned long long chk = 0;
			long long t0 = now_ns();
			for (long x = 0; x < n; x++) {
				int got = crush_do_rule(m, 0, (int)x, result, replicas, weights, max_devices, cwin, NULL);
				chk += (unsigned long long)got + (unsigned long long)(unsigned)result[0];
			}
			long long elapsed = now_ns() - t0;
			printf("rep %ld warmup %d n %ld elapsed_ns %lld chk %llu\n", rep, rep < warmup, n, elapsed, chk);
		}
		return 0;
	}

	if (strcmp(mode, "bench-bucket") == 0) {
		int bucket_id = (int)arg_long(argc, argv, "--bucket", LONG_MIN);
		int idx = -1 - bucket_id;
		if (idx < 0 || idx >= m->max_buckets || !m->buckets[idx])
			die("bucket inexistente");
		void *cwin = malloc(crush_work_size(m, 1));
		crush_init_workspace(m, cwin);
		const struct crush_bucket *b = m->buckets[idx];
		struct crush_work_bucket *work = ((struct crush_work *)cwin)->work[idx];
		for (long rep = 0; rep < warmup + reps; rep++) {
			unsigned long long chk = 0;
			long long t0 = now_ns();
			for (long x = 0; x < n; x++)
				chk += (unsigned long long)(unsigned)crush_bucket_choose(b, work, (int)x, 0, NULL, 0);
			long long elapsed = now_ns() - t0;
			printf("rep %ld warmup %d n %ld elapsed_ns %lld chk %llu\n", rep, rep < warmup, n, elapsed, chk);
		}
		return 0;
	}
	die("modo desconhecido");
	return 2;
}
