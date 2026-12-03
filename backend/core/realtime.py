"""Tenant-scoped channel-layer group names.

Every realtime event belongs to exactly one restaurant. A client may only join
the groups of its own restaurant, so a message for restaurant B can never reach
a staff member of restaurant A.
"""


def group_name(restaurant_id, kind):
    """Channel group for one restaurant and one feed (orders/kitchen/notifications)."""
    return f"restoran_{int(restaurant_id)}_{kind}"


def restaurant_groups(restaurant_id, kitchen=False):
    groups = [
        group_name(restaurant_id, "orders"),
        group_name(restaurant_id, "notifications"),
    ]
    if kitchen:
        groups.append(group_name(restaurant_id, "kitchen"))
    return groups
