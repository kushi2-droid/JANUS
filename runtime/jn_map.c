#include "jn_map.h"
#include "jn_runtime.h"
#include "jn_string.h"

#include <limits.h>
#include <string.h>

static uint64_t jn_mix64(uint64_t x) {
    x ^= x >> 30;
    x *= UINT64_C(0xbf58476d1ce4e5b9);
    x ^= x >> 27;
    x *= UINT64_C(0x94d049bb133111eb);
    x ^= x >> 31;
    return x;
}

uint64_t jn_hash_i64(const void *key_ptr) {
    int64_t v = 0;
    memcpy(&v, key_ptr, sizeof(int64_t));
    return jn_mix64((uint64_t)v);
}

bool jn_eq_i64(const void *a_ptr, const void *b_ptr) {
    int64_t a = 0, b = 0;
    memcpy(&a, a_ptr, sizeof(int64_t));
    memcpy(&b, b_ptr, sizeof(int64_t));
    return a == b;
}

uint64_t jn_hash_bool(const void *key_ptr) {
    bool v = false;
    memcpy(&v, key_ptr, sizeof(bool));
    return jn_mix64(v ? 1U : 0U);
}

bool jn_eq_bool(const void *a_ptr, const void *b_ptr) {
    bool a = false, b = false;
    memcpy(&a, a_ptr, sizeof(bool));
    memcpy(&b, b_ptr, sizeof(bool));
    return a == b;
}

uint64_t jn_hash_char(const void *key_ptr) {
    uint32_t v = 0;
    memcpy(&v, key_ptr, sizeof(uint32_t));
    return jn_mix64((uint64_t)v);
}

bool jn_eq_char(const void *a_ptr, const void *b_ptr) {
    uint32_t a = 0, b = 0;
    memcpy(&a, a_ptr, sizeof(uint32_t));
    memcpy(&b, b_ptr, sizeof(uint32_t));
    return a == b;
}

uint64_t jn_hash_string(const void *key_ptr) {
    JnString *s = NULL;
    memcpy(&s, key_ptr, sizeof(JnString *));
    if (s == NULL || s->data == NULL) {
        return UINT64_C(14695981039346656037);
    }
    uint64_t h = UINT64_C(14695981039346656037);
    for (size_t i = 0U; i < s->len; i++) {
        h ^= (uint64_t)(unsigned char)s->data[i];
        h *= UINT64_C(1099511628211);
    }
    return h;
}

bool jn_eq_string(const void *a_ptr, const void *b_ptr) {
    JnString *a = NULL, *b = NULL;
    memcpy(&a, a_ptr, sizeof(JnString *));
    memcpy(&b, b_ptr, sizeof(JnString *));
    return jn_string_eq(a, b);
}

static void jn_map_drop(void *raw) {
    JnMap *map = (JnMap *)raw;
    if (map->entries != NULL) {
        for (size_t i = 0U; i < map->cap; i++) {
            if (map->entries[i].state == 1U) {
                if (map->key_release != NULL) {
                    map->key_release(map->entries[i].key);
                }
                if (map->val_size > 0U && map->val_release != NULL) {
                    map->val_release(map->entries[i].val);
                }
            }
        }
        jn_mem_free(map->entries);
        map->entries = NULL;
    }
    if (map->key_buf != NULL) {
        jn_mem_free(map->key_buf);
        map->key_buf = NULL;
    }
    if (map->val_buf != NULL) {
        jn_mem_free(map->val_buf);
        map->val_buf = NULL;
    }
    map->len = 0U;
    map->used = 0U;
    map->cap = 0U;
}

JnMap *jn_map_new(
    size_t key_size,
    size_t val_size,
    JnHashFn hash_fn,
    JnEqFn eq_fn,
    JnElemFn key_retain,
    JnElemFn key_release,
    JnElemFn val_retain,
    JnElemFn val_release
) {
    if (key_size == 0U || hash_fn == NULL || eq_fn == NULL) {
        jn_runtime_trap("internal error: invalid map configuration");
    }
    JnMap *map = (JnMap *)jn_arc_alloc(sizeof(JnMap), jn_map_drop);
    map->len = 0U;
    map->used = 0U;
    map->cap = 0U;
    map->key_size = key_size;
    map->val_size = val_size;
    map->hash_fn = hash_fn;
    map->eq_fn = eq_fn;
    map->key_retain = key_retain;
    map->key_release = key_release;
    map->val_retain = val_retain;
    map->val_release = val_release;
    map->entries = NULL;
    map->key_buf = NULL;
    map->val_buf = NULL;
    return map;
}

static size_t jn_map_find_slot(const JnMap *map, const void *key_ptr, bool *found) {
    size_t mask = map->cap - 1U;
    size_t idx = (size_t)(map->hash_fn(key_ptr) & (uint64_t)mask);
    size_t first_tombstone = SIZE_MAX;
    for (;;) {
        const JnMapEntry *e = &map->entries[idx];
        if (e->state == 0U) {
            *found = false;
            return first_tombstone != SIZE_MAX ? first_tombstone : idx;
        }
        if (e->state == 2U) {
            if (first_tombstone == SIZE_MAX) {
                first_tombstone = idx;
            }
        } else if (map->eq_fn(e->key, key_ptr)) {
            *found = true;
            return idx;
        }
        idx = (idx + 1U) & mask;
    }
}

