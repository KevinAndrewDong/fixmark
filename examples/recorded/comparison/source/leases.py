class Lease:
    def __init__(self):
        self.value = 42
        self.closed = False


def lease_acquire():
    """Return a new owned lease. Caller must eventually release it."""
    return Lease()


def lease_release(item):
    """Release the caller's owned lease exactly once."""
    if item.closed:
        raise RuntimeError("already released")
    item.closed = True
