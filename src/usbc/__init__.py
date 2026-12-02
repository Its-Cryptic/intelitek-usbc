"""usbc: a Python interface to Intelitek USB robot controllers (USBC.dll).

    from usbc import Controller

    with Controller(mode="sim") as asrs:
        asrs.control_on()
        asrs.home()
        asrs.move_relative(axis=1, delta=10000)
        print(asrs.position().joints)

Requires Windows, 32-bit Python, and SCORBASE installed. Run
usbc.setup_config() once per Python installation.
"""
from .controller import (ASRS2_36, SCORBASE_BIN, Controller, ControllerConfig,
                         Mode, Position, Sample, StreamKind, config_dir,
                         setup_config)
from .errors import (CallFailed, ConfigNotFound, ControllerError,
                     MotionNotAllowed, Timeout, USBCError)

__version__ = "0.1.0"
__all__ = ["Controller", "ControllerConfig", "Mode", "StreamKind",
           "Position", "Sample", "setup_config", "config_dir",
           "ASRS2_36", "SCORBASE_BIN", "USBCError", "ControllerError",
           "CallFailed", "Timeout", "MotionNotAllowed", "ConfigNotFound"]
