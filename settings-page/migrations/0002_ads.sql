-- Channels that let Twitch tell us when an ad break starts. No Twitch token is kept, only who allowed it.
CREATE TABLE ads (
  channel TEXT PRIMARY KEY,
  user_id TEXT NOT NULL,
  sub_id TEXT NOT NULL,
  status TEXT NOT NULL -- waiting (for Twitch's check), on, lost (Twitch stopped it)
);
-- Ad breaks of the last hour, until the bot has posted about them. The id is Twitch's message id, so a repeat is ignored.
CREATE TABLE ad_breaks (
  id TEXT PRIMARY KEY,
  channel TEXT NOT NULL,
  started_at INTEGER NOT NULL,
  duration INTEGER NOT NULL
);
