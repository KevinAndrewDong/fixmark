from lease_runtime import AcquireError, lease_acquire, lease_release
from lease_helpers import can_use


def run(enabled):
    item = lease_acquire()
    try:
        if not can_use(item, enabled):
            return None
        return item.value
    finally:
        lease_release(item)
