#ifndef JN_FS_H
#define JN_FS_H

#include <stdbool.h>
#include <stdint.h>

#include "jn_list.h"
#include "jn_string.h"

bool jn_file_exists(const JnString *path);
bool jn_fs_read_file(const JnString *path, JnString **out_ok, JnString **out_err);
bool jn_fs_write_file(const JnString *path, const JnString *content, JnString **out_err);
bool jn_fs_append_file(const JnString *path, const JnString *content, JnString **out_err);
bool jn_fs_read_line(JnString **out_ok, JnString **out_err);

void jn_set_cli_args(int argc, char **argv);
JnList *jn_cli_args(void);

int64_t jn_now_ms(void);
int64_t jn_monotonic_ms(void);

#endif /* JN_FS_H */
