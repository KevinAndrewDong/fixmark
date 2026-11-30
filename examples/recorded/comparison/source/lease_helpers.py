from contextlib import contextmanager
from lease_runtime import lease_acquire, lease_release


def can_use(item, enabled):
    return enabled and not item.closed


def read_and_release(item):
    try:
        return item.value
    finally:
        lease_release(item)


def branch_read(item, enabled):
    if not can_use(item, enabled):
        return None
    return read_and_release(item)


def balanced_read(item, enabled):
    if not can_use(item, enabled):
        lease_release(item)
        return None
    return read_and_release(item)


@contextmanager
def owned_lease():
    item = lease_acquire()
    try:
        yield item
    finally:
        lease_release(item)
