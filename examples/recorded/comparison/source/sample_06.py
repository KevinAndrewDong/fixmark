from lease_runtime import AcquireError, lease_acquire, lease_release
from lease_helpers import branch_read


def run(enabled):
    item = lease_acquire()
    return branch_read(item, enabled)
