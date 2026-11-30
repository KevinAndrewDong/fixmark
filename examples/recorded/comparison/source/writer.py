from leases import lease_acquire, lease_release
from checks import can_use


def write(enabled):
    item = lease_acquire()
    if not can_use(item, enabled):
        return None
    try:
        return item.value
    finally:
        lease_release(item)
