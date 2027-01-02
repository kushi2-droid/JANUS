#include "jn_runtime.h"

#include <ctype.h>
#include <errno.h>
#include <inttypes.h>
#include <limits.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static uint64_t jn_rng_state = 0;

static uint64_t jn_rng_next_u64(void) {
    uint64_t x = jn_rng_state;
    if (x == 0) {
        x = UINT64_C(0x9e3779b97f4a7c15);
    }
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    jn_rng_state = x;
    return x * UINT64_C(0x2545f4914f6cdd1d);
}

void jn_runtime_init(void) {
    uint64_t seed = (uint64_t)time(NULL);
    seed ^= ((uint64_t)clock()) << 17;
    seed ^= (uint64_t)(uintptr_t)&seed;
    if (seed == 0) {
        seed = UINT64_C(0x9e3779b97f4a7c15);
    }
    jn_rng_state = seed;
    /* Warm up the generator once so low-entropy time bits spread well. */
    (void)jn_rng_next_u64();
}

void jn_runtime_trap(const char *message) {
    fprintf(stderr, "runtime error: %s\n", message);
    fflush(stderr);
    exit(1);
}

int64_t jn_i64_add(int64_t a, int64_t b) {
    if ((b > 0 && a > INT64_MAX - b) || (b < 0 && a < INT64_MIN - b)) {
        jn_runtime_trap("integer overflow in '+'");
    }
    return a + b;
}

int64_t jn_i64_sub(int64_t a, int64_t b) {
    if ((b > 0 && a < INT64_MIN + b) || (b < 0 && a > INT64_MAX + b)) {
        jn_runtime_trap("integer overflow in '-'");
    }
    return a - b;
}

int64_t jn_i64_mul(int64_t a, int64_t b) {
    if (a == 0 || b == 0) {
        return 0;
    }
    if (a > 0) {
        if (b > 0) {
            if (a > INT64_MAX / b) {
                jn_runtime_trap("integer overflow in '*'");
            }
        } else {
            if (b < INT64_MIN / a) {
                jn_runtime_trap("integer overflow in '*'");
            }
        }
    } else {
        if (b > 0) {
            if (a < INT64_MIN / b) {
                jn_runtime_trap("integer overflow in '*'");
            }
        } else {
            if (a < INT64_MAX / b) {
                jn_runtime_trap("integer overflow in '*'");
            }
        }
    }
    return a * b;
}

int64_t jn_i64_neg(int64_t a) {
    if (a == INT64_MIN) {
        jn_runtime_trap("integer overflow in unary '-'");
    }
    return -a;
}

int64_t jn_i64_div(int64_t a, int64_t b) {
    if (b == 0) {
        jn_runtime_trap("division by zero");
    }
    if (a == INT64_MIN && b == -1) {
        jn_runtime_trap("integer overflow in '/'");
    }
    return a / b;
}

int64_t jn_i64_mod(int64_t a, int64_t b) {
    if (b == 0) {
        jn_runtime_trap("modulo by zero");
    }
    if (a == INT64_MIN && b == -1) {
        jn_runtime_trap("integer overflow in '%'");
    }
    return a % b;
}

void jn_print_str(const char *value) {
    puts(value);
    fflush(stdout);
}

void jn_print_i64(int64_t value) {
    printf("%" PRId64 "\n", value);
    fflush(stdout);
}

void jn_print_i32(int32_t value) {
    printf("%" PRId32 "\n", value);
    fflush(stdout);
}

void jn_print_u8(uint8_t value) {
    printf("%" PRIu8 "\n", value);
    fflush(stdout);
}

void jn_print_f64(double value) {
    printf("%.15g\n", value);
    fflush(stdout);
}

void jn_print_f32(float value) {
    printf("%.7g\n", (double)value);
    fflush(stdout);
}

void jn_print_char(uint32_t value) {
    if (value <= 0x7FU) {
        fputc((int)value, stdout);
    } else if (value <= 0x7FFU) {
        fputc((int)(0xC0U | (value >> 6)), stdout);
        fputc((int)(0x80U | (value & 0x3FU)), stdout);
    } else if (value <= 0xFFFFU) {
        fputc((int)(0xE0U | (value >> 12)), stdout);
        fputc((int)(0x80U | ((value >> 6) & 0x3FU)), stdout);
        fputc((int)(0x80U | (value & 0x3FU)), stdout);
    } else if (value <= 0x10FFFFU) {
        fputc((int)(0xF0U | (value >> 18)), stdout);
        fputc((int)(0x80U | ((value >> 12) & 0x3FU)), stdout);
        fputc((int)(0x80U | ((value >> 6) & 0x3FU)), stdout);
        fputc((int)(0x80U | (value & 0x3FU)), stdout);
    } else {
        jn_runtime_trap("invalid Unicode scalar value in char");
    }
    fputc('\n', stdout);
    fflush(stdout);
}

double jn_to_f64(int64_t value) {
    return (double)value;
}

int64_t jn_to_i64(double value) {
    if (!isfinite(value)) {
        jn_runtime_trap("to_i64 failed: value is NaN or infinite");
    }
    /* Upper exclusive bound 2^63 is exact in IEEE-754 double. */
    if (value < -9223372036854775808.0 || value >= 9223372036854775808.0) {
        jn_runtime_trap("to_i64 failed: value out of i64 range");
    }
    return (int64_t)value;
}

