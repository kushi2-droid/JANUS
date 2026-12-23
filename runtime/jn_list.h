#ifndef JN_LIST_H
#define JN_LIST_H

#include <stddef.h>
#include <stdint.h>

#include "jn_arc.h"

typedef void (*JnElemFn)(void *slot);

typedef struct JnList {
    JnHeader header;
    size_t len;
    size_t cap;
    size_t elem_size;
    JnElemFn elem_retain;
    JnElemFn elem_release;
    unsigned char *items;
} JnList;

JnList *jn_list_new(size_t elem_size, JnElemFn elem_retain, JnElemFn elem_release);
int64_t jn_list_len(const JnList *list);
void jn_list_push(JnList *list, const void *elem_ptr);
void jn_list_pop(JnList *list, void *out_ptr);
void jn_list_get(const JnList *list, int64_t index, void *out_ptr);
void jn_list_set(JnList *list, int64_t index, const void *elem_ptr);

/* Convenience ARC element callbacks for pointer-to-JnHeader slots. */
void jn_elem_arc_retain(void *slot);
void jn_elem_arc_release(void *slot);

#endif /* JN_LIST_H */
