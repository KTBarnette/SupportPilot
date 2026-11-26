BEGIN;

ALTER TABLE m1_voice_budget ADD COLUMN IF NOT EXISTS chat_reservations integer NOT NULL DEFAULT 0;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'm1_voice_budget'::regclass AND conname = 'supportpilot_total_budget'
    ) THEN
        ALTER TABLE m1_voice_budget ADD CONSTRAINT supportpilot_total_budget
            CHECK (chat_reservations >= 0 AND reservations * 30 + chat_reservations <= 900);
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS support_sessions (
    id text PRIMARY KEY,
    expires_at timestamptz NOT NULL,
    sequence bigint NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS support_turns (
    session_id text NOT NULL REFERENCES support_sessions ON DELETE CASCADE,
    id uuid NOT NULL,
    modality text NOT NULL CHECK (modality IN ('chat', 'voice')),
    status text NOT NULL CHECK (status IN ('running', 'completed', 'failed', 'cancelled')),
    lease_until timestamptz NOT NULL,
    draft text NOT NULL DEFAULT '',
    PRIMARY KEY (session_id, id)
);

CREATE UNIQUE INDEX IF NOT EXISTS support_one_active_turn
    ON support_turns(session_id) WHERE status = 'running';

CREATE TABLE IF NOT EXISTS support_messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    session_id text NOT NULL REFERENCES support_sessions ON DELETE CASCADE,
    role text NOT NULL CHECK (role IN ('user', 'assistant')),
    content text NOT NULL
);

CREATE INDEX IF NOT EXISTS support_messages_session ON support_messages(session_id, id DESC);

CREATE TABLE IF NOT EXISTS support_events (
    session_id text NOT NULL REFERENCES support_sessions ON DELETE CASCADE,
    sequence bigint NOT NULL,
    turn_id uuid NOT NULL,
    modality text NOT NULL,
    type text NOT NULL,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (session_id, sequence)
);

COMMIT;
