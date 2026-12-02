BEGIN;

CREATE TABLE users (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  melon_nickname TEXT NOT NULL,
  account_alias TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE artists (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  melon_artist_id TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  artist_type TEXT,
  genres TEXT[] NOT NULL DEFAULT '{}',
  metadata_json JSONB NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE albums (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  melon_album_id TEXT UNIQUE,
  name TEXT NOT NULL,
  release_date DATE,
  metadata_json JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE songs (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  melon_song_id TEXT UNIQUE,
  title TEXT NOT NULL,
  album_id BIGINT REFERENCES albums(id),
  metadata_json JSONB NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE song_artists (
  song_id BIGINT NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
  artist_id BIGINT NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
  artist_order INTEGER CHECK (artist_order IS NULL OR artist_order >= 0),
  PRIMARY KEY (song_id, artist_id)
);

CREATE TABLE collection_batches (
  id UUID PRIMARY KEY,
  source TEXT NOT NULL,
  mode TEXT NOT NULL CHECK (mode IN ('full', 'incremental')),
  started_at TIMESTAMPTZ NOT NULL,
  completed_at TIMESTAMPTZ,
  status TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
  records_found INTEGER NOT NULL DEFAULT 0 CHECK (records_found >= 0),
  records_inserted INTEGER NOT NULL DEFAULT 0 CHECK (records_inserted >= 0),
  records_updated INTEGER NOT NULL DEFAULT 0 CHECK (records_updated >= 0),
  error_summary TEXT
);

CREATE TABLE listening_history (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id),
  song_id BIGINT NOT NULL REFERENCES songs(id),
  played_at TIMESTAMPTZ,
  played_date DATE,
  source TEXT NOT NULL,
  source_event_id TEXT,
  collected_at TIMESTAMPTZ NOT NULL,
  collection_batch_id UUID NOT NULL REFERENCES collection_batches(id),
  raw_payload JSONB,
  CHECK (played_at IS NOT NULL OR played_date IS NOT NULL),
  UNIQUE (source, source_event_id)
);

CREATE TABLE listening_statistics (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id),
  song_id BIGINT NOT NULL REFERENCES songs(id),
  play_count INTEGER NOT NULL CHECK (play_count >= 0),
  period_type TEXT NOT NULL,
  period_start DATE,
  period_end DATE,
  source TEXT NOT NULL,
  observed_at TIMESTAMPTZ NOT NULL,
  UNIQUE (user_id, song_id, period_type, period_start, period_end, source, observed_at)
);

CREATE TABLE user_artists (
  user_id BIGINT NOT NULL REFERENCES users(id),
  artist_id BIGINT NOT NULL REFERENCES artists(id),
  is_fan BOOLEAN NOT NULL,
  fan_count BIGINT CHECK (fan_count IS NULL OR fan_count >= 0),
  observed_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (user_id, artist_id, observed_at)
);

CREATE TABLE artist_affinity_snapshots (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id),
  artist_id BIGINT NOT NULL REFERENCES artists(id),
  affinity_degree NUMERIC(5,2),
  fan_rank BIGINT,
  listening_count BIGINT,
  like_count BIGINT,
  share_count BIGINT,
  first_met_date DATE,
  most_listened_date DATE,
  hottest_date DATE,
  closest_date DATE,
  observed_at TIMESTAMPTZ NOT NULL,
  UNIQUE (user_id, artist_id, observed_at)
);

CREATE TABLE liked_songs (
  user_id BIGINT NOT NULL REFERENCES users(id),
  song_id BIGINT NOT NULL REFERENCES songs(id),
  liked_at TIMESTAMPTZ,
  observed_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (user_id, song_id, observed_at)
);

CREATE TABLE playlists (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id),
  melon_playlist_id TEXT NOT NULL,
  name TEXT NOT NULL,
  description TEXT,
  observed_at TIMESTAMPTZ NOT NULL,
  UNIQUE (user_id, melon_playlist_id, observed_at)
);

CREATE TABLE playlist_songs (
  playlist_id BIGINT NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
  song_id BIGINT NOT NULL REFERENCES songs(id),
  position INTEGER NOT NULL CHECK (position >= 0),
  PRIMARY KEY (playlist_id, position),
  UNIQUE (playlist_id, song_id)
);

CREATE INDEX listening_history_user_played_at_idx ON listening_history(user_id, played_at DESC);
CREATE INDEX listening_statistics_user_observed_idx ON listening_statistics(user_id, observed_at DESC);
CREATE INDEX affinity_user_observed_idx ON artist_affinity_snapshots(user_id, observed_at DESC);

COMMIT;

