"""Windows-specific click-through window styles and global safety hotkeys."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000

VK_CONTROL = 0x11
VK_MENU = 0x12  # Alt
VK_S = 0x53
VK_P = 0x50
VK_M = 0x4D
VK_Q = 0x51


def make_window_clickthrough(hwnd: int) -> bool:
    """Apply WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE."""
    if sys.platform != "win32" or hwnd <= 0:
        return False

    try:
        user32 = ctypes.windll.user32
        is_64 = ctypes.sizeof(ctypes.c_void_p) == 8
        get_long = user32.GetWindowLongPtrW if is_64 else user32.GetWindowLongW
        set_long = user32.SetWindowLongPtrW if is_64 else user32.SetWindowLongW

        get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        get_long.restype = ctypes.c_ssize_t
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t

        ex_style = get_long(wintypes.HWND(hwnd), GWL_EXSTYLE)
        new_style = (
            ex_style
            | WS_EX_LAYERED
            | WS_EX_TRANSPARENT
            | WS_EX_TOOLWINDOW
            | WS_EX_NOACTIVATE
        )
        set_long(wintypes.HWND(hwnd), GWL_EXSTYLE, new_style)
        return True
    except Exception:
        return False


class GlobalHotkeyPoller:
    """Non-intrusive rising-edge hotkey detector for Ctrl+Alt+{S,P,M,Q}."""

    def __init__(self) -> None:
        self._prev_down: dict[str, bool] = {
            "safe": False,
            "pause": False,
            "mode": False,
            "quit": False,
        }
        self._user32 = ctypes.windll.user32 if sys.platform == "win32" else None
        if self._user32 is not None:
            self._user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
            self._user32.GetAsyncKeyState.restype = ctypes.c_short

    def _is_down(self, vk: int) -> bool:
        if self._user32 is None:
            return False
        return bool(self._user32.GetAsyncKeyState(vk) & 0x8000)

    def poll(self) -> list[str]:
        """Return newly triggered action names ('safe', 'pause', 'mode', 'quit')."""
        if self._user32 is None:
            return []

        ctrl = self._is_down(VK_CONTROL)
        alt = self._is_down(VK_MENU)
        combo_mod = ctrl and alt

        mapping = {
            "safe": VK_S,
            "pause": VK_P,
            "mode": VK_M,
            "quit": VK_Q,
        }
        triggered: list[str] = []
        for action, vk in mapping.items():
            now_down = combo_mod and self._is_down(vk)
            if now_down and not self._prev_down[action]:
                triggered.append(action)
            self._prev_down[action] = now_down
        return triggered
