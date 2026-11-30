from lease_runtime import AcquireError, lease_acquire, lease_release
from external_owner import adopt


def run(enabled):
    item = lease_acquire()
    return adopt(item)
