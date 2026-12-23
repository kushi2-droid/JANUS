#ifndef JN_TERM_H
#define JN_TERM_H

#include <stdint.h>

#include "jn_string.h"

void jn_term_init(void);
void jn_term_restore(void);
JnString *jn_read_key(void);
void jn_sleep_ms(int64_t ms);
void jn_clear_screen(void);
void jn_print_at(int64_t x, int64_t y, const JnString *text);

#endif /* JN_TERM_H */
