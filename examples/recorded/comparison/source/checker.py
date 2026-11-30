from leases import lease_acquire, lease_release
from checks import can_use


def check(enabled):
    item = lease_acquire()
    try:
        if not can_use(item, enabled):
            return None
        return item.value
    finally:
        lease_release(item)
