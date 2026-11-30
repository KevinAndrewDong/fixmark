from lease_runtime import AcquireError, lease_acquire, lease_release
from lease_helpers import balanced_read


def run(enabled):
    item = lease_acquire()
    return balanced_read(item, enabled)
