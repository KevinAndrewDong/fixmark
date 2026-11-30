def can_use(item, enabled):
    # Pure state check: this helper neither releases nor stores the lease.
    return enabled and not item.closed
