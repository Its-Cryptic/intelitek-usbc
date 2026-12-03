from __future__ import annotations

import ctypes
import os
import shutil
import sys
import time
from collections import deque
from ctypes import byref, c_long, c_void_p
from types import TracebackType
from typing import (Any, Callable, Deque, Dict, Iterator, List, Literal,
                    NamedTuple, NoReturn, Optional, Sequence, Type, TypedDict)

from . import _dll
from .errors import (CallFailed, ConfigNotFound, ControllerError,
                     MotionNotAllowed, Timeout)

SCORBASE_BIN = r"C:\Intelitek\SCORBASE\BIN"
ASRS2_36 = 236

Mode = Literal["default", "online", "sim", "offline"]
StreamKind = Literal["joints", "encoders", "xyz", "position_error", "torque"]

_MODES: Dict[str, int] = {"default": 0, "online": 1, "sim": 2, "offline": 3}
_MODE_NAMES: Dict[int, str] = {0: "transition", 1: "online", 2: "sim", 3: "offline"}
_STREAMS: Dict[str, "tuple[str, str]"] = {
    "joints": ("ShowJoint", "CloseJoint"),
    "encoders": ("ShowEnco", "CloseEnco"),
    "xyz": ("ShowXYZ", "CloseXYZ"),
    "position_error": ("ShowPositErr", "ClosePositErr"),
    "torque": ("ShowTorque", "CloseTorque"),
}
_HOME_FINISHED = 0x40      # DESCRIPTION USBC.rtf: 0xFF started, 1..8 axis, 0x40 ended
_ROBOT, _ALL = ord("A"), ord("&")
_ABS_JOINT, _ABS_XYZ = 0, 1
_VECTOR = b"PYUSBC"


class Position(NamedTuple):
    encoders: List[int]   # encoder counts, one per robot axis
    joints: List[int]     # joint values, one per robot axis
    xyz: List[int]        # x, y, z, pitch, roll


class Sample(NamedTuple):
    time: float           # time.time() when it arrived
    values: List[int]


class ControllerConfig(TypedDict):
    controller_type: int
    axes_total: int
    robot_axes: int
    digital_inputs: int
    digital_outputs: int
    firmware: str


def config_dir() -> str:
    if sys.platform == "win32":
        buf = ctypes.create_unicode_buffer(2**15)
        if ctypes.windll.kernel32.GetModuleFileNameW(None, buf, len(buf)):
            return os.path.dirname(buf.value)
    return os.path.dirname(sys.executable)


def _ini_value(key: str, ini: str = "USBC.INI") -> Optional[str]:
    try:
        with open(os.path.join(config_dir(), ini), encoding="latin-1") as f:
            for line in f:
                name, sep, value = line.partition("=")
                if sep and name.strip().lower() == key.lower():
                    return value.split("//")[0].strip()
    except OSError:
        pass
    return None


def setup_config(scorbase_bin: str = SCORBASE_BIN) -> str:
    target = config_dir()
    for name in os.listdir(scorbase_bin):
        if name.lower().endswith(".ini"):
            shutil.copy2(os.path.join(scorbase_bin, name), target)
    shutil.copytree(os.path.join(scorbase_bin, "Par"), os.path.join(target, "Par"),
                    dirs_exist_ok=True)
    return target


