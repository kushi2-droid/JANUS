# JANUS Language Specification — v0.5

Status: **Approved — locked for v0.5.**

This specification extends v0.1–v0.4 with the locked **v0.5** scope from `SKILL.md`:

- Calling C functions from JANUS via `extern fn` inside `unsafe { ... }` blocks, with `--include` / `--link` CLI flags
- C-interop scalar types: `i32`, `u8`, and `f32` (explicit conversions)
- A safe `game` module (`stdlib/game.jn` + `runtime/jn_game.h/.c`) over **raylib** using `struct Color { r: u8, g: u8, b: u8, a: u8 }`
- Headless stub backend (`-DJN_GAME_HEADLESS`) for CI compilation and leak checks
- Milestone: **playable 2D Pong game** (`games/pong.jn`, coverage task `P05`)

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

## 3. Locked Design Decisions (V5-OQ-1 through V5-OQ-7)

- **V5-OQ-1 (raylib installation):** Install `mingw-w64-ucrt-x86_64-raylib` via MSYS2 `pacman` (`pacman -S mingw-w64-ucrt-x86_64-raylib`), and document the command in `README.md`.
- **V5-OQ-2 (`extern fn` & link flags):** `extern fn name(a: Type) -> Ret` paired with explicit `--include <dir>` / `--link <lib>` CLI flags.
- **V5-OQ-3 (`unsafe` boundary):** Require `unsafe { ... }` around all raw `extern fn` calls; keep `stdlib/game.jn` exposing a safe API.
- **V5-OQ-4 (Scalar types):** Add `i32`, `u8`, and `f32` only in v0.5 (covering raylib's C ABI cleanly).
- **V5-OQ-5 (Color representation):** Use `struct Color { r: u8, g: u8, b: u8, a: u8 }` plus preset color helpers in `stdlib/game.jn`.
- **V5-OQ-6 (Headless CI):** Compile `runtime/jn_game.c` against a headless stub/mock backend (`-DJN_GAME_HEADLESS`) in CI while running interactive playtests locally with raylib.
- **V5-OQ-7 (Milestone `P05`):** Build `games/pong.jn` with paddle/ball physics, scoring, reset state, and bounce/score sound hooks.