int32_t jn_i64_to_i32(int64_t value) {
    if (value < INT32_MIN || value > INT32_MAX) {
        jn_runtime_trap("to_i32 failed: value out of i32 range");
    }
    return (int32_t)value;
}

uint8_t jn_i64_to_u8(int64_t value) {
    if (value < 0 || value > 255) {
        jn_runtime_trap("to_u8 failed: value out of u8 range (0..255)");
    }
    return (uint8_t)value;
}

float jn_f64_to_f32(double value) {
    return (float)value;
}

int32_t jn_i32_add(int32_t a, int32_t b) {
    return jn_i64_to_i32((int64_t)a + (int64_t)b);
}

int32_t jn_i32_sub(int32_t a, int32_t b) {
    return jn_i64_to_i32((int64_t)a - (int64_t)b);
}

int32_t jn_i32_mul(int32_t a, int32_t b) {
    return jn_i64_to_i32((int64_t)a * (int64_t)b);
}

int32_t jn_i32_neg(int32_t a) {
    return jn_i64_to_i32(-(int64_t)a);
}

int32_t jn_i32_div(int32_t a, int32_t b) {
    if (b == 0) {
        jn_runtime_trap("division by zero");
    }
    if (a == INT32_MIN && b == -1) {
        jn_runtime_trap("integer overflow in '/'");
    }
    return a / b;
}

int32_t jn_i32_mod(int32_t a, int32_t b) {
    if (b == 0) {
        jn_runtime_trap("modulo by zero");
    }
    if (a == INT32_MIN && b == -1) {
        jn_runtime_trap("integer overflow in '%'");
    }
    return a % b;
}

uint8_t jn_u8_add(uint8_t a, uint8_t b) {
    return jn_i64_to_u8((int64_t)a + (int64_t)b);
}

uint8_t jn_u8_sub(uint8_t a, uint8_t b) {
    return jn_i64_to_u8((int64_t)a - (int64_t)b);
}

uint8_t jn_u8_mul(uint8_t a, uint8_t b) {
    return jn_i64_to_u8((int64_t)a * (int64_t)b);
}

uint8_t jn_u8_div(uint8_t a, uint8_t b) {
    if (b == 0) {
        jn_runtime_trap("division by zero");
    }
    return (uint8_t)(a / b);
}

uint8_t jn_u8_mod(uint8_t a, uint8_t b) {
    if (b == 0) {
        jn_runtime_trap("modulo by zero");
    }
    return (uint8_t)(a % b);
}

bool jn_is_digit(uint32_t value) {
    return value >= (uint32_t)'0' && value <= (uint32_t)'9';
}

int64_t jn_char_to_i64(uint32_t value) {
    return (int64_t)value;
}

void jn_print_bool(bool value) {
    puts(value ? "true" : "false");
    fflush(stdout);
}

int64_t jn_read_int(void) {
    char buf[128];
    if (fgets(buf, (int)sizeof(buf), stdin) == NULL) {
        jn_runtime_trap("read_int failed: unexpected end of input");
    }

    char *p = buf;
    while (*p != '\0' && isspace((unsigned char)*p)) {
        p++;
    }
    if (*p == '\0') {
        jn_runtime_trap("read_int failed: empty input");
    }

    errno = 0;
    char *end = NULL;
    long long parsed = strtoll(p, &end, 10);
    if (end == p) {
        jn_runtime_trap("read_int failed: expected an integer");
    }
    if (errno == ERANGE || parsed < INT64_MIN || parsed > INT64_MAX) {
        jn_runtime_trap("read_int failed: integer out of i64 range");
    }
    while (*end != '\0' && isspace((unsigned char)*end)) {
        end++;
    }
    if (*end != '\0') {
        jn_runtime_trap("read_int failed: unexpected characters after integer");
    }
    return (int64_t)parsed;
}

int64_t jn_random(int64_t min_val, int64_t max_val) {
    if (min_val > max_val) {
        jn_runtime_trap("random failed: min is greater than max");
    }
    if (jn_rng_state == 0) {
        jn_runtime_init();
    }
    uint64_t span = (uint64_t)max_val - (uint64_t)min_val;
    if (span == UINT64_MAX) {
        uint64_t r = jn_rng_next_u64();
        return (int64_t)((uint64_t)min_val + r);
    }
    uint64_t range = span + 1U;
    uint64_t limit = UINT64_MAX - (UINT64_MAX % range);
    uint64_t r = 0;
    do {
        r = jn_rng_next_u64();
    } while (r >= limit);
    return (int64_t)((uint64_t)min_val + (r % range));
}

int64_t jn_abs_i64(int64_t value) {
    if (value == INT64_MIN) {
        jn_runtime_trap("integer overflow in abs_i64");
    }
    return value < 0 ? -value : value;
}

int64_t jn_min_i64(int64_t a, int64_t b) {
    return a < b ? a : b;
}

int64_t jn_max_i64(int64_t a, int64_t b) {
    return a > b ? a : b;
}

double jn_sqrt(double x) {
    return sqrt(x);
}

double jn_pow(double base, double exp) {
    return pow(base, exp);
}

double jn_floor(double x) {
    return floor(x);
}

double jn_ceil(double x) {
    return ceil(x);
}
