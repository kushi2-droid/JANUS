# JANUS Language Specification — v0.5 (Draft)

Status: **Draft — awaiting owner approval before v0.5 implementation.**

This specification extends v0.1–v0.4 with the **v0.5** scope from `SKILL.md`:

- Calling C functions from JANUS (explicit, clearly marked FFI boundary)
- Fixed-width numeric / systems interop types reserved in `SKILL.md` (`i8`, `i16`, `i32`, `u8`, `u16`, `u32`, `u64`, `f32`, `usize`)
- A `game` module over **raylib** (window, drawing, sprites, keyboard, mouse, sound)
- Milestone: **playable 2D game with graphics and sound** (coverage task `P05`)

> **Host finding (checked 2026-12-29):** `raylib.h` is **not** currently installed at `C:\msys64\ucrt64\include\raylib.h` or `C:\raylib\include\raylib.h` on this Windows host. GCC 16.1.0 (MSYS2 UCRT64) is installed; raylib can be installed via `pacman -S mingw-w64-ucrt-x86_64-raylib` (see `V5-OQ-1`).

Do not start coding v0.5 until `V5-OQ-1` through `V5-OQ-7` below are approved.

---

## 1. Calling C Functions (`extern fn` & `unsafe`)

Proposed minimal surface (see `V5-OQ-2`, `V5-OQ-3`):

```janus
extern fn c_sin(x: f64) -> f64

fn main() {
    unsafe {
        let y = c_sin(1.0)
        print(y)
    }
}
```

- `extern fn` declarations specify name, parameter types, and return type.
- Calls to `extern fn` must occur inside `unsafe { ... }` so unchecked C code is visibly separated from safe JANUS code (`SKILL.md`: *"Unsafe code must be clearly marked"*).
- `compiler/cli.py` accepts optional `--link <lib>` / C header configuration for linking external libraries such as `raylib`.

---

## 2. `game` Module over raylib (`stdlib/game.jn` + `runtime/jn_game.h/.c`)

A thin safe wrapper over raylib so user game code never writes `unsafe`:

- **Window & loop:** `open_window(w: i64, h: i64, title: String)`, `set_fps(fps: i64)`, `should_close() -> bool`, `close_window()`, `delta_time() -> f64`
- **Drawing:** `begin_draw()`, `end_draw()`, `clear(r, g, b)`, `draw_rect(x, y, w, h, r, g, b)`, `draw_circle(x, y, radius, r, g, b)`, `draw_text(text, x, y, size, r, g, b)`
- **Sprites:** `load_texture(path: String) -> Result<Texture, String>`, `draw_texture(tex, x, y)`, `unload_texture(tex)`
- **Keyboard & mouse:** `key_down(key: i64) -> bool`, `key_pressed(key: i64) -> bool`, `mouse_x() -> i64`, `mouse_y() -> i64`, `mouse_pressed(button: i64) -> bool`
- **Sound:** `init_audio()`, `close_audio()`, `load_sound(path: String) -> Result<Sound, String>`, `play_sound(snd)`, `unload_sound(snd)`

All resource handles (`Texture`, `Sound`) are ARC-managed or explicitly unloadable without leaking JANUS memory.

---

## 3. Open Questions (Require Owner Approval Before Coding)

- **V5-OQ-1 (raylib installation):** Should we install `mingw-w64-ucrt-x86_64-raylib` via MSYS2 `pacman`, vendor prebuilt raylib headers/libs, or target a different path?
- **V5-OQ-2 (`extern fn` syntax):** Confirm `extern fn name(a: Type) -> Ret` with optional `extern "header.h" fn ...` or CLI `--include`/`--link` flags.
- **V5-OQ-3 (`unsafe` scope):** Require `unsafe { ... }` around all `extern fn` calls, while keeping `stdlib/game.jn` wrappers safe to call from normal JANUS code?
- **V5-OQ-4 (C-interop primitive types):** Add all reserved scalar types (`i8`, `i16`, `i32`, `u8`, `u16`, `u32`, `u64`, `f32`, `usize`) in v0.5, or start with `i32`/`u8`/`f32` and defer the rest?
- **V5-OQ-5 (Color representation):** Use a `struct Color { r: i64, g: i64, b: i64, a: i64 }` helper or plain `(r, g, b)` integer parameters in `stdlib/game.jn`?
- **V5-OQ-6 (Headless testing in CI):** Since GitHub Actions Linux runners have no display/audio device, should CI verify `runtime/jn_game.c` compiles with `-std=c11 -Wall -Wextra -Werror` behind a mock/stub test target while interactive playtesting runs locally?
- **V5-OQ-7 (Milestone 2D game):** Which 2D game should prove v0.5 (`games/pong.jn`, `games/breakout.jn`, or `games/catcher.jn`)?
