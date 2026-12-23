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
    if (a->len > SIZE_MAX - b->len - 1U) {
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