static void jn_map_rehash(JnMap *map, size_t new_cap) {
    JnMapEntry *new_entries = (JnMapEntry *)jn_mem_alloc(new_cap * sizeof(JnMapEntry));
    memset(new_entries, 0, new_cap * sizeof(JnMapEntry));
    unsigned char *new_keys = (unsigned char *)jn_mem_alloc(new_cap * map->key_size);
    unsigned char *new_vals = map->val_size > 0U ? (unsigned char *)jn_mem_alloc(new_cap * map->val_size) : NULL;

    for (size_t i = 0U; i < new_cap; i++) {
        new_entries[i].state = 0U;
        new_entries[i].key = new_keys + (i * map->key_size);
        new_entries[i].val = new_vals != NULL ? (new_vals + (i * map->val_size)) : NULL;
    }

    size_t mask = new_cap - 1U;
    for (size_t i = 0U; i < map->cap; i++) {
        JnMapEntry *old = &map->entries[i];
        if (old->state != 1U) {
            continue;
        }
        size_t idx = (size_t)(map->hash_fn(old->key) & (uint64_t)mask);
        while (new_entries[idx].state == 1U) {
            idx = (idx + 1U) & mask;
        }
        new_entries[idx].state = 1U;
        memcpy(new_entries[idx].key, old->key, map->key_size);
        if (map->val_size > 0U) {
            memcpy(new_entries[idx].val, old->val, map->val_size);
        }
    }

    if (map->entries != NULL) {
        jn_mem_free(map->entries);
    }
    if (map->key_buf != NULL) {
        jn_mem_free(map->key_buf);
    }
    if (map->val_buf != NULL) {
        jn_mem_free(map->val_buf);
    }
    map->entries = new_entries;
    map->key_buf = new_keys;
    map->val_buf = new_vals;
    map->cap = new_cap;
    map->used = map->len;
}

int64_t jn_map_len(const JnMap *map) {
    if (map == NULL) {
        jn_runtime_trap("internal error: null map/set in len()");
    }
    return (int64_t)map->len;
}

void jn_map_set(JnMap *map, const void *key_ptr, const void *val_ptr) {
    if (map == NULL) {
        jn_runtime_trap("internal error: null map/set in insert");
    }
    if (map->cap == 0U) {
        jn_map_rehash(map, 16U);
    } else if ((map->used + 1U) * 10U >= map->cap * 7U) {
        size_t next_cap = map->len * 2U < map->cap ? map->cap : map->cap * 2U;
        jn_map_rehash(map, next_cap);
    }

    bool found = false;
    size_t idx = jn_map_find_slot(map, key_ptr, &found);
    JnMapEntry *e = &map->entries[idx];
    if (found) {
        /* Overwrite value with retain-before-release ordering. */
        if (map->val_size > 0U && val_ptr != NULL) {
            if (map->val_retain != NULL) {
                void *tmp = jn_mem_alloc(map->val_size);
                memcpy(tmp, val_ptr, map->val_size);
                map->val_retain(tmp);
                if (map->val_release != NULL) {
                    map->val_release(e->val);
                }
                memcpy(e->val, tmp, map->val_size);
                jn_mem_free(tmp);
            } else {
                memcpy(e->val, val_ptr, map->val_size);
            }
        }
        return;
    }

    if (e->state == 0U) {
        map->used++;
    }
    e->state = 1U;
    memcpy(e->key, key_ptr, map->key_size);
    if (map->key_retain != NULL) {
        map->key_retain(e->key);
    }
    if (map->val_size > 0U && val_ptr != NULL) {
        memcpy(e->val, val_ptr, map->val_size);
        if (map->val_retain != NULL) {
            map->val_retain(e->val);
        }
    }
    map->len++;
}

bool jn_map_get(const JnMap *map, const void *key_ptr, void *out_val_ptr) {
    if (map == NULL || map->cap == 0U) {
        return false;
    }
    bool found = false;
    size_t idx = jn_map_find_slot(map, key_ptr, &found);
    if (!found) {
        return false;
    }
    if (map->val_size > 0U && out_val_ptr != NULL) {
        memcpy(out_val_ptr, map->entries[idx].val, map->val_size);
        if (map->val_retain != NULL) {
            map->val_retain(out_val_ptr);
        }
    }
    return true;
}

bool jn_map_has(const JnMap *map, const void *key_ptr) {
    if (map == NULL || map->cap == 0U) {
        return false;
    }
    bool found = false;
    (void)jn_map_find_slot(map, key_ptr, &found);
    return found;
}

void jn_map_remove(JnMap *map, const void *key_ptr) {
    if (map == NULL || map->cap == 0U) {
        return;
    }
    bool found = false;
    size_t idx = jn_map_find_slot(map, key_ptr, &found);
    if (!found) {
        return;
    }
    JnMapEntry *e = &map->entries[idx];
    if (map->key_release != NULL) {
        map->key_release(e->key);
    }
    if (map->val_size > 0U && map->val_release != NULL) {
        map->val_release(e->val);
    }
    e->state = 2U; /* tombstone */
    map->len--;
}

JnList *jn_map_keys(const JnMap *map) {
    if (map == NULL) {
        jn_runtime_trap("internal error: null map/set in keys()");
    }
    JnList *list = jn_list_new(map->key_size, map->key_retain, map->key_release);
    for (size_t i = 0U; i < map->cap; i++) {
        if (map->entries[i].state == 1U) {
            jn_list_push(list, map->entries[i].key);
        }
    }
    return list;
}
