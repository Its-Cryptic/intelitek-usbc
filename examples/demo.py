"""The ASRS tech demo, using the usbc library.  Run:  python3-32 demo.py"""
from usbc import Controller, Sample

with Controller(mode="sim") as asrs:
    print("Config: ", asrs.config)
    print("Start: ", asrs.position().joints)

    asrs.control_on()
    asrs.home()
    print("After home:", asrs.position().joints)
    asrs.speed(30)

    samples: list[Sample] = []
    asrs.on_joints(samples.append)
    asrs.move_relative(axis=1, delta=10000)

    print("End: ", asrs.position().joints)
    print(f"{len(samples)} joint updates during the move")

    for sample in asrs.stream("joints", seconds=2):
        print(f"{sample.time:.3f}  {sample.values}")
