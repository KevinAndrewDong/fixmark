from lease_runtime import AcquireError, lease_acquire, lease_release

_active = []


def run(enabled):
    item = lease_acquire()
    _active.append(item)
    return item.value


def finish():
    while _active:
        lease_release(_active.pop())
