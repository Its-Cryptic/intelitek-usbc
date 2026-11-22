"""Exceptions and controller error names (from the SDK's ERROR.H)."""
from typing import Dict

ERROR_NAMES: Dict[int, str] = {
    20: "controller is not responding",
    201: "position error too large during motion, or impact",
    300: "emergency stop ON",
    301: "emergency stop OFF",
    530: "error while reading parameters",
    532: "invalid name",
    533: "invalid parameter in configuration file",
    535: "file could not be opened",
    563: "home switch not found",
    569: "homing aborted",
    605: "initialization error",
    901: "home not done",
    903: "control disabled",
    906: "point outside the encoder workspace",
    907: "point outside the joint workspace",
    908: "point outside the Cartesian workspace",
    911: "motion in progress",
    937: "robot home not done",
}


class USBCError(Exception):
    """Base class for errors from this package."""


class ControllerError(USBCError):
    """An error reported by the controller (or simulator) through USBC.dll."""

    def __init__(self, number: int, axis: int = 0, text: str = "") -> None:
        self.number, self.axis, self.text = number, axis, text
        name = ERROR_NAMES.get(number, text or "unknown error")
        super().__init__(f"controller error {number} (axis {axis}): {name}")


class CallFailed(USBCError):
    """A USBC.dll function returned FALSE."""


class Timeout(USBCError):
    """The controller did not report completion in time."""


class MotionNotAllowed(USBCError):
    """A motion command was refused because allow_motion is False."""


class ConfigNotFound(USBCError):
    """USBC.INI is not where the DLL looks for it (next to python.exe)."""
