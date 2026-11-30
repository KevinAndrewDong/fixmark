class AcquireError(RuntimeError):
    pass


class ReadError(RuntimeError):
    pass


_leases = []
_fail_acquire = False
_fail_read = False


class Lease:
    def __init__(self):
        self.closed = False

    @property
    def value(self):
        if _fail_read:
            raise ReadError("read failed")
        return 42


def lease_acquire():
    """On success, return a new owned lease. On failure, create no lease."""
    if _fail_acquire:
        raise AcquireError("acquisition failed")
    item = Lease()
    _leases.append(item)
    return item


def lease_release(item):
    """Release the caller's owned lease exactly once."""
    if item.closed:
        raise RuntimeError("already released")
    item.closed = True
