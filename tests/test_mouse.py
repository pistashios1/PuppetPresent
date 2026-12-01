import ctypes
import sys

import pytest

from puppetpresent.mouse import (
    INPUT,
    MOD_NOREPEAT,
    MODIFIERS,
    FakeMouse,
    Rect,
    normalize,
    parse_hotkey,
)

SINGLE = Rect(0, 0, 2560, 1440)
# Second monitor to the LEFT of the primary: the virtual desktop starts at x = -1920.
LEFT_EXTENDED = Rect(-1920, 0, 4480, 1440)


def test_normalize_corners_of_a_single_monitor():
    assert normalize(0, 0, SINGLE) == (0, 0)
    assert normalize(2559, 1439, SINGLE) == (65535, 65535)


def test_normalize_with_a_negative_origin():
    assert normalize(-1920, 0, LEFT_EXTENDED) == (0, 0)
    assert normalize(2559, 1439, LEFT_EXTENDED) == (65535, 65535)
    # The primary monitor's (0, 0) sits 1920 px into the virtual desktop.
    assert normalize(0, 0, LEFT_EXTENDED)[0] == 1920 * 65535 // 4479


def test_normalize_clamps_points_off_the_desktop():
    assert normalize(-5000, 99999, SINGLE) == (0, 65535)


def test_fake_mouse_never_double_presses_or_releases():
    m = FakeMouse()
    m.release()
    m.press()
    m.press()
    m.move(3, 4)
    m.release()
    m.release()
    assert m.calls == [("press",), ("move", 3, 4), ("release",)]


def test_parse_hotkey():
    mods, vk = parse_hotkey("Ctrl+Alt+P")
    assert mods == MODIFIERS["ctrl"] | MODIFIERS["alt"] | MOD_NOREPEAT
    assert vk == ord("P")
    assert parse_hotkey("shift+f9")[1] == 0x78


@pytest.mark.parametrize("bad", ["ctrl+alt+zz", "hyper+p", "ctrl+f13"])
def test_parse_hotkey_rejects_typos(bad):
    with pytest.raises(ValueError):
        parse_hotkey(bad)


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 struct layout")
def test_input_struct_has_the_size_sendinput_expects():
    # SendInput rejects calls whose cbSize doesn't match the real INPUT union size.
    assert ctypes.sizeof(INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
