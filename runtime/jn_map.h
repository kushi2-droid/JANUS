#ifndef JN_MAP_H
#define JN_MAP_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "jn_arc.h"
#include "jn_list.h"

typedef uint64_t (*JnHashFn)(const void *key_ptr);
typedef bool (*JnEqFn)(const void *a_ptr, const void *b_ptr);

typedef struct JnMapEntry {
    uint8_t state; /* 0 = empty, 1 = occupied, 2 = tombstone */
    unsigned char *key;
    unsigned char *val;
} JnMapEntry;

typedef struct JnMap {
    JnHeader header;
    size_t len;
    size_t used; /* occupied + tombstones */
    size_t cap;
    size_t key_size;
    size_t val_size;
    JnHashFn hash_fn;
    JnEqFn eq_fn;
    JnElemFn key_retain;
    JnElemFn key_release;
    JnElemFn val_retain;
    JnElemFn val_release;
    JnMapEntry *entries;
    unsigned char *key_buf;
    unsigned char *val_buf;
} JnMap;

JnMap *jn_map_new(
    size_t key_size,
    size_t val_size,
    JnHashFn hash_fn,
    JnEqFn eq_fn,
    JnElemFn key_retain,
    JnElemFn key_release,
    JnElemFn val_retain,
    JnElemFn val_release
);

int64_t jn_map_len(const JnMap *map);
void jn_map_set(JnMap *map, const void *key_ptr, const void *val_ptr);
bool jn_map_get(const JnMap *map, const void *key_ptr, void *out_val_ptr);
bool jn_map_has(const JnMap *map, const void *key_ptr);
void jn_map_remove(JnMap *map, const void *key_ptr);
JnList *jn_map_keys(const JnMap *map);

/* Built-in key hash & equality callbacks. */
uint64_t jn_hash_i64(const void *key_ptr);
bool jn_eq_i64(const void *a_ptr, const void *b_ptr);
uint64_t jn_hash_bool(const void *key_ptr);
bool jn_eq_bool(const void *a_ptr, const void *b_ptr);
uint64_t jn_hash_char(const void *key_ptr);
bool jn_eq_char(const void *a_ptr, const void *b_ptr);
uint64_t jn_hash_string(const void *key_ptr);
bool jn_eq_string(const void *a_ptr, const void *b_ptr);

#endif /* JN_MAP_H */
