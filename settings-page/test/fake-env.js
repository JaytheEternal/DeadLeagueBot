// A stand-in for Cloudflare's D1 on Node's own SQLite, using the real migration files. No network, no packages.
import { DatabaseSync } from "node:sqlite";
import { readdirSync, readFileSync } from "node:fs";

export function fakeEnv() {
  const db = new DatabaseSync(":memory:");
  const folder = new URL("../migrations/", import.meta.url);
  for (const file of readdirSync(folder).sort()) db.exec(readFileSync(new URL(file, folder), "utf8"));
  const statement = (sql, args = []) => ({
    bind: (...values) => statement(sql, values),
    all: async () => ({ results: db.prepare(sql).all(...args).map((r) => ({ ...r })) }),
    first: async () => db.prepare(sql).get(...args) ?? null,
    run: async () => { db.prepare(sql).run(...args); },
    exec: () => db.prepare(sql).all(...args).map((r) => ({ ...r })),
  });
  return {
    db,
    PUBLIC_URL: "https://settings.example",
    TWITCH_CLIENT_ID: "test-client",
    TWITCH_CLIENT_SECRET: "test-only-not-a-secret",
    SYNC_KEY: "k".repeat(40),
    DB: {
      prepare: (sql) => statement(sql),
      batch: async (list) => {
        db.exec("BEGIN");
        try {
          const out = list.map((s) => ({ results: s.exec() }));
          db.exec("COMMIT");
          return out;
        } catch (error) {
          db.exec("ROLLBACK");
          throw error;
        }
      },
    },
  };
}
