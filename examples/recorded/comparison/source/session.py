from leases import lease_acquire, lease_release

_active = None


def start():
    global _active
    if _active is not None:
        raise RuntimeError("already started")
    _active = lease_acquire()


def stop():
    global _active
    if _active is not None:
        lease_release(_active)
        _active = None
