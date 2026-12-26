"""Payment jobs, durable gateway receipts, balanced journals and publication queue."""

from alembic import op

revision = "001"
down_revision = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE payments (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        trip_id uuid UNIQUE NOT NULL,
        event_id uuid UNIQUE NOT NULL,
        rider_id uuid NOT NULL,
        driver_id uuid NOT NULL CHECK (driver_id <> rider_id),
        amount bigint NOT NULL CHECK (amount>0),
        status text NOT NULL DEFAULT 'PENDING'
            CHECK (status IN ('PENDING','FAILED','CAPTURED','REFUNDED')),
        attempts integer NOT NULL DEFAULT 0,
        next_try timestamptz DEFAULT now(),
        error_code text,
        created_at timestamptz NOT NULL DEFAULT now(),
        captured_at timestamptz,
        refunded_at timestamptz
    );
    CREATE INDEX payments_due ON payments(next_try) WHERE next_try IS NOT NULL;
    CREATE INDEX rider_history ON payments(rider_id,created_at DESC);
    CREATE INDEX driver_history ON payments(driver_id,created_at DESC);
    CREATE TABLE gateway_receipts (
        payment_id uuid NOT NULL,
        operation text NOT NULL CHECK (operation IN ('CAPTURE','REFUND')),
        amount bigint NOT NULL CHECK(amount>0),
        processed_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(payment_id,operation)
    );
    CREATE TABLE journal (
        payment_id uuid NOT NULL REFERENCES payments(id),
        operation text NOT NULL CHECK (operation IN ('CAPTURE','REFUND')),
        rider bigint NOT NULL,
        driver bigint NOT NULL,
        platform bigint NOT NULL,
        posted_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY(payment_id,operation),
        CHECK (rider+driver+platform=0),
        CHECK ((operation='CAPTURE' AND rider<0 AND driver>0 AND platform>=0)
            OR (operation='REFUND' AND rider>0 AND driver<0 AND platform<=0))
    );
    REVOKE UPDATE, DELETE, TRUNCATE ON journal, gateway_receipts FROM payments_app;
    CREATE TABLE payment_outbox (
        sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        trip_id uuid NOT NULL,
        envelope jsonb NOT NULL,
        sent_at timestamptz
    );
    CREATE INDEX unsent_outcomes ON payment_outbox(sequence) WHERE sent_at IS NULL;
    CREATE TABLE rejected_payments (
        partition_id integer NOT NULL, message_offset bigint NOT NULL,
        reason text NOT NULL, PRIMARY KEY(partition_id,message_offset)
    )
    """)
