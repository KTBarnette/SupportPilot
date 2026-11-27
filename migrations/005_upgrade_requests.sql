BEGIN;

ALTER TABLE support_policy_accounts ADD COLUMN IF NOT EXISTS subscription_version text NOT NULL DEFAULT 'subscription-r01';
ALTER TABLE support_policy_bindings ADD COLUMN IF NOT EXISTS expires_at timestamptz;

CREATE TABLE IF NOT EXISTS support_fixture_identities (
    session_id text PRIMARY KEY REFERENCES support_sessions ON DELETE CASCADE,
    principal text,
    generation uuid NOT NULL,
    attempted_at timestamptz[] NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS support_upgrade_quotes (
    id uuid PRIMARY KEY,
    session_id text NOT NULL REFERENCES support_sessions ON DELETE CASCADE,
    turn_id uuid NOT NULL,
    account_id text NOT NULL,
    principal text NOT NULL,
    identity_generation uuid NOT NULL,
    quote jsonb NOT NULL,
    evidence jsonb NOT NULL,
    expires_at timestamptz NOT NULL,
    state text NOT NULL CHECK (state IN ('pending', 'cancelled', 'stale', 'consumed')),
    FOREIGN KEY (session_id, turn_id) REFERENCES support_turns(session_id, id)
);

CREATE UNIQUE INDEX IF NOT EXISTS support_upgrade_one_pending
    ON support_upgrade_quotes(session_id) WHERE state='pending';

-- Synthetic outstanding requests survive expiration of the original browser session.
CREATE TABLE IF NOT EXISTS support_upgrade_receipts (
    confirmation_id uuid PRIMARY KEY,
    session_id text NOT NULL,
    principal text NOT NULL,
    account_id text NOT NULL,
    target text NOT NULL CHECK (target='Enterprise'),
    receipt jsonb NOT NULL,
    UNIQUE (account_id, target)
);

COMMIT;
