-- What the bot last reported for each channel it is in. The bot's own channels.json stays the real copy.
CREATE TABLE channels (
  login TEXT PRIMARY KEY,
  settings TEXT NOT NULL,
  seen_at INTEGER NOT NULL,
  saved_at INTEGER NOT NULL DEFAULT 0,
  restart_at INTEGER NOT NULL DEFAULT 0
);
-- Changes made on the page that the bot has not confirmed yet: at most one per setting.
CREATE TABLE edits (
  channel TEXT NOT NULL,
  field TEXT NOT NULL,
  id TEXT NOT NULL,
  value TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  PRIMARY KEY (channel, field)
);
-- Changes the bot refused, shown to the streamer until the next save of that setting.
CREATE TABLE refusals (
  channel TEXT NOT NULL,
  field TEXT NOT NULL,
  reason TEXT NOT NULL,
  PRIMARY KEY (channel, field)
);
-- Signed-in browsers. Only a hash of the cookie is stored.
CREATE TABLE sessions (
  token_hash TEXT PRIMARY KEY,
  login TEXT NOT NULL,
  expires_at INTEGER NOT NULL
);
