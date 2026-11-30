from lease_runtime import AcquireError, lease_acquire, lease_release


def run(enabled):
    item = lease_acquire()
    return item.value
