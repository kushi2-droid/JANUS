#include "jn_game.h"
#include "jn_runtime.h"

#include <stdio.h>
#include <stdlib.h>

#define JN_GAME_MAX_SLOTS 256
#define JN_HEADLESS_MAX_FRAMES 120

static void jn_game_validate_window(int32_t w, int32_t h) {
    if (w <= 0 || h <= 0) {
        jn_runtime_trap("open_window: width and height must be positive");
    }
}

static void jn_game_validate_fps(int32_t fps) {
    if (fps <= 0) {
        jn_runtime_trap("set_fps: fps must be positive");
    }
}

static void jn_game_validate_radius(float radius) {
    if (radius < 0.0f) {
        jn_runtime_trap("draw_circle: radius cannot be negative");
    }
}

static void jn_game_validate_text_size(int32_t size) {
    if (size <= 0) {
        jn_runtime_trap("draw_text: font size must be positive");
    }
}

#ifdef JN_GAME_HEADLESS

static bool g_jn_win_open = false;
static bool g_jn_audio_open = false;
static int32_t g_jn_fps = 60;
static int32_t g_jn_frames = 0;
static bool g_jn_tex_used[JN_GAME_MAX_SLOTS];
static bool g_jn_snd_used[JN_GAME_MAX_SLOTS];

static bool jn_headless_file_exists(const char *path) {
    if (path == NULL || path[0] == '\0') {
        return false;
    }
    FILE *fp = fopen(path, "rb");
    if (fp == NULL) {
        return false;
    }
    fclose(fp);
    return true;
}

void jn_game_open_window(int32_t w, int32_t h, const JnString *title) {
    (void)title;
    jn_game_validate_window(w, h);
    g_jn_win_open = true;
    g_jn_frames = 0;
}

void jn_game_set_fps(int32_t fps) {
    jn_game_validate_fps(fps);
    g_jn_fps = fps;
}

bool jn_game_should_close(void) {
    if (!g_jn_win_open) {
        return true;
    }
    if (g_jn_frames >= JN_HEADLESS_MAX_FRAMES) {
        return true;
    }
    g_jn_frames++;
    return false;
}

void jn_game_close_window(void) {
    for (int i = 0; i < JN_GAME_MAX_SLOTS; i++) {
        g_jn_tex_used[i] = false;
    }
    g_jn_win_open = false;
}

float jn_game_delta_time(void) {
    return 1.0f / (float)g_jn_fps;
}

void jn_game_begin_draw(void) {
}

void jn_game_end_draw(void) {
}

void jn_game_clear(uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    (void)r;
    (void)g;
    (void)b;
    (void)a;
}

void jn_game_draw_rect(int32_t x, int32_t y, int32_t w, int32_t h, uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    (void)x;
    (void)y;
    (void)w;
    (void)h;
    (void)r;
    (void)g;
    (void)b;
    (void)a;
}

void jn_game_draw_circle(int32_t x, int32_t y, float radius, uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    (void)x;
    (void)y;
    jn_game_validate_radius(radius);
    (void)r;
    (void)g;
    (void)b;
    (void)a;
}

void jn_game_draw_text(const JnString *text, int32_t x, int32_t y, int32_t size, uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    (void)text;
    (void)x;
    (void)y;
    jn_game_validate_text_size(size);
    (void)r;
    (void)g;
    (void)b;
    (void)a;
}

bool jn_game_load_texture(const JnString *path, int32_t *out_handle, JnString **out_err) {
    *out_handle = -1;
    *out_err = NULL;
    const char *cpath = jn_string_cstr(path);
    if (!jn_headless_file_exists(cpath)) {
        *out_err = jn_string_from_cstr("load_texture failed: file not found");
        return false;
    }
    for (int32_t i = 0; i < JN_GAME_MAX_SLOTS; i++) {
        if (!g_jn_tex_used[i]) {
            g_jn_tex_used[i] = true;
            *out_handle = i;
            return true;
        }
    }
    *out_err = jn_string_from_cstr("load_texture failed: texture slot table is full");
    return false;
}

void jn_game_draw_texture(int32_t handle, int32_t x, int32_t y) {
    (void)x;
    (void)y;
    if (handle < 0 || handle >= JN_GAME_MAX_SLOTS || !g_jn_tex_used[handle]) {
        jn_runtime_trap("draw_texture: invalid or unloaded texture handle");
    }
}

