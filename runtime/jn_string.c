#include "jn_string.h"
#include "jn_runtime.h"

#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>

static void jn_string_drop(void *raw) {
    JnString *s = (JnString *)raw;
    if (s->data != NULL) {
        jn_mem_free(s->data);
        s->data = NULL;
    }
    s->len = 0U;
}

JnString *jn_string_from_bytes(const char *bytes, size_t len) {
    if (len == SIZE_MAX) {
        jn_runtime_trap("string length overflow");
    }
    JnString *s = (JnString *)jn_arc_alloc(sizeof(JnString), jn_string_drop);
    s->data = (char *)jn_mem_alloc(len + 1U);
    if (len > 0U && bytes != NULL) {
        memcpy(s->data, bytes, len);
    }
    s->data[len] = '\0';
    s->len = len;
    return s;
}

JnString *jn_string_from_cstr(const char *cstr) {
    if (cstr == NULL) {
        return jn_string_from_bytes("", 0U);
    }
    return jn_string_from_bytes(cstr, strlen(cstr));
}

JnString *jn_string_concat(const JnString *a, const JnString *b) {
    if (a == NULL || b == NULL) {
        jn_runtime_trap("internal error: null String in concatenation");
    }
    if (b->len == SIZE_MAX || a->len > SIZE_MAX - b->len - 1U) {
        jn_runtime_trap("string length overflow");
    }
    size_t total = a->len + b->len;
    JnString *out = (JnString *)jn_arc_alloc(sizeof(JnString), jn_string_drop);
    out->data = (char *)jn_mem_alloc(total + 1U);
    if (a->len > 0U) {
        memcpy(out->data, a->data, a->len);
    }
    if (b->len > 0U) {
        memcpy(out->data + a->len, b->data, b->len);
    }
    out->data[total] = '\0';
    out->len = total;
    return out;
}

JnString *jn_string_from_i64(int64_t value) {
    char buf[32];
    int n = snprintf(buf, sizeof(buf), "%" PRId64, value);
    if (n < 0) {
        jn_runtime_trap("failed to format i64 as String");
    }
    return jn_string_from_bytes(buf, (size_t)n);
}

JnString *jn_string_from_i32(int32_t value) {
    char buf[16];
    int n = snprintf(buf, sizeof(buf), "%" PRId32, value);
    if (n < 0) {
        jn_runtime_trap("failed to format i32 as String");
    }
    return jn_string_from_bytes(buf, (size_t)n);
}

JnString *jn_string_from_u8(uint8_t value) {
    char buf[8];
    int n = snprintf(buf, sizeof(buf), "%" PRIu8, value);
    if (n < 0) {
        jn_runtime_trap("failed to format u8 as String");
    }
    return jn_string_from_bytes(buf, (size_t)n);
}

JnString *jn_string_from_f64(double value) {
    char buf[64];
    int n = snprintf(buf, sizeof(buf), "%.15g", value);
    if (n < 0) {
        jn_runtime_trap("failed to format f64 as String");
    }
    return jn_string_from_bytes(buf, (size_t)n);
}

JnString *jn_string_from_f32(float value) {
    char buf[32];
    int n = snprintf(buf, sizeof(buf), "%.7g", (double)value);
    if (n < 0) {
        jn_runtime_trap("failed to format f32 as String");
    }
    return jn_string_from_bytes(buf, (size_t)n);
}

JnString *jn_string_from_char(uint32_t value) {
    char buf[4];
    size_t n = 0U;
    if (value <= 0x7FU) {
        buf[0] = (char)value;
        n = 1U;
    } else if (value <= 0x7FFU) {
        buf[0] = (char)(0xC0U | (value >> 6));
        buf[1] = (char)(0x80U | (value & 0x3FU));
        n = 2U;
    } else if (value <= 0xFFFFU) {
        buf[0] = (char)(0xE0U | (value >> 12));
        buf[1] = (char)(0x80U | ((value >> 6) & 0x3FU));
        buf[2] = (char)(0x80U | (value & 0x3FU));
        n = 3U;
    } else if (value <= 0x10FFFFU) {
        buf[0] = (char)(0xF0U | (value >> 18));
        buf[1] = (char)(0x80U | ((value >> 12) & 0x3FU));
        buf[2] = (char)(0x80U | ((value >> 6) & 0x3FU));
        buf[3] = (char)(0x80U | (value & 0x3FU));
        n = 4U;
    } else {
        jn_runtime_trap("invalid Unicode scalar value in char");
    }
    return jn_string_from_bytes(buf, n);
}

JnString *jn_string_from_bool(bool value) {
    return jn_string_from_cstr(value ? "true" : "false");
}

int64_t jn_string_len(const JnString *s) {
    if (s == NULL) {
        jn_runtime_trap("internal error: null String in len()");
    }
    if (s->len > (size_t)INT64_MAX) {
        jn_runtime_trap("string length exceeds i64 range");
    }
    return (int64_t)s->len;
}

uint32_t jn_char_at(const JnString *s, int64_t index) {
    if (s == NULL || s->data == NULL) {
        jn_runtime_trap("internal error: null String in char_at()");
    }
    if (index < 0 || (uint64_t)index >= (uint64_t)s->len) {
        jn_runtime_trap("char_at index out of bounds");
    }
    unsigned char b0 = (unsigned char)s->data[index];
    if (b0 < 0x80U) {
        return (uint32_t)b0;
    }
    size_t i = (size_t)index;
    if ((b0 & 0xE0U) == 0xC0U && i + 1U < s->len) {
        unsigned char b1 = (unsigned char)s->data[i + 1U];
        return ((uint32_t)(b0 & 0x1FU) << 6) | (uint32_t)(b1 & 0x3FU);
    }
    if ((b0 & 0xF0U) == 0xE0U && i + 2U < s->len) {
        unsigned char b1 = (unsigned char)s->data[i + 1U];
        unsigned char b2 = (unsigned char)s->data[i + 2U];
        return ((uint32_t)(b0 & 0x0FU) << 12) | ((uint32_t)(b1 & 0x3FU) << 6) | (uint32_t)(b2 & 0x3FU);
    }
    if ((b0 & 0xF8U) == 0xF0U && i + 3U < s->len) {
        unsigned char b1 = (unsigned char)s->data[i + 1U];
        unsigned char b2 = (unsigned char)s->data[i + 2U];
        unsigned char b3 = (unsigned char)s->data[i + 3U];
        return ((uint32_t)(b0 & 0x07U) << 18) | ((uint32_t)(b1 & 0x3FU) << 12) | ((uint32_t)(b2 & 0x3FU) << 6) | (uint32_t)(b3 & 0x3FU);
    }
    jn_runtime_trap("invalid UTF-8 sequence at char_at index");
    return 0U;
}

bool jn_string_eq(const JnString *a, const JnString *b) {
    if (a == b) {
        return true;
    }
    if (a == NULL || b == NULL) {
        return false;
    }
    if (a->len != b->len) {
        return false;
    }
    if (a->len == 0U) {
        return true;
    }
    return memcmp(a->data, b->data, a->len) == 0;
}

bool jn_string_neq(const JnString *a, const JnString *b) {
    return !jn_string_eq(a, b);
}

const char *jn_string_cstr(const JnString *s) {
    if (s == NULL || s->data == NULL) {
        return "";
    }
    return s->data;
}

void jn_print_string(const JnString *s) {
    if (s == NULL || s->data == NULL) {
        puts("");
    } else {
        fwrite(s->data, 1U, s->len, stdout);
        putchar('\n');
    }
    fflush(stdout);
}
