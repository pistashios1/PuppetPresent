"""M3 mouse backends: real Windows input via SendInput, and a fake that records calls for tests.

Coordinates are virtual-desktop pixels (physical, once the process is DPI aware): the primary
monitor's top-left is (0, 0) and monitors left of / above it have negative coordinates.

Windows UIPI: input from a normal process can't reach windows running as administrator
(e.g. an elevated Task Manager); run PuppetPresent as administrator to control those.
"""

import ctypes
import sys
import threading
from typing import NamedTuple, Protocol


class Rect(NamedTuple):
    left: int
    top: int
    width: int
    height: int


def normalize(x: int, y: int, desktop: Rect) -> tuple[int, int]:
    """Virtual-desktop px -> SendInput's 0-65535 absolute range over the whole virtual desktop."""
    nx = (x - desktop.left) * 65535 // max(desktop.width - 1, 1)
    ny = (y - desktop.top) * 65535 // max(desktop.height - 1, 1)
    return min(max(nx, 0), 65535), min(max(ny, 0), 65535)


class MouseBackend(Protocol):
    down: bool

    def move(self, x: int, y: int) -> None: ...
    def press(self) -> None: ...
    def release(self) -> None: ...


class FakeMouse:
    """Records calls instead of moving anything; same press/release rules as Win32Mouse."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.down = False

    def move(self, x: int, y: int) -> None:
        self.calls.append(("move", x, y))

    def press(self) -> None:
        if not self.down:
            self.down = True
            self.calls.append(("press",))

    def release(self) -> None:
        if self.down:
            self.down = False
            self.calls.append(("release",))


# --- Win32 ---------------------------------------------------------------------------------------

MOUSEEVENTF_MOVE, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0001, 0x0002, 0x0004
MOUSEEVENTF_VIRTUALDESK, MOUSEEVENTF_ABSOLUTE = 0x4000, 0x8000
INPUT_MOUSE = 0
SM_CXSCREEN, SM_CYSCREEN = 0, 1
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_ulong),
        ("wParamL", ctypes.c_ushort),
        ("wParamH", ctypes.c_ushort),
    ]


class _INPUTUNION(ctypes.Union):
    # All three members, so the union (and INPUT) has the size SendInput expects.
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _INPUTUNION)]


def make_dpi_aware() -> None:
    """Report real pixels instead of scaled ones, so cursor maths matches the screen at any %."""
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 (Windows 10 1703+)
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except AttributeError:
        pass
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE


def virtual_desktop() -> Rect:
    m = ctypes.windll.user32.GetSystemMetrics
    return Rect(
        m(SM_XVIRTUALSCREEN), m(SM_YVIRTUALSCREEN), m(SM_CXVIRTUALSCREEN), m(SM_CYVIRTUALSCREEN)
    )


def primary_monitor() -> Rect:
    m = ctypes.windll.user32.GetSystemMetrics
    return Rect(0, 0, m(SM_CXSCREEN), m(SM_CYSCREEN))


def double_click_ms() -> int:
    return ctypes.windll.user32.GetDoubleClickTime() if sys.platform == "win32" else 500


class Win32Mouse:
    def __init__(self) -> None:
        self.desktop = virtual_desktop()
        self.down = False
        self._send = ctypes.windll.user32.SendInput
        self._send.argtypes = (ctypes.c_uint, ctypes.POINTER(INPUT), ctypes.c_int)
        self._send.restype = ctypes.c_uint

    def _input(self, flags: int, dx: int = 0, dy: int = 0) -> None:
        event = INPUT(type=INPUT_MOUSE, u=_INPUTUNION(mi=MOUSEINPUT(dx=dx, dy=dy, dwFlags=flags)))
        if self._send(1, ctypes.byref(event), ctypes.sizeof(INPUT)) != 1:
            raise ctypes.WinError()

    def move(self, x: int, y: int) -> None:
        nx, ny = normalize(x, y, self.desktop)
        self._input(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, nx, ny)

    def press(self) -> None:
        if not self.down:
            self._input(MOUSEEVENTF_LEFTDOWN)
            self.down = True

    def release(self) -> None:
        # Mark released first: if SendInput fails we must not keep retrying a stuck state.
        if self.down:
            self.down = False
            self._input(MOUSEEVENTF_LEFTUP)


# --- Pause hotkey --------------------------------------------------------------------------------

MODIFIERS = {"alt": 0x0001, "ctrl": 0x0002, "shift": 0x0004, "win": 0x0008}
MOD_NOREPEAT, WM_HOTKEY, WM_QUIT = 0x4000, 0x0312, 0x0012


def parse_hotkey(text: str) -> tuple[int, int]:
    """'ctrl+alt+p' -> (RegisterHotKey modifiers, virtual-key code). Letters, digits, F1-F12."""
    *mods, key = text.lower().replace(" ", "").split("+")
    try:
        modifiers = sum(MODIFIERS[m] for m in mods)
    except KeyError as e:
        raise ValueError(f"unknown modifier {e} in {text!r}") from None
    if len(key) == 1 and key.isalnum():
        vk = ord(key.upper())
    elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        vk = 0x70 + int(key[1:]) - 1
    else:
        raise ValueError(f"unsupported key {key!r} in {text!r}")
    return modifiers | MOD_NOREPEAT, vk


class PauseHotkey:
    """Global hotkey on its own thread; `on_press` runs on that thread each time it's pressed."""

    def __init__(self, text: str, on_press) -> None:
        self.modifiers, self.vk = parse_hotkey(text)
        self.on_press = on_press
        self.ok = False
        self.registered = threading.Event()
        self._thread_id = 0
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def start(self) -> bool:
        """Returns False if Windows refused the hotkey (e.g. another app already uses it)."""
        self._thread.start()
        self.registered.wait(timeout=2)
        return self.ok

    def _loop(self) -> None:
        import ctypes.wintypes  # Windows-only module; imported here so tests run anywhere

        user32 = ctypes.windll.user32
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        # Must register on the thread that pumps the messages.
        self.ok = bool(user32.RegisterHotKey(None, 1, self.modifiers, self.vk))
        self.registered.set()
        if not self.ok:
            return
        msg = ctypes.wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self.on_press()
        user32.UnregisterHotKey(None, 1)

    def stop(self) -> None:
        if self._thread_id:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
