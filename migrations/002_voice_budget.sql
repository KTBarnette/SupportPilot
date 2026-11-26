CREATE TABLE IF NOT EXISTS m1_voice_budget (
    singleton boolean PRIMARY KEY CHECK (singleton),
    reservations integer NOT NULL CHECK (reservations BETWEEN 0 AND 30)
);

INSERT INTO m1_voice_budget (singleton, reservations) VALUES (true, 0)
ON CONFLICT (singleton) DO NOTHING;
