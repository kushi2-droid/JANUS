#ifndef JN_STRING_H
#define JN_STRING_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "jn_arc.h"

typedef struct JnString {
    JnHeader header;
    size_t len;
    char *data;
} JnString;

JnString *jn_string_from_bytes(const char *bytes, size_t len);
JnString *jn_string_from_cstr(const char *cstr);
JnString *jn_string_concat(const JnString *a, const JnString *b);
JnString *jn_string_from_i64(int64_t value);
JnString *jn_string_from_i32(int32_t value);
JnString *jn_string_from_u8(uint8_t value);
JnString *jn_string_from_f64(double value);
JnString *jn_string_from_f32(float value);
JnString *jn_string_from_char(uint32_t value);
JnString *jn_string_from_bool(bool value);

int64_t jn_string_len(const JnString *s);
uint32_t jn_char_at(const JnString *s, int64_t index);
bool jn_string_eq(const JnString *a, const JnString *b);
bool jn_string_neq(const JnString *a, const JnString *b);
const char *jn_string_cstr(const JnString *s);
void jn_print_string(const JnString *s);

#endif /* JN_STRING_H */
