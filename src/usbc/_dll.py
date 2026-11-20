from __future__ import annotations

import ctypes
import os
from typing import Any, Dict, List, Tuple
from ctypes import (CFUNCTYPE, POINTER, Structure, c_int, c_long, c_short,
                    c_ulong, c_void_p)
from types import SimpleNamespace

VoidPtrFn = CFUNCTYPE(None, c_void_p)               # init end, errors


P = POINTER
CB = c_void_p

FUNCTIONS: Dict[str, Tuple[str, Any, List[Any]]] = {
    "Initialization":     ("?Initialization@@YAHFFP6AXPAX@Z1@Z", c_int, [c_short, c_short, CB, CB]),
    "CloseUSBC":          ("?CloseUSBC@@YAXXZ", None, []),
    "GetVersion":         ("?GetVersion@@YAHPAK@Z", c_int, [P(c_ulong)]),
}


def load(dll_path: str) -> SimpleNamespace:
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(os.path.dirname(dll_path))
    dll = ctypes.CDLL(dll_path)
    funcs: Dict[str, Any] = {}
    for py, (name, restype, argtypes) in FUNCTIONS.items():
        fn = getattr(dll, name)
        fn.restype, fn.argtypes = restype, argtypes
        funcs[py] = fn
    return SimpleNamespace(**funcs)


class _MSG(Structure):
    _fields_ = [("hwnd", c_void_p), ("message", ctypes.c_uint),
                ("wParam", ctypes.c_size_t), ("lParam", ctypes.c_ssize_t),
                ("time", ctypes.c_uint), ("pt_x", c_long), ("pt_y", c_long)]


def pump_messages() -> None:
    user32 = ctypes.windll.user32
    msg = _MSG()
    while user32.PeekMessageA(ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageA(ctypes.byref(msg))
