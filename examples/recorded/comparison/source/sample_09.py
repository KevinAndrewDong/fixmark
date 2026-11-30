from lease_runtime import AcquireError, lease_acquire, lease_release


def run(enabled):
    try:
        item = lease_acquire()
    except AcquireError:
        return None
    try:
        return item.value
    finally:
        lease_release(item)
