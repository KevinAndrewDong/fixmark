from leases import lease_acquire, lease_release


def read():
    item = lease_acquire()
    try:
        return item.value
    finally:
        lease_release(item)
