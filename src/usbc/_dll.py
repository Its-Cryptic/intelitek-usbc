from __future__ import annotations

import ctypes
import os
from typing import Any, Dict, List, Tuple
from ctypes import (CFUNCTYPE, POINTER, Structure, c_char, c_char_p, c_int,
                    c_long, c_short, c_ubyte, c_ulong, c_void_p)
from types import SimpleNamespace

TOTAL_AXES = 8
RobotData = c_long * TOTAL_AXES

VoidPtrFn = CFUNCTYPE(None, c_void_p)               # init end, errors
LongArrayFn = CFUNCTYPE(None, POINTER(c_long))      # RobotData (joints, enc, xyz ...)
ByteFn = CFUNCTYPE(None, POINTER(c_ubyte))          # homing / motion codes


class ErrorInfo(Structure):        # Extern.h (ANSI build: TCHAR is char)
    _fields_ = [("lNumber", c_long), ("cAxis", c_char),
                ("ulReserved1", c_ulong), ("ulReserved2", c_ulong),
                ("cOptional", c_char * 81)]


class ConfigData(Structure):       # USBCDEF.h
    _fields_ = [("m_sMode", c_short), ("m_sType", c_short * TOTAL_AXES),
                ("m_szUSBC_SoftVer", c_char * 24), ("m_sContrType", c_short),
                ("m_sAxes", c_short * 3), ("m_sPoints", c_short * 3),
                ("m_sNumOfAxes", c_short), ("m_sGripper", c_short),
                ("m_sNumDIn", c_short), ("m_sNumDOut", c_short),
                ("m_sNumAIn", c_short), ("m_sNumAOut", c_short),
                ("m_sGripperRange", c_short),
                ("m_szDeviceID1", c_char * 16), ("m_szDeviceID2", c_char * 16)]


P = POINTER
CB = c_void_p

FUNCTIONS: Dict[str, Tuple[str, Any, List[Any]]] = {
    "Initialization":     ("?Initialization@@YAHFFP6AXPAX@Z1@Z", c_int, [c_short, c_short, CB, CB]),
    "CloseUSBC":          ("?CloseUSBC@@YAXXZ", None, []),
    "GetVersion":         ("?GetVersion@@YAHPAK@Z", c_int, [P(c_ulong)]),
    "GetConfig":          ("?GetConfig@@YAHAAVConfigData@@@Z", c_int, [P(ConfigData)]),
    "GetMode":            ("?GetMode@@YAFXZ", c_short, []),
    "IsOnLineOk":         ("?IsOnLineOk@@YAHXZ", c_int, []),
    "IsEmergency":        ("?IsEmergency@@YAHXZ", c_int, []),
    "GetCurrentPosition": ("?GetCurrentPosition@@YAHPAY07J00@Z", c_int, [P(RobotData)] * 3),
    "Control":            ("?Control@@YAHEH@Z", c_int, [c_ubyte, c_int]),
    "Stop":               ("?Stop@@YAHE@Z", c_int, [c_ubyte]),
    "Home":               ("?Home@@YAHEP6AXPAX@Z@Z", c_int, [c_ubyte, CB]),
    "Speed":              ("?Speed@@YAHEJ@Z", c_int, [c_ubyte, c_long]),
    "WatchMotion":        ("?WatchMotion@@YAP6AXPAX@ZP6AX0@Z1@Z", c_void_p, [CB, CB]),
    "DefineVector":       ("?DefineVector@@YAHEPADF@Z", c_int, [c_ubyte, c_char_p, c_short]),
    "SetJoints":          ("?SetJoints@@YAHPADFPAJFJ@Z", c_int, [c_char_p, c_short, P(c_long), c_short, c_long]),
    "Teach":              ("?Teach@@YAHPADFPAJFJ@Z", c_int, [c_char_p, c_short, P(c_long), c_short, c_long]),
    "MoveJoint":          ("?MoveJoint@@YAHPADF0F@Z", c_int, [c_char_p, c_short, c_char_p, c_short]),
    "MoveLinear":         ("?MoveLinear@@YAHPADF0F@Z", c_int, [c_char_p, c_short, c_char_p, c_short]),
    "EnterManual":        ("?EnterManual@@YAHF@Z", c_int, [c_short]),
    "MoveManual":         ("?MoveManual@@YAHEJ@Z", c_int, [c_ubyte, c_long]),
    "CloseManual":        ("?CloseManual@@YAHXZ", c_int, []),
    "WatchJoint":         ("?WatchJoint@@YAHP6AXPAX@Z@Z", c_int, [CB]),
    "CloseWatchJoint":    ("?CloseWatchJoint@@YAHXZ", c_int, []),
    "ShowJoint":          ("?ShowJoint@@YAHP6AXPAX@Z@Z", c_int, [CB]),
    "CloseJoint":         ("?CloseJoint@@YAHXZ", c_int, []),
    "ShowEnco":           ("?ShowEnco@@YAHP6AXPAX@Z@Z", c_int, [CB]),
    "CloseEnco":          ("?CloseEnco@@YAHXZ", c_int, []),
    "ShowXYZ":            ("?ShowXYZ@@YAHP6AXPAX@Z@Z", c_int, [CB]),
    "CloseXYZ":           ("?CloseXYZ@@YAHXZ", c_int, []),
    "ShowPositErr":       ("?ShowPositErr@@YAHP6AXPAX@Z@Z", c_int, [CB]),
    "ClosePositErr":      ("?ClosePositErr@@YAHXZ", c_int, []),
    "ShowTorque":         ("?ShowTorque@@YAHEP6AXPAX@Z@Z", c_int, [c_ubyte, CB]),
    "CloseTorque":        ("?CloseTorque@@YAHXZ", c_int, []),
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
