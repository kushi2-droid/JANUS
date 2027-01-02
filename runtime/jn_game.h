#ifndef JN_GAME_H
#define JN_GAME_H

#include <stdbool.h>
#include <stdint.h>

#include "jn_string.h"

/* Window and loop */
void jn_game_open_window(int32_t w, int32_t h, const JnString *title);
void jn_game_set_fps(int32_t fps);
bool jn_game_should_close(void);
void jn_game_close_window(void);
float jn_game_delta_time(void);

/* Drawing */
void jn_game_begin_draw(void);
void jn_game_end_draw(void);
void jn_game_clear(uint8_t r, uint8_t g, uint8_t b, uint8_t a);
void jn_game_draw_rect(int32_t x, int32_t y, int32_t w, int32_t h, uint8_t r, uint8_t g, uint8_t b, uint8_t a);
void jn_game_draw_circle(int32_t x, int32_t y, float radius, uint8_t r, uint8_t g, uint8_t b, uint8_t a);
void jn_game_draw_text(const JnString *text, int32_t x, int32_t y, int32_t size, uint8_t r, uint8_t g, uint8_t b, uint8_t a);

/* Textures (safe integer handles) */
bool jn_game_load_texture(const JnString *path, int32_t *out_handle, JnString **out_err);
void jn_game_draw_texture(int32_t handle, int32_t x, int32_t y);
void jn_game_unload_texture(int32_t handle);

/* Keyboard and mouse */
bool jn_game_key_down(int32_t key);
bool jn_game_key_pressed(int32_t key);
int32_t jn_game_mouse_x(void);
int32_t jn_game_mouse_y(void);
bool jn_game_mouse_pressed(int32_t button);

/* Audio (safe integer handles) */
void jn_game_init_audio(void);
void jn_game_close_audio(void);
bool jn_game_load_sound(const JnString *path, int32_t *out_handle, JnString **out_err);
void jn_game_play_sound(int32_t handle);
void jn_game_unload_sound(int32_t handle);

#endif /* JN_GAME_H */
