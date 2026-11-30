from lease_runtime import AcquireError, lease_acquire, lease_release
from lease_helpers import read_and_release


def run(enabled):
    item = lease_acquire()
    return read_and_release(item)
