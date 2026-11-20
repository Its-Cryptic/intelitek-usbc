from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import c_void_p
from types import TracebackType
from typing import Any, Callable, Dict, List, Literal, Optional, Type

from . import _dll
from .errors import CallFailed, Timeout

SCORBASE_BIN = r"C:\Intelitek\SCORBASE\BIN"
ASRS2_36 = 236

Mode = Literal["default", "online", "sim", "offline"]

_MODES: Dict[str, int] = {"default": 0, "online": 1, "sim": 2, "offline": 3}


class Controller:
    """An Intelitek USB controller (the ASRS-2x36 by default).

    Example:
        with Controller(mode="sim") as asrs:
            print("initialized")

    mode: "sim" (no hardware), "online" (real controller), "offline"
    """

    def __init__(self, mode: Mode = "sim", system_type: int = ASRS2_36,
                 dll_dir: str = SCORBASE_BIN, timeout: float = 30) -> None:
        if sys.platform != "win32" or ctypes.sizeof(c_void_p) != 4:
            raise OSError("USBC.dll needs Windows and 32-bit Python (py -3-32).")
        if mode not in _MODES:
            raise ValueError(f"mode must be one of {list(_MODES)}")

        self._previous_cwd: str = os.getcwd()
        os.chdir(dll_dir)
        self._f: Any = _dll.load(os.path.join(dll_dir, "USBC.dll"))
        self.mode_requested: Mode = mode
        self._callbacks: List[Any] = []
        self._init_done = False
        self._open = False

        init_cb = self._cb(_dll.VoidPtrFn(self._on_init))
        ok = self._f.Initialization(_MODES[mode], system_type, init_cb, None)
        if not ok:
            os.chdir(self._previous_cwd)
            raise CallFailed(f"Initialization failed (mode={mode}, system type={system_type}).")
        self._open = True
        self._wait(lambda: self._init_done, timeout, "initialization")

    # ------------------------------------------------------------- lifecycle
    def close(self) -> None:
        """Release the controller."""
        if not self._open:
            return
        self._f.CloseUSBC()
        self._open = False
        os.chdir(self._previous_cwd)

    def __enter__(self) -> Controller:
        return self

    def __exit__(self, exc_type: Optional[Type[BaseException]],
                 exc: Optional[BaseException],
                 tb: Optional[TracebackType]) -> Literal[False]:
        self.close()
        return False

    # ------------------------------------------------------------- internals
    def _cb(self, fn: Any) -> c_void_p:
        self._callbacks.append(fn)
        return ctypes.cast(fn, c_void_p)

    def _on_init(self, _: Any) -> None:
        self._init_done = True

    def _pump(self, seconds: float) -> None:
        end = time.time() + seconds
        while True:
            _dll.pump_messages()
            if time.time() >= end:
                return
            time.sleep(0.005)

    def _wait(self, done: Callable[[], bool], timeout: float, what: str) -> None:
        end = time.time() + timeout
        while not done():
            if time.time() > end:
                raise Timeout(f"timed out after {timeout} s waiting for {what}")
            self._pump(0.02)
