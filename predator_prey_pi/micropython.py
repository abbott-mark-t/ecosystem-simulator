"""Stand-in for MicroPython's `micropython` module on regular Python: the
core marks its hot loops @micropython.native for the badge; here those
decorators do nothing."""


def native(f):
    return f


def viper(f):
    return f


def const(x):
    return x
