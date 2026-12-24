#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif

#include "jn_fs.h"
#include "jn_arc.h"
#include "jn_runtime.h"

#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

static int g_jn_argc = 0;
static char **g_jn_argv = NULL;

static JnString *jn_fs_errno_msg(const char *action, const char *path, int errnum) {
    char buf[512];
    const char *reason = strerror(errnum);
    if (reason == NULL) {
        reason = "unknown OS error";
    }
    int n = snprintf(buf, sizeof(buf), "%s '%s': %s", action, path ? path : "", reason);
    if (n < 0) {
        return jn_string_from_cstr(action);
    }
    size_t len = (size_t)n;
    if (len >= sizeof(buf)) {
        len = sizeof(buf) - 1U;
    }
    return jn_string_from_bytes(buf, len);
}

bool jn_file_exists(const JnString *path) {
    const char *cpath = jn_string_cstr(path);
    if (cpath[0] == '\0') {
        return false;
    }
    FILE *fp = fopen(cpath, "rb");
    if (fp == NULL) {
        return false;
    }
    fclose(fp);
    return true;
}

bool jn_fs_read_file(const JnString *path, JnString **out_ok, JnString **out_err) {
    *out_ok = NULL;
    *out_err = NULL;
    const char *cpath = jn_string_cstr(path);
    FILE *fp = fopen(cpath, "rb");
    if (fp == NULL) {
        *out_err = jn_fs_errno_msg("cannot open file", cpath, errno);
        return false;
    }

    size_t cap = 4096U;
    size_t len = 0U;
    char *buf = (char *)jn_mem_alloc(cap);
    for (;;) {
        if (len == cap) {
            if (cap > SIZE_MAX / 2U) {
                jn_mem_free(buf);
                fclose(fp);
                *out_err = jn_string_from_cstr("file is too large to read into memory");
                return false;
            }
            cap *= 2U;
            buf = (char *)jn_mem_realloc(buf, cap);
        }
        size_t got = fread(buf + len, 1U, cap - len, fp);
        len += got;
        if (got == 0U) {
            if (ferror(fp)) {
                int saved = errno;
                jn_mem_free(buf);
                fclose(fp);
                *out_err = jn_fs_errno_msg("cannot read file", cpath, saved);
                return false;
            }
            break;
        }
    }
    if (fclose(fp) != 0) {
        int saved = errno;
        jn_mem_free(buf);
        *out_err = jn_fs_errno_msg("cannot close file", cpath, saved);
        return false;
    }
    JnString *result = jn_string_from_bytes(buf, len);
    jn_mem_free(buf);
    *out_ok = result;
    return true;
}

static bool jn_fs_write_mode(const JnString *path, const JnString *content, const char *mode, JnString **out_err) {
    *out_err = NULL;
    const char *cpath = jn_string_cstr(path);
    FILE *fp = fopen(cpath, mode);
    if (fp == NULL) {
        *out_err = jn_fs_errno_msg("cannot open file for writing", cpath, errno);
        return false;
    }
    if (content != NULL && content->len > 0U && content->data != NULL) {
        size_t written = fwrite(content->data, 1U, content->len, fp);
        if (written != content->len) {
            int saved = errno;
            fclose(fp);
            *out_err = jn_fs_errno_msg("cannot write file", cpath, saved);
            return false;
        }
    }
    if (fclose(fp) != 0) {
        *out_err = jn_fs_errno_msg("cannot close file", cpath, errno);
        return false;
    }
    return true;
}

bool jn_fs_write_file(const JnString *path, const JnString *content, JnString **out_err) {
    return jn_fs_write_mode(path, content, "wb", out_err);
}

bool jn_fs_append_file(const JnString *path, const JnString *content, JnString **out_err) {
    return jn_fs_write_mode(path, content, "ab", out_err);
}

bool jn_fs_read_line(JnString **out_ok, JnString **out_err) {
    *out_ok = NULL;
    *out_err = NULL;
    size_t cap = 128U;
    size_t len = 0U;
    char *buf = (char *)jn_mem_alloc(cap);

    int ch = 0;
    while ((ch = fgetc(stdin)) != EOF) {
        if (ch == '\n') {
            break;
        }
        if (len == cap) {
            if (cap > SIZE_MAX / 2U) {
                jn_mem_free(buf);
                *out_err = jn_string_from_cstr("input line is too long");
                return false;
            }
            cap *= 2U;
            buf = (char *)jn_mem_realloc(buf, cap);
        }
        buf[len++] = (char)ch;
    }

    if (ch == EOF && len == 0U) {
        jn_mem_free(buf);
        if (ferror(stdin)) {
            *out_err = jn_string_from_cstr("failed to read line from stdin");
            return false;
        }
        *out_err = jn_string_from_cstr("EOF");
        return false;
    }

    if (len > 0U && buf[len - 1U] == '\r') {
        len--;
    }
    JnString *result = jn_string_from_bytes(buf, len);
    jn_mem_free(buf);
    *out_ok = result;
    return true;
}

void jn_set_cli_args(int argc, char **argv) {
    g_jn_argc = argc;
    g_jn_argv = argv;
}

JnList *jn_cli_args(void) {
    JnList *list = jn_list_new(sizeof(JnString *), jn_elem_arc_retain, jn_elem_arc_release);
    if (g_jn_argv == NULL || g_jn_argc <= 1) {
        return list;
    }
    /* Exclude argv[0] (program name) per V4-OQ-6. */
    for (int i = 1; i < g_jn_argc; i++) {
        JnString *s = jn_string_from_cstr(g_jn_argv[i]);
        jn_list_push(list, &s);
        jn_arc_release((JnHeader *)s);
    }
    return list;
}

int64_t jn_now_ms(void) {
#ifdef _WIN32
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER ui;
    ui.LowPart = ft.dwLowDateTime;
    ui.HighPart = ft.dwHighDateTime;
    /* Convert 100ns intervals since 1601-01-01 to ms since 1970-01-01. */
    uint64_t unix_100ns = ui.QuadPart - UINT64_C(116444736000000000);
    return (int64_t)(unix_100ns / UINT64_C(10000));
#else
    struct timespec ts;
    if (clock_gettime(CLOCK_REALTIME, &ts) != 0) {
        return 0;
    }
    return (int64_t)ts.tv_sec * INT64_C(1000) + (int64_t)(ts.tv_nsec / 1000000L);
#endif
}

int64_t jn_monotonic_ms(void) {
#ifdef _WIN32
    static LARGE_INTEGER freq = {0};
    LARGE_INTEGER counter;
    if (freq.QuadPart == 0) {
        QueryPerformanceFrequency(&freq);
    }
    QueryPerformanceCounter(&counter);
    return (int64_t)((counter.QuadPart * INT64_C(1000)) / freq.QuadPart);
#else
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        return 0;
    }
    return (int64_t)ts.tv_sec * INT64_C(1000) + (int64_t)(ts.tv_nsec / 1000000L);
#endif
}
