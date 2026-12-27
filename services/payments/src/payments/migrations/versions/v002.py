"""Record stop incentives and immutable simulated wallet credits."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE payments ADD COLUMN stop_count smallint NOT NULL DEFAULT 0
            CHECK (stop_count BETWEEN 0 AND 2);
        CREATE TABLE wallet_credits (
            rider_id uuid NOT NULL, request_id uuid NOT NULL,
            amount bigint NOT NULL CHECK (amount=50000),
            posted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY (rider_id,request_id)
        );
        REVOKE UPDATE,DELETE,TRUNCATE ON wallet_credits FROM payments_app;
    """)
