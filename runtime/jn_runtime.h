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
void jn_print_i32(int32_t value);
void jn_print_u8(uint8_t value);
void jn_print_f64(double value);
void jn_print_f32(float value);
void jn_print_char(uint32_t value);
void jn_print_bool(bool value);

double jn_to_f64(int64_t value);
int64_t jn_to_i64(double value);
int32_t jn_i64_to_i32(int64_t value);
uint8_t jn_i64_to_u8(int64_t value);
float jn_f64_to_f32(double value);

int32_t jn_i32_add(int32_t a, int32_t b);
int32_t jn_i32_sub(int32_t a, int32_t b);
int32_t jn_i32_mul(int32_t a, int32_t b);
int32_t jn_i32_neg(int32_t a);
int32_t jn_i32_div(int32_t a, int32_t b);
int32_t jn_i32_mod(int32_t a, int32_t b);

uint8_t jn_u8_add(uint8_t a, uint8_t b);
uint8_t jn_u8_sub(uint8_t a, uint8_t b);
uint8_t jn_u8_mul(uint8_t a, uint8_t b);
uint8_t jn_u8_div(uint8_t a, uint8_t b);
uint8_t jn_u8_mod(uint8_t a, uint8_t b);
bool jn_is_digit(uint32_t value);
int64_t jn_char_to_i64(uint32_t value);

int64_t jn_read_int(void);
int64_t jn_random(int64_t min_val, int64_t max_val);

int64_t jn_abs_i64(int64_t value);
int64_t jn_min_i64(int64_t a, int64_t b);
int64_t jn_max_i64(int64_t a, int64_t b);
double jn_sqrt(double x);
double jn_pow(double base, double exp);
double jn_floor(double x);
double jn_ceil(double x);

#endif /* JN_RUNTIME_H */
