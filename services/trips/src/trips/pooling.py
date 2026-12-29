"""One dispatch reservation, two separately settled rider bookings."""

from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils.timezone import now

from .live import notify
from .models import Trip


@transaction.atomic
def pair_waiting() -> None:
    waiting = Trip.objects.filter(
        pool=True, peer=None, status="REQUESTED", dispatch_ready=True, search_until__gt=now()
    )
    # Only lock rows for which a compatible rider exists.

    compatible = waiting.filter(
        pickup=OuterRef("pickup"),
        destination=OuterRef("destination"),
        fare_minor=OuterRef("fare_minor"),
    ).exclude(rider_id=OuterRef("rider_id"))
    leaders = (
        waiting.filter(Exists(compatible)).order_by("created_at").values_list("id", flat=True)[:100]
    )
    for key in list(leaders):
        leader = waiting.select_for_update(skip_locked=True).filter(pk=key).first()
        if not leader:
            continue
        guest = (
            waiting.select_for_update(skip_locked=True)
            .filter(
                pickup=leader.pickup, destination=leader.destination, fare_minor=leader.fare_minor
            )
            .exclude(rider_id=leader.rider_id)
            .order_by("created_at")
            .first()
        )
        if not guest:
            continue
        leader.peer = guest.id
        leader.excluded = [*leader.excluded, str(guest.rider_id)]
        leader.save(update_fields=["peer", "excluded"])
        guest.peer = leader.id
        guest.pool_guest = True
        guest.dispatch_ready = False
        guest.search_until = leader.search_until
        guest.save(update_fields=["peer", "pool_guest", "dispatch_ready", "search_until"])
        notify(leader.rider_id, guest.rider_id)


def mirror(leader: Trip) -> Trip | None:
    """Caller holds the leader lock. Always take the guest lock second."""
    if leader.pool_guest or not leader.peer:
        return None
    guest = Trip.objects.select_for_update().get(pk=leader.peer, peer=leader.id, pool_guest=True)
    fields = ["status", "driver_id", "offer_until", "matched_at", "search_until"]
    for field in fields:
        setattr(guest, field, getattr(leader, field))
    if not leader.driver_id:
        guest.share_key = None
        fields.append("share_key")
    guest.save(update_fields=fields)
    notify(guest.rider_id)
    return guest
