#ifndef JN_RUNTIME_H
#define JN_RUNTIME_H

#include <stdbool.h>
#include <stdint.h>

void jn_runtime_init(void);
void jn_runtime_trap(const char *message);

int64_t jn_i64_add(int64_t a, int64_t b);
int64_t jn_i64_sub(int64_t a, int64_t b);
int64_t jn_i64_mul(int64_t a, int64_t b);
int64_t jn_i64_neg(int64_t a);
int64_t jn_i64_div(int64_t a, int64_t b);
int64_t jn_i64_mod(int64_t a, int64_t b);

void jn_print_str(const char *value);
void jn_print_i64(int64_t value);
void jn_print_bool(bool value);

int64_t jn_read_int(void);
int64_t jn_random(int64_t min_val, int64_t max_val);

#endif /* JN_RUNTIME_H */
