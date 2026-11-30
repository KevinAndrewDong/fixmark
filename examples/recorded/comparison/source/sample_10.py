from lease_helpers import owned_lease


def run(enabled):
    with owned_lease() as item:
        return item.value
