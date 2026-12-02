"""The ASRS tech demo, using the usbc library.  Run:  python3-32 demo.py"""
from usbc import Controller

with Controller(mode="sim") as asrs:
    print("Config: ", asrs.config)
    print("Start: ", asrs.position().joints)

    asrs.control_on()
    asrs.home()
    print("After home:", asrs.position().joints)
    asrs.speed(30)

    asrs.move_relative(axis=1, delta=10000)

    print("End: ", asrs.position().joints)

    for sample in asrs.stream("joints", seconds=2):
        print(f"{sample.time:.3f}  {sample.values}")
