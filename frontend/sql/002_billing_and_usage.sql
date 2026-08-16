CREATE TABLE IF NOT EXISTS billing_customers (
    user_id uuid PRIMARY KEY REFERENCES "user" (id) ON DELETE CASCADE,
    stripe_customer_id text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS billing_subscriptions (
    user_id uuid PRIMARY KEY REFERENCES "user" (id) ON DELETE CASCADE,
    stripe_subscription_id text NOT NULL UNIQUE,
    stripe_price_id text NOT NULL,
    tier text NOT NULL CHECK (tier IN ('basic', 'premium')),
    status text NOT NULL,
    current_period_start timestamptz,
    current_period_end timestamptz,
    cancel_at_period_end boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE billing_subscriptions
    ADD COLUMN IF NOT EXISTS stripe_event_created_at timestamptz;

CREATE INDEX IF NOT EXISTS billing_subscriptions_status_idx
    ON billing_subscriptions (status);

CREATE TABLE IF NOT EXISTS stripe_events (
    event_id text PRIMARY KEY,
    event_type text NOT NULL,
    processed_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS anonymous_visitors (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    token_hash text NOT NULL UNIQUE,
    ip_hash text,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS anonymous_visitors_ip_hash_idx
    ON anonymous_visitors (ip_hash)
    WHERE ip_hash IS NOT NULL;

CREATE TABLE IF NOT EXISTS prompt_attempts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_key text NOT NULL,
    user_id uuid REFERENCES "user" (id) ON DELETE CASCADE,
    anonymous_visitor_id uuid REFERENCES anonymous_visitors (id) ON DELETE CASCADE,
    tier text NOT NULL CHECK (tier IN ('free', 'basic', 'premium')),
    status text NOT NULL CHECK (status IN ('reserved', 'completed', 'failed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    reservation_expires_at timestamptz NOT NULL,
    completed_at timestamptz,
    CHECK ((user_id IS NOT NULL) <> (anonymous_visitor_id IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS prompt_attempts_actor_window_idx
    ON prompt_attempts (actor_key, created_at DESC)
    WHERE status IN ('reserved', 'completed');

CREATE INDEX IF NOT EXISTS prompt_attempts_anonymous_window_idx
    ON prompt_attempts (anonymous_visitor_id, created_at DESC)
    WHERE anonymous_visitor_id IS NOT NULL AND status IN ('reserved', 'completed');