void jn_game_unload_texture(int32_t handle) {
    if (handle >= 0 && handle < JN_GAME_MAX_SLOTS) {
        g_jn_tex_used[handle] = false;
    }
}

bool jn_game_key_down(int32_t key) {
    (void)key;
    return false;
}

bool jn_game_key_pressed(int32_t key) {
    (void)key;
    return false;
}

int32_t jn_game_mouse_x(void) {
    return 0;
}

int32_t jn_game_mouse_y(void) {
    return 0;
}

bool jn_game_mouse_pressed(int32_t button) {
    (void)button;
    return false;
}

void jn_game_init_audio(void) {
    g_jn_audio_open = true;
}

void jn_game_close_audio(void) {
    for (int i = 0; i < JN_GAME_MAX_SLOTS; i++) {
        g_jn_snd_used[i] = false;
    }
    g_jn_audio_open = false;
}

bool jn_game_load_sound(const JnString *path, int32_t *out_handle, JnString **out_err) {
    *out_handle = -1;
    *out_err = NULL;
    if (!g_jn_audio_open) {
        *out_err = jn_string_from_cstr("load_sound failed: call init_audio() first");
        return false;
    }
    const char *cpath = jn_string_cstr(path);
    if (!jn_headless_file_exists(cpath)) {
        *out_err = jn_string_from_cstr("load_sound failed: file not found");
        return false;
    }
    for (int32_t i = 0; i < JN_GAME_MAX_SLOTS; i++) {
        if (!g_jn_snd_used[i]) {
            g_jn_snd_used[i] = true;
            *out_handle = i;
            return true;
        }
    }
    *out_err = jn_string_from_cstr("load_sound failed: sound slot table is full");
    return false;
}

void jn_game_play_sound(int32_t handle) {
    if (handle < 0 || handle >= JN_GAME_MAX_SLOTS || !g_jn_snd_used[handle]) {
        jn_runtime_trap("play_sound: invalid or unloaded sound handle");
    }
}

void jn_game_unload_sound(int32_t handle) {
    if (handle >= 0 && handle < JN_GAME_MAX_SLOTS) {
        g_jn_snd_used[handle] = false;
    }
}

#else /* Real raylib backend */

#include <raylib.h>

typedef struct JnTexSlot {
    bool used;
    Texture2D tex;
} JnTexSlot;

typedef struct JnSndSlot {
    bool used;
    Sound snd;
} JnSndSlot;

static JnTexSlot g_jn_textures[JN_GAME_MAX_SLOTS];
static JnSndSlot g_jn_sounds[JN_GAME_MAX_SLOTS];
static bool g_jn_audio_ready = false;

static Color jn_make_color(uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    Color c;
    c.r = r;
    c.g = g;
    c.b = b;
    c.a = a;
    return c;
}

void jn_game_open_window(int32_t w, int32_t h, const JnString *title) {
    jn_game_validate_window(w, h);
    InitWindow(w, h, jn_string_cstr(title));
}

void jn_game_set_fps(int32_t fps) {
    jn_game_validate_fps(fps);
    SetTargetFPS(fps);
}

bool jn_game_should_close(void) {
    return WindowShouldClose();
}

void jn_game_close_window(void) {
    for (int i = 0; i < JN_GAME_MAX_SLOTS; i++) {
        if (g_jn_textures[i].used) {
            UnloadTexture(g_jn_textures[i].tex);
            g_jn_textures[i].used = false;
        }
    }
    CloseWindow();
}

float jn_game_delta_time(void) {
    return GetFrameTime();
}

void jn_game_begin_draw(void) {
    BeginDrawing();
}

void jn_game_end_draw(void) {
    EndDrawing();
}

void jn_game_clear(uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    ClearBackground(jn_make_color(r, g, b, a));
}

void jn_game_draw_rect(int32_t x, int32_t y, int32_t w, int32_t h, uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    DrawRectangle(x, y, w, h, jn_make_color(r, g, b, a));
}

void jn_game_draw_circle(int32_t x, int32_t y, float radius, uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    jn_game_validate_radius(radius);
    DrawCircle(x, y, radius, jn_make_color(r, g, b, a));
}

void jn_game_draw_text(const JnString *text, int32_t x, int32_t y, int32_t size, uint8_t r, uint8_t g, uint8_t b, uint8_t a) {
    jn_game_validate_text_size(size);
    DrawText(jn_string_cstr(text), x, y, size, jn_make_color(r, g, b, a));
}

