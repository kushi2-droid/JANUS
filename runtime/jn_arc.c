#include "jn_arc.h"
#include "jn_runtime.h"

#include <limits.h>
#include <stdlib.h>
#include <string.h>

static uint64_t g_alloc_count = 0;
static uint64_t g_free_count = 0;

/* Non-recursive release trampoline worklist (uses raw malloc so leak counters stay exact). */
static bool g_releasing = false;
static JnHeader **g_release_stack = NULL;
static size_t g_release_len = 0;
static size_t g_release_cap = 0;

static void jn_release_push(JnHeader *header) {
    if (g_release_len == g_release_cap) {
        size_t new_cap = g_release_cap == 0U ? 64U : 0U;
        if (new_cap == 0U) {
            if (g_release_cap > SIZE_MAX / 2U) {
                jn_runtime_trap("ARC release queue capacity overflow");
            }
            new_cap = g_release_cap * 2U;
        }
        if (new_cap > SIZE_MAX / sizeof(JnHeader *)) {
            jn_runtime_trap("ARC release queue size overflow");
        }
        JnHeader **next = (JnHeader **)realloc(g_release_stack, new_cap * sizeof(JnHeader *));
        if (next == NULL) {
            jn_runtime_trap("out of memory while releasing ARC objects");
        }
        g_release_stack = next;
        g_release_cap = new_cap;
    }
    g_release_stack[g_release_len++] = header;
}

void *jn_mem_alloc(size_t size) {
    size_t alloc_size = size == 0 ? 1U : size;
    void *ptr = malloc(alloc_size);
    if (ptr == NULL) {
        jn_runtime_trap("out of memory");
    }
    g_alloc_count++;
    return ptr;
}

void *jn_mem_realloc(void *ptr, size_t size) {
    if (ptr == NULL) {
        return jn_mem_alloc(size);
    }
    size_t alloc_size = size == 0 ? 1U : size;
    void *new_ptr = realloc(ptr, alloc_size);
    if (new_ptr == NULL) {
        jn_runtime_trap("out of memory");
    }
    return new_ptr;
}

void jn_mem_free(void *ptr) {
    if (ptr == NULL) {
        return;
    }
    free(ptr);
    g_free_count++;
}

void *jn_arc_alloc(size_t total_size, JnDropFn drop_fn) {
    if (total_size < sizeof(JnHeader)) {
        jn_runtime_trap("internal error: ARC allocation smaller than header");
    }
    void *raw = jn_mem_alloc(total_size);
    memset(raw, 0, total_size);
    JnHeader *h = (JnHeader *)raw;
    h->strong_count = 1U;
    h->weak_count = 0U;
    h->drop_fn = drop_fn;
    h->destroyed = false;
    return raw;
}

void jn_arc_retain(JnHeader *header) {
    if (header == NULL) {
        return;
    }
    if (header->strong_count == SIZE_MAX) {
        jn_runtime_trap("strong reference count overflow");
    }
    header->strong_count++;
}

void jn_arc_release(JnHeader *header) {
    if (header == NULL) {
        return;
    }
    if (header->strong_count == 0U) {
        jn_runtime_trap("internal error: strong reference count underflow");
    }
    header->strong_count--;
    if (header->strong_count != 0U || header->destroyed) {
        return;
    }

    header->destroyed = true;
    /* Hold a temporary weak pin so cyclic weak_release cannot free header mid-drop. */
    jn_arc_weak_retain(header);

    if (g_releasing) {
        jn_release_push(header);
        return;
    }

    g_releasing = true;
    JnHeader *cur = header;
    while (cur != NULL) {
        if (cur->drop_fn != NULL) {
            cur->drop_fn(cur);
        }
        jn_arc_weak_release(cur);
        if (g_release_len > 0U) {
            cur = g_release_stack[--g_release_len];
        } else {
            cur = NULL;
        }
    }
    if (g_release_stack != NULL) {
        free(g_release_stack);
        g_release_stack = NULL;
        g_release_cap = 0U;
    }
    g_releasing = false;
}

void jn_arc_weak_retain(JnHeader *header) {
    if (header == NULL) {
        return;
    }
    if (header->weak_count == SIZE_MAX) {
        jn_runtime_trap("weak reference count overflow");
    }
    header->weak_count++;
}

void jn_arc_weak_release(JnHeader *header) {
    if (header == NULL) {
        return;
    }
    if (header->weak_count == 0U) {
        jn_runtime_trap("internal error: weak reference count underflow");
    }
    header->weak_count--;
    if (header->strong_count == 0U && header->weak_count == 0U) {
        jn_mem_free(header);
    }
}

bool jn_arc_weak_is_alive(const JnHeader *header) {
    return header != NULL && !header->destroyed && header->strong_count > 0U;
}

void *jn_arc_weak_upgrade(JnHeader *header) {
    if (!jn_arc_weak_is_alive(header)) {
        return NULL;
    }
    jn_arc_retain(header);
    return header;
}

int64_t jn_arc_live_allocs(void) {
    return (int64_t)(g_alloc_count - g_free_count);
}

uint64_t jn_arc_alloc_count(void) {
    return g_alloc_count;
}

uint64_t jn_arc_free_count(void) {
    return g_free_count;
}

void jn_arc_reset_counters(void) {
    g_alloc_count = 0;
    g_free_count = 0;
}
