BEGIN;

ALTER TABLE support_messages ADD COLUMN IF NOT EXISTS citations jsonb NOT NULL DEFAULT '[]'::jsonb;

CREATE TABLE IF NOT EXISTS support_policy_revisions (
    policy_id text NOT NULL,
    revision text NOT NULL,
    title text NOT NULL,
    topic text NOT NULL,
    language text NOT NULL CHECK (language = 'en'),
    source_path text NOT NULL,
    visibility text NOT NULL CHECK (visibility IN ('public', 'verified_tier')),
    tiers text[] NOT NULL,
    effective_from date NOT NULL,
    effective_to date,
    approved boolean NOT NULL,
    PRIMARY KEY (policy_id, revision),
    CHECK ((visibility = 'public' AND cardinality(tiers) = 0) OR
           (visibility = 'verified_tier' AND cardinality(tiers) > 0)),
    CHECK (effective_to IS NULL OR effective_from < effective_to)
);

CREATE INDEX IF NOT EXISTS support_policy_scope
    ON support_policy_revisions (topic, language, effective_from) WHERE approved;

CREATE TABLE IF NOT EXISTS support_policy_chunks (
    chunk_id text PRIMARY KEY,
    policy_id text NOT NULL,
    revision text NOT NULL,
    section_id text NOT NULL,
    heading text NOT NULL,
    body text NOT NULL,
    content_hash text NOT NULL,
    FOREIGN KEY (policy_id, revision) REFERENCES support_policy_revisions
);

CREATE TABLE IF NOT EXISTS support_policy_embeddings (
    chunk_id text NOT NULL REFERENCES support_policy_chunks,
    model text NOT NULL,
    embedding vector(1536) NOT NULL,
    PRIMARY KEY (chunk_id, model)
);

CREATE TABLE IF NOT EXISTS support_policy_facts (
    fact_id text PRIMARY KEY,
    chunk_id text NOT NULL REFERENCES support_policy_chunks,
    definition jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS support_policy_seeds (
    model text PRIMARY KEY,
    manifest_hash text NOT NULL,
    seeded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS support_policy_catalog (
    singleton boolean PRIMARY KEY CHECK (singleton),
    manifest_hash text NOT NULL
);

CREATE TABLE IF NOT EXISTS support_policy_accounts (
    account_id text PRIMARY KEY,
    record jsonb NOT NULL
);

-- Trusted fixtures are bound by the test harness or a server operator, never by an API request.
CREATE TABLE IF NOT EXISTS support_policy_bindings (
    session_id text PRIMARY KEY REFERENCES support_sessions ON DELETE CASCADE,
    account_id text NOT NULL REFERENCES support_policy_accounts
);

ALTER TABLE m1_voice_budget
    ADD COLUMN IF NOT EXISTS policy_seed_reservations integer NOT NULL DEFAULT 0;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'm1_voice_budget'::regclass AND conname = 'supportpilot_policy_budget'
    ) THEN
        ALTER TABLE m1_voice_budget ADD CONSTRAINT supportpilot_policy_budget
            CHECK (policy_seed_reservations >= 0 AND
                   reservations * 30 + chat_reservations + policy_seed_reservations <= 900);
    END IF;
END
$$;

COMMIT;