bool jn_game_load_texture(const JnString *path, int32_t *out_handle, JnString **out_err) {
    *out_handle = -1;
    *out_err = NULL;
    const char *cpath = jn_string_cstr(path);
    if (!FileExists(cpath)) {
        *out_err = jn_string_from_cstr("load_texture failed: file not found");
        return false;
    }
    Texture2D tex = LoadTexture(cpath);
    if (tex.id == 0U) {
        *out_err = jn_string_from_cstr("load_texture failed: raylib could not load image");
        return false;
    }
    for (int32_t i = 0; i < JN_GAME_MAX_SLOTS; i++) {
        if (!g_jn_textures[i].used) {
            g_jn_textures[i].used = true;
            g_jn_textures[i].tex = tex;
            *out_handle = i;
            return true;
        }
    }
    UnloadTexture(tex);
    *out_err = jn_string_from_cstr("load_texture failed: texture slot table is full");
    return false;
}

void jn_game_draw_texture(int32_t handle, int32_t x, int32_t y) {
    if (handle < 0 || handle >= JN_GAME_MAX_SLOTS || !g_jn_textures[handle].used) {
        jn_runtime_trap("draw_texture: invalid or unloaded texture handle");
    }
    DrawTexture(g_jn_textures[handle].tex, x, y, WHITE);
}

void jn_game_unload_texture(int32_t handle) {
    if (handle >= 0 && handle < JN_GAME_MAX_SLOTS && g_jn_textures[handle].used) {
        UnloadTexture(g_jn_textures[handle].tex);
        g_jn_textures[handle].used = false;
    }
}

bool jn_game_key_down(int32_t key) {
    return IsKeyDown(key);
}

bool jn_game_key_pressed(int32_t key) {
    return IsKeyPressed(key);
}

int32_t jn_game_mouse_x(void) {
    return GetMouseX();
}

int32_t jn_game_mouse_y(void) {
    return GetMouseY();
}

bool jn_game_mouse_pressed(int32_t button) {
    return IsMouseButtonPressed(button);
}

void jn_game_init_audio(void) {
    if (!g_jn_audio_ready) {
        InitAudioDevice();
        g_jn_audio_ready = true;
    }
}

void jn_game_close_audio(void) {
    for (int i = 0; i < JN_GAME_MAX_SLOTS; i++) {
        if (g_jn_sounds[i].used) {
            UnloadSound(g_jn_sounds[i].snd);
            g_jn_sounds[i].used = false;
        }
    }
    if (g_jn_audio_ready) {
        CloseAudioDevice();
        g_jn_audio_ready = false;
    }
}

bool jn_game_load_sound(const JnString *path, int32_t *out_handle, JnString **out_err) {
    *out_handle = -1;
    *out_err = NULL;
    if (!g_jn_audio_ready) {
        *out_err = jn_string_from_cstr("load_sound failed: call init_audio() first");
        return false;
    }
    const char *cpath = jn_string_cstr(path);
    if (!FileExists(cpath)) {
        *out_err = jn_string_from_cstr("load_sound failed: file not found");
        return false;
    }
    Sound snd = LoadSound(cpath);
    if (snd.stream.buffer == NULL) {
        *out_err = jn_string_from_cstr("load_sound failed: raylib could not load audio");
        return false;
    }
    for (int32_t i = 0; i < JN_GAME_MAX_SLOTS; i++) {
        if (!g_jn_sounds[i].used) {
            g_jn_sounds[i].used = true;
            g_jn_sounds[i].snd = snd;
            *out_handle = i;
            return true;
        }
    }
    UnloadSound(snd);
    *out_err = jn_string_from_cstr("load_sound failed: sound slot table is full");
    return false;
}

void jn_game_play_sound(int32_t handle) {
    if (handle < 0 || handle >= JN_GAME_MAX_SLOTS || !g_jn_sounds[handle].used) {
        jn_runtime_trap("play_sound: invalid or unloaded sound handle");
    }
    PlaySound(g_jn_sounds[handle].snd);
}

void jn_game_unload_sound(int32_t handle) {
    if (handle >= 0 && handle < JN_GAME_MAX_SLOTS && g_jn_sounds[handle].used) {
        UnloadSound(g_jn_sounds[handle].snd);
        g_jn_sounds[handle].used = false;
    }
}

#endif /* JN_GAME_HEADLESS */
