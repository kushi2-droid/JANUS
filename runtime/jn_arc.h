#ifndef JN_ARC_H
#define JN_ARC_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef void (*JnDropFn)(void *header);

typedef struct JnHeader {
    size_t strong_count;
    size_t weak_count;
    JnDropFn drop_fn;
    bool destroyed;
} JnHeader;

/* Checked allocation wrappers that update leak counters. */
void *jn_mem_alloc(size_t size);
void *jn_mem_realloc(void *ptr, size_t size);
void jn_mem_free(void *ptr);

/* Single-threaded ARC object lifecycle. */
void *jn_arc_alloc(size_t total_size, JnDropFn drop_fn);
void jn_arc_retain(JnHeader *header);
void jn_arc_release(JnHeader *header);
void jn_arc_weak_retain(JnHeader *header);
void jn_arc_weak_release(JnHeader *header);
bool jn_arc_weak_is_alive(const JnHeader *header);
void *jn_arc_weak_upgrade(JnHeader *header);

/* Test & diagnostic leak counters. */
int64_t jn_arc_live_allocs(void);
uint64_t jn_arc_alloc_count(void);
uint64_t jn_arc_free_count(void);
void jn_arc_reset_counters(void);

#endif /* JN_ARC_H */
