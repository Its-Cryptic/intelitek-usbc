# usbc

Python interface to Intelitek USB robot controllers through `USBC.dll`
(the library SCORBASE uses), with no SCORBASE needed. Built for the
ASRS-2x36 (system type 236).

Work in progress: so far this only loads `USBC.dll` and binds its
initialization functions.

## Requirements

- Windows with SCORBASE installed (`C:\Intelitek\SCORBASE\BIN`)
- **32-bit Python** (`USBC.dll` is 32-bit): `pymanager install 3-32`

## Notes

- Function signatures come from the SDK headers in
  `C:\Intelitek\SCORBASE\Programming Interface`.
