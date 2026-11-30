"""Display contract. LDtk pixels and physics remain world units at every viewport."""
import ctypes

from pico2d import pico2d as canvas
import sdl2 as s


LOGICAL_SIZE = (960, 540)
WINDOW_SIZE = (1920, 1080)


def set_fullscreen(enabled):
    window = canvas.window
    if enabled:
        display = s.SDL_GetWindowDisplayIndex(window)
        desired, closest = s.SDL_DisplayMode(), s.SDL_DisplayMode()
        desired.w, desired.h = WINDOW_SIZE
        current = s.SDL_DisplayMode()
        if s.SDL_GetCurrentDisplayMode(display, ctypes.byref(current)) == 0:
            desired.refresh_rate = current.refresh_rate
        if not s.SDL_GetClosestDisplayMode(display, ctypes.byref(desired), ctypes.byref(closest)):
            return False
        if (closest.w, closest.h) != WINDOW_SIZE:
            return False
        if s.SDL_SetWindowDisplayMode(window, ctypes.byref(closest)) < 0:
            return False
        return s.SDL_SetWindowFullscreen(window, s.SDL_WINDOW_FULLSCREEN) == 0
    if s.SDL_SetWindowFullscreen(window, 0) < 0:
        return False
    s.SDL_SetWindowSize(window, *LOGICAL_SIZE)
    return True


def configure_display():
    s.SDL_RenderSetLogicalSize(canvas.renderer, *LOGICAL_SIZE)
    canvas.canvas_width, canvas.canvas_height = LOGICAL_SIZE
    s.SDL_SetWindowTitle(canvas.window, b'GLEAM')
