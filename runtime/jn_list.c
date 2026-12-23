#include "jn_list.h"
#include "jn_runtime.h"

#include <limits.h>
#include <string.h>

void jn_elem_arc_retain(void *slot) {
    JnHeader *h = NULL;
    memcpy(&h, slot, sizeof(JnHeader *));
    jn_arc_retain(h);
}

void jn_elem_arc_release(void *slot) {
    JnHeader *h = NULL;
    memcpy(&h, slot, sizeof(JnHeader *));
    jn_arc_release(h);
}

static void jn_list_drop(void *raw) {
    JnList *list = (JnList *)raw;
    if (list->items != NULL) {
        if (list->elem_release != NULL) {
            for (size_t i = 0U; i < list->len; i++) {
                list->elem_release(list->items + (i * list->elem_size));
            }
        }
        jn_mem_free(list->items);
        list->items = NULL;
    }
    list->len = 0U;
    list->cap = 0U;
}

JnList *jn_list_new(size_t elem_size, JnElemFn elem_retain, JnElemFn elem_release) {
    if (elem_size == 0U) {
        jn_runtime_trap("internal error: list element size cannot be zero");
    }
    JnList *list = (JnList *)jn_arc_alloc(sizeof(JnList), jn_list_drop);
    list->len = 0U;
    list->cap = 0U;
    list->elem_size = elem_size;
    list->elem_retain = elem_retain;
    list->elem_release = elem_release;
    list->items = NULL;
    return list;
}

int64_t jn_list_len(const JnList *list) {
    if (list == NULL) {
        jn_runtime_trap("internal error: null list in len()");
    }
    if (list->len > (size_t)INT64_MAX) {
        jn_runtime_trap("list length exceeds i64 range");
    }
    return (int64_t)list->len;
}

static void jn_list_grow(JnList *list) {
    size_t new_cap = list->cap == 0U ? 8U : 0U;
    if (new_cap == 0U) {
        if (list->cap > SIZE_MAX / 2U) {
            jn_runtime_trap("list capacity overflow");
        }
        new_cap = list->cap * 2U;
    }
    if (new_cap > SIZE_MAX / list->elem_size) {
        jn_runtime_trap("list allocation size overflow");
    }
    list->items = (unsigned char *)jn_mem_realloc(list->items, new_cap * list->elem_size);
    list->cap = new_cap;
}

void jn_list_push(JnList *list, const void *elem_ptr) {
    if (list == NULL) {
        jn_runtime_trap("internal error: null list in push()");
    }
    if (list->len == list->cap) {
        jn_list_grow(list);
    }
    unsigned char *slot = list->items + (list->len * list->elem_size);
    memcpy(slot, elem_ptr, list->elem_size);
    if (list->elem_retain != NULL) {
        list->elem_retain(slot);
    }
    list->len++;
}

void jn_list_pop(JnList *list, void *out_ptr) {
    if (list == NULL) {
        jn_runtime_trap("internal error: null list in pop()");
    }
    if (list->len == 0U) {
        jn_runtime_trap("cannot pop from an empty list");
    }
    list->len--;
    unsigned char *slot = list->items + (list->len * list->elem_size);
    /* Transfer ownership directly to out_ptr without retain/release churn. */
    memcpy(out_ptr, slot, list->elem_size);
}

static size_t jn_list_check_index(const JnList *list, int64_t index) {
    if (list == NULL) {
        jn_runtime_trap("internal error: null list in index access");
    }
    if (index < 0 || (uint64_t)index >= (uint64_t)list->len) {
        jn_runtime_trap("list index out of bounds");
    }
    return (size_t)index;
}

void jn_list_get(const JnList *list, int64_t index, void *out_ptr) {
    size_t idx = jn_list_check_index(list, index);
    unsigned char *slot = list->items + (idx * list->elem_size);
    memcpy(out_ptr, slot, list->elem_size);
    if (list->elem_retain != NULL) {
        list->elem_retain(out_ptr);
    }
}

void jn_list_set(JnList *list, int64_t index, const void *elem_ptr) {
    size_t idx = jn_list_check_index(list, index);
    unsigned char *slot = list->items + (idx * list->elem_size);
    /* Retain new value FIRST so self-assignment xs[i] = xs[i] is safe. */
    if (list->elem_retain != NULL) {
        void *tmp = jn_mem_alloc(list->elem_size);
        memcpy(tmp, elem_ptr, list->elem_size);
        list->elem_retain(tmp);
        if (list->elem_release != NULL) {
            list->elem_release(slot);
        }
        memcpy(slot, tmp, list->elem_size);
        jn_mem_free(tmp);
    } else {
        memcpy(slot, elem_ptr, list->elem_size);
    }
}