class Controller:
    """An Intelitek USB controller (the ASRS-2x36 by default).

    Example:
        with Controller(mode="sim") as asrs:
            asrs.control_on()
            asrs.home()
            asrs.move_relative(axis=1, delta=10000)
            print(asrs.position().joints)

    mode: "sim" (no hardware), "online" (real controller), "offline"
    allow_motion:  must be True to move the real robot in online mode
    """

    num_axes: int
    config: ControllerConfig
    errors: List[ControllerError]
    allow_motion: bool

    def __init__(self, mode: Mode = "sim", system_type: int = ASRS2_36,
                 allow_motion: bool = False, dll_dir: str = SCORBASE_BIN,
                 timeout: float = 30) -> None:
        if sys.platform != "win32" or ctypes.sizeof(c_void_p) != 4:
            raise OSError("USBC.dll needs Windows and 32-bit Python (py -3-32).")
        if not os.path.exists(os.path.join(config_dir(), "USBC.INI")):
            raise ConfigNotFound(
                f"No USBC.INI in {config_dir()}. Run usbc.setup_config() once.")
        if mode not in _MODES:
            raise ValueError(f"mode must be one of {list(_MODES)}")

        self._previous_cwd: str = os.getcwd()
        os.chdir(dll_dir)
        self._f: Any = _dll.load(os.path.join(dll_dir, "USBC.dll"))
        self.mode_requested: Mode = mode
        self.allow_motion = allow_motion or mode != "online"
        self.errors = []
        self._callbacks: List[Any] = []
        self._init_done = False
        self._motion_done = True
        self._home_codes: List[int] = []
        self._joint_listeners: List[Callable[[Sample], None]] = []
        self._open = False
        self.num_axes = 4

        init_cb = self._cb(_dll.VoidPtrFn(self._on_init))
        error_cb = self._cb(_dll.VoidPtrFn(self._on_error))
        ok = self._f.Initialization(_MODES[mode], system_type, init_cb, error_cb)
        if not ok:
            os.chdir(self._previous_cwd)
            self._raise_last_error(
                f"Initialization failed (mode={mode}, system type={system_type}). "
                f"USBC.INI in {config_dir()} loads ConfigFile={_ini_value('ConfigFile')!r}; "
                "it must be the configuration for this system type "
                "(ASRS2_36CONF.INI for the ASRS-2x36). "
                f"Details may be in {os.path.join(config_dir(), 'USBC.LOG')}")
        self._open = True
        self._wait(lambda: self._init_done, timeout, "initialization")

        self._f.WatchMotion(self._cb(_dll.ByteFn(self._on_motion_end)), None)
        self._f.WatchJoint(self._cb(_dll.LongArrayFn(self._on_joint)))
        self._f.DefineVector(_ROBOT, _VECTOR, 10)  # target points live here

        config = _dll.ConfigData()
        self._f.GetConfig(byref(config))
        self.num_axes = int(config.m_sAxes[0] or config.m_sNumOfAxes or 4)
        self.config = {
            "controller_type": int(config.m_sContrType),
            "axes_total": int(config.m_sNumOfAxes),
            "robot_axes": self.num_axes,
            "digital_inputs": int(config.m_sNumDIn),
            "digital_outputs": int(config.m_sNumDOut),
            "firmware": config.m_szUSBC_SoftVer.decode("ascii", "replace"),
        }

    # ------------------------------------------------------------- lifecycle
    def close(self) -> None:
        """Stop motion, turn control off and release the controller."""
        if not self._open:
            return
        try:
            self._f.Stop(_ALL)
            self._f.Control(_ALL, 0)
            self._f.CloseWatchJoint()
        finally:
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

    # ---------------------------------------------------------------- status
    @property
    def mode(self) -> str:
        return _MODE_NAMES.get(int(self._f.GetMode()), "unknown")

    @property
    def online(self) -> bool:
        return bool(self._f.IsOnLineOk())

    @property
    def emergency(self) -> bool:
        return bool(self._f.IsEmergency())

    def position(self) -> Position:
        enc, jnt, xyz = _dll.RobotData(), _dll.RobotData(), _dll.RobotData()
        self._check(self._f.GetCurrentPosition(byref(enc), byref(jnt), byref(xyz)),
                    "GetCurrentPosition")
        n = self.num_axes
        return Position(list(enc)[:n], list(jnt)[:n], list(xyz)[:5])

    # --------------------------------------------------------------- control
    def control_on(self) -> None:
        self._require_motion()
        self._check(self._f.Control(_ALL, 1), "Control on")
        self.wait(0.2)

    def control_off(self) -> None:
        self._check(self._f.Control(_ALL, 0), "Control off")

    def stop(self) -> None:
        self._f.Stop(_ALL)

    def home(self, timeout: float = 180) -> None:
        self._require_motion()
        self._home_codes.clear()
        self._check(self._f.Home(_ROBOT, self._cb(_dll.ByteFn(self._on_home))), "Home")
        self._wait(lambda: _HOME_FINISHED in self._home_codes, timeout, "homing")

    def speed(self, percent: float) -> None:
        self._check(self._f.Speed(_ROBOT, max(1, min(100, int(percent)))), "Speed")

    # ---------------------------------------------------------------- motion
    def move_joints(self, joints: Sequence[int], wait: bool = True,
                    timeout: float = 120) -> None:
        self._require_motion()
        if len(joints) != self.num_axes:
            raise ValueError(f"expected {self.num_axes} joint values, got {len(joints)}")
        coords = (c_long * self.num_axes)(*[int(j) for j in joints])
        self._check(self._f.SetJoints(_VECTOR, 1, coords, self.num_axes, _ABS_JOINT),
                    "SetJoints (target outside limits?)")
        self._start_move(self._f.MoveJoint, wait, timeout)

    def move_relative(self, axis: int, delta: int, wait: bool = True,
                      timeout: float = 120) -> None:
        joints = self.position().joints
        joints[axis - 1] += int(delta)
        self.move_joints(joints, wait, timeout)

    def move_xyz(self, xyz: Sequence[int], linear: bool = False, wait: bool = True,
                 timeout: float = 120) -> None:
        self._require_motion()
        coords = (c_long * len(xyz))(*[int(v) for v in xyz])
        self._check(self._f.Teach(_VECTOR, 1, coords, len(xyz), _ABS_XYZ),
                    "Teach (point outside the workspace?)")
        self._start_move(self._f.MoveLinear if linear else self._f.MoveJoint, wait, timeout)

    def jog(self, axis: int, velocity: int, seconds: float) -> None:
        self._require_motion()
        self._check(self._f.EnterManual(0), "EnterManual")  # 0 = encoder mode
        try:
            self._f.MoveManual(axis, int(velocity))
            self.wait(seconds)
        finally:
            self._f.CloseManual()

    def wait_motion(self, timeout: float = 120) -> None:
        self._wait(lambda: self._motion_done, timeout, "motion")

    # ------------------------------------------------------------ streaming
    def stream(self, kind: StreamKind = "joints",
               seconds: Optional[float] = None) -> Iterator[Sample]:
        show, close = _STREAMS[kind]
        buffer: Deque[Sample] = deque()
        n = 5 if kind == "xyz" else self.num_axes

        def on_values(p: Any) -> None:
            buffer.append(Sample(time.time(), [p[i] for i in range(n)]))

        cb = self._cb(_dll.LongArrayFn(on_values))
        args = (_ROBOT, cb) if kind == "torque" else (cb,)
        self._check(getattr(self._f, show)(*args), show)
        end = None if seconds is None else time.time() + seconds
        try:
            while end is None or time.time() < end:
                self._pump(0.01)
                while buffer:
                    yield buffer.popleft()
        finally:
            getattr(self._f, close)()

    def on_joints(self, callback: Callable[[Sample], None]) -> None:
        self._joint_listeners.append(callback)

    def wait(self, seconds: float) -> None:
        self._pump(seconds)

    # ------------------------------------------------------------- internals
    def _cb(self, fn: Any) -> c_void_p:
        self._callbacks.append(fn)
        return ctypes.cast(fn, c_void_p)

    def _on_init(self, _: Any) -> None:
        self._init_done = True

    def _on_error(self, ptr: Optional[int]) -> None:
        if ptr:
            info = ctypes.cast(ptr, ctypes.POINTER(_dll.ErrorInfo)).contents
            self.errors.append(ControllerError(
                info.lNumber, ord(info.cAxis), info.cOptional.decode("ascii", "replace")))

    def _on_motion_end(self, _: Any) -> None:
        self._motion_done = True

    def _on_home(self, code: Any) -> None:
        self._home_codes.append(int(code[0]))

    def _on_joint(self, ptr: Any) -> None:
        if self._joint_listeners:
            sample = Sample(time.time(), [ptr[i] for i in range(self.num_axes)])
            for listener in self._joint_listeners:
                listener(sample)

    def _pump(self, seconds: float) -> None:
        end = time.time() + seconds
        while True:
            _dll.pump_messages()
            if time.time() >= end:
                return
            time.sleep(0.005)

    def _wait(self, done: Callable[[], bool], timeout: float, what: str) -> None:
        errors_before = len(self.errors)
        end = time.time() + timeout
        while not done():
            if len(self.errors) > errors_before:
                raise self.errors[-1]
            if time.time() > end:
                raise Timeout(f"timed out after {timeout} s waiting for {what}")
            self._pump(0.02)

    def _start_move(self, move_fn: Any, wait: bool, timeout: float) -> None:
        self._motion_done = False
        if not move_fn(_VECTOR, 1, None, 0):
            self._motion_done = True
            self._raise_last_error("Move refused (control off, not homed, or out of range?)")
        if wait:
            self.wait_motion(timeout)

    def _require_motion(self) -> None:
        if not self.allow_motion:
            raise MotionNotAllowed(
                "Motion on the real robot needs Controller(..., allow_motion=True), "
                "permission, and someone at the emergency stop.")

    def _check(self, ok: int, what: str) -> None:
        if not ok:
            self._raise_last_error(f"{what} failed")

    def _raise_last_error(self, message: str) -> NoReturn:
        self._pump(0.1)  # let any error callback arrive first
        if self.errors:
            raise CallFailed(f"{message}: {self.errors[-1]}")
        raise CallFailed(message)
