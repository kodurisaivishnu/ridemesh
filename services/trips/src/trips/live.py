"""Push account-scoped invalidations. HTTP remains the source of truth."""

from uuid import UUID

from django.db import transaction
from redis.exceptions import RedisError

from .positions import store


def notify(*accounts: UUID | None) -> None:
    def publish() -> None:
        try:
            with store.pipeline(transaction=False) as pipe:
                for account in set(accounts) - {None}:
                    pipe.publish(f"rides:{account}", "refresh")
                pipe.execute()
        except RedisError:
            # Browsers resynchronize periodically, even when a push is lost.
            return

    transaction.on_commit(publish)
