-- Settings edited in the UI. Each value is JSON; a stored key overrides config.toml.
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
