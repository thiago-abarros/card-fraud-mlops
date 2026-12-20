CREATE TABLE IF NOT EXISTS datasets (
    dataset text PRIMARY KEY,
    namespace text NOT NULL,
    manifest jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS online_features (
    dataset text REFERENCES datasets,
    transaction_id text NOT NULL,
    features float8[] NOT NULL CHECK (cardinality(features) = 29),
    PRIMARY KEY (dataset, transaction_id)
);
CREATE TABLE IF NOT EXISTS hourly (
    dataset text REFERENCES datasets,
    hour int NOT NULL,
    transactions int NOT NULL,
    amount numeric(18,2) NOT NULL,
    frauds int NOT NULL,
    PRIMARY KEY (dataset, hour)
);
CREATE TABLE IF NOT EXISTS training (
    experiment text NOT NULL,
    algorithm text NOT NULL,
    run_id text UNIQUE NOT NULL,
    uri text NOT NULL,
    version int,
    metrics jsonb NOT NULL,
    PRIMARY KEY (experiment, algorithm)
);
CREATE TABLE IF NOT EXISTS releases (
    experiment text PRIMARY KEY,
    dataset text REFERENCES datasets,
    run_id text REFERENCES training(run_id),
    previous int,
    state text NOT NULL,
    metrics jsonb,
    updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS review_queue (
    experiment text REFERENCES releases,
    position int NOT NULL,
    transaction_id text NOT NULL,
    score float8 NOT NULL,
    is_fraud boolean NOT NULL,
    PRIMARY KEY (experiment, position),
    UNIQUE (experiment, transaction_id)
);
CREATE TABLE IF NOT EXISTS audit (
    flow_run_id text PRIMARY KEY,
    namespace text NOT NULL,
    stage text NOT NULL,
    status text NOT NULL,
    details jsonb NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now()
);
