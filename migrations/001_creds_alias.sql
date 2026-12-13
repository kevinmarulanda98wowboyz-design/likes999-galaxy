-- Credenciales por usuario con alias y metadatos de Garena.
-- Se aplica al arrancar; el código también la ejecuta de forma idempotente.
CREATE TABLE IF NOT EXISTS wire_user_creds_new (
  user_id TEXT NOT NULL,
  provider TEXT NOT NULL,
  alias TEXT NOT NULL DEFAULT 'default',
  refresh_enc BLOB NOT NULL,
  status TEXT NOT NULL DEFAULT 'activo',
  garena_uid TEXT,
  nivel INTEGER,
  region TEXT,
  created_at INTEGER NOT NULL,
  last_used INTEGER,
  failures INTEGER NOT NULL DEFAULT 0,
  last_error TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (user_id, provider, alias)
);
INSERT OR IGNORE INTO wire_user_creds_new
  (user_id, provider, alias, refresh_enc, status, garena_uid, nivel, region,
   created_at, last_used, failures, last_error)
  SELECT user_id, provider, 'default', refresh_enc, status, NULL, NULL, NULL,
         created_at, last_used, failures, last_error
  FROM wire_user_creds;
DROP TABLE wire_user_creds;
ALTER TABLE wire_user_creds_new RENAME TO wire_user_creds;
