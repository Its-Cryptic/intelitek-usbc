"""Exceptions raised by usbc."""


class USBCError(Exception):
    """Base class for errors from this package."""


class CallFailed(USBCError):
    """A USBC.dll function returned FALSE."""


class Timeout(USBCError):
    """The controller did not report completion in time."""
