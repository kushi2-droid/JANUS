#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L
#endif

#include "jn_term.h"
#include "jn_runtime.h"

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <conio.h>
#include <windows.h>

static bool g_term_initialized = false;
static bool g_atexit_registered = false;
static DWORD g_orig_out_mode = 0;
static bool g_has_out_mode = false;

void jn_term_init(void) {
    if (g_term_initialized) {
        return;
    }
    HANDLE h_out = GetStdHandle(STD_OUTPUT_HANDLE);
    if (h_out != INVALID_HANDLE_VALUE && GetConsoleMode(h_out, &g_orig_out_mode)) {
        g_has_out_mode = true;
        DWORD new_mode = g_orig_out_mode | ENABLE_VIRTUAL_TERMINAL_PROCESSING;
        (void)SetConsoleMode(h_out, new_mode);
    }
    /* Hide cursor for cleaner terminal games. */
    fputs("\x1b[?25l", stdout);
    fflush(stdout);
    g_term_initialized = true;
    if (!g_atexit_registered) {
        atexit(jn_term_restore);
        g_atexit_registered = true;
    }
}

void jn_term_restore(void) {
    if (!g_term_initialized) {
        return;
    }
    fputs("\x1b[?25h", stdout);
    fflush(stdout);
    if (g_has_out_mode) {
        HANDLE h_out = GetStdHandle(STD_OUTPUT_HANDLE);
        if (h_out != INVALID_HANDLE_VALUE) {
            (void)SetConsoleMode(h_out, g_orig_out_mode);
        }
    }
    g_term_initialized = false;
}

JnString *jn_read_key(void) {
    if (!_kbhit()) {
        return jn_string_from_bytes("", 0U);
    }
    int ch = _getch();
    if (ch == 0 || ch == 224) {
        int code = _getch();
        switch (code) {
            case 72: return jn_string_from_cstr("up");
            case 80: return jn_string_from_cstr("down");
            case 75: return jn_string_from_cstr("left");
            case 77: return jn_string_from_cstr("right");
            default: return jn_string_from_bytes("", 0U);
        }
    }
    if (ch >= 1 && ch <= 127) {
        char c = (char)ch;
        return jn_string_from_bytes(&c, 1U);
    }
    return jn_string_from_bytes("", 0U);
}

void jn_sleep_ms(int64_t ms) {
    if (ms < 0) {
        jn_runtime_trap("sleep_ms failed: duration cannot be negative");
    }
    DWORD duration = ms > (int64_t)0xFFFFFFFFU ? 0xFFFFFFFFU : (DWORD)ms;
    Sleep(duration);
}

#else

#include <sys/select.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

static bool g_term_initialized = false;
static bool g_atexit_registered = false;
static struct termios g_orig_termios;
static bool g_has_termios = false;

void jn_term_init(void) {
    if (g_term_initialized) {
        return;
    }
    if (tcgetattr(STDIN_FILENO, &g_orig_termios) == 0) {
        struct termios raw = g_orig_termios;
        raw.c_lflag &= (tcflag_t)~(ICANON | ECHO);
        raw.c_cc[VMIN] = 0;
        raw.c_cc[VTIME] = 0;
        (void)tcsetattr(STDIN_FILENO, TCSANOW, &raw);
        g_has_termios = true;
    }
    fputs("\x1b[?25l", stdout);
    fflush(stdout);
    g_term_initialized = true;
    if (!g_atexit_registered) {
        atexit(jn_term_restore);
        g_atexit_registered = true;
    }
}

void jn_term_restore(void) {
    if (!g_term_initialized) {
        return;
    }
    fputs("\x1b[?25h", stdout);
    fflush(stdout);
    if (g_has_termios) {
        (void)tcsetattr(STDIN_FILENO, TCSANOW, &g_orig_termios);
        g_has_termios = false;
    }
    g_term_initialized = false;
}

static bool jn_stdin_ready(void) {
    fd_set set;
    struct timeval tv;
    FD_ZERO(&set);
    FD_SET(STDIN_FILENO, &set);
    tv.tv_sec = 0;
    tv.tv_usec = 0;
    return select(STDIN_FILENO + 1, &set, NULL, NULL, &tv) > 0;
}

JnString *jn_read_key(void) {
    if (!jn_stdin_ready()) {
        return jn_string_from_bytes("", 0U);
    }
    unsigned char ch = 0;
    if (read(STDIN_FILENO, &ch, 1U) != 1) {
        return jn_string_from_bytes("", 0U);
    }
    if (ch == 27 && jn_stdin_ready()) {
        unsigned char b1 = 0;
        if (read(STDIN_FILENO, &b1, 1U) == 1 && b1 == '[' && jn_stdin_ready()) {
            unsigned char b2 = 0;
            if (read(STDIN_FILENO, &b2, 1U) == 1) {
                switch (b2) {
                    case 'A': return jn_string_from_cstr("up");
                    case 'B': return jn_string_from_cstr("down");
                    case 'D': return jn_string_from_cstr("left");
                    case 'C': return jn_string_from_cstr("right");
                    default: return jn_string_from_bytes("", 0U);
                }
            }
        }
        return jn_string_from_bytes("", 0U);
    }
    if (ch >= 1 && ch <= 127) {
        char c = (char)ch;
        return jn_string_from_bytes(&c, 1U);
    }
    return jn_string_from_bytes("", 0U);
}

void jn_sleep_ms(int64_t ms) {
    if (ms < 0) {
        jn_runtime_trap("sleep_ms failed: duration cannot be negative");
    }
    struct timespec req;
    req.tv_sec = (time_t)(ms / 1000);
    req.tv_nsec = (long)((ms % 1000) * 1000000L);
    (void)nanosleep(&req, NULL);
}

#endif

void jn_clear_screen(void) {
    fputs("\x1b[2J\x1b[H", stdout);
    fflush(stdout);
}

void jn_print_at(int64_t x, int64_t y, const JnString *text) {
    if (x < 0 || y < 0) {
        jn_runtime_trap("print_at failed: coordinates cannot be negative");
    }
    fprintf(stdout, "\x1b[%" PRId64 ";%" PRId64 "H", y + 1, x + 1);
    if (text != NULL && text->data != NULL && text->len > 0U) {
        fwrite(text->data, 1U, text->len, stdout);
    }
    fflush(stdout);
}
