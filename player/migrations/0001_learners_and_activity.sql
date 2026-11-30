-- The player's records (docs/player.md "Player"). Learners and journeys are pushed by Flashtap's sync and replaced
-- whole; attempts and events are what the player recorded, kept until the sync says Flashtap has logged them.

CREATE TABLE learners (
  id TEXT PRIMARY KEY,                -- Flashtap's learner id
  nickname TEXT NOT NULL,
  nick_key TEXT NOT NULL UNIQUE,      -- the nickname as signed in with: spaces collapsed, lower case
  password TEXT,                      -- pbkdf2-sha256$<iterations>$<salt>$<hash>; NULL until the first sign-in claims it
  journey_id TEXT,                    -- the journey being played
  next_journey_id TEXT,               -- pushed since: played from the learner's next visit
  walk TEXT                           -- the step rule's state on journey_id, and the round being played (JSON)
);

-- Failed sign-ins, for the limit on tries per nickname (a guessable nickname leaves the password as the only guard).
CREATE TABLE sign_in_failures (nick_key TEXT NOT NULL, at TEXT NOT NULL);
CREATE INDEX sign_in_failures_by_key ON sign_in_failures (nick_key, at);

CREATE TABLE journeys (
  id TEXT PRIMARY KEY,
  learner_id TEXT NOT NULL,
  meta TEXT NOT NULL                  -- everything but the rounds: rule, seed, topic shapes, talk, clips (JSON)
);

-- One row per made round, so a request reads the one it shows rather than the whole journey.
CREATE TABLE rounds (
  journey_id TEXT NOT NULL,
  review INTEGER NOT NULL,
  topic INTEGER NOT NULL,
  step INTEGER NOT NULL,
  idx INTEGER NOT NULL,
  body TEXT NOT NULL,                 -- the round as Flashtap made it, answers included (JSON)
  PRIMARY KEY (journey_id, review, topic, step, idx)
);

-- Activity for the sync, each row already in the shape `flashtap player import` reads.
CREATE TABLE attempts (event_id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, record TEXT NOT NULL);
CREATE TABLE events (event_id TEXT PRIMARY KEY, learner_id TEXT NOT NULL, record TEXT NOT NULL);
