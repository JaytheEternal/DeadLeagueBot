// DeadLeagueBot settings page: Twitch login, one page, and one address the bot calls to pick up changes.
// The bot always calls us; nothing here ever connects to the computer the bot runs on.
import { checkEdit, cleanSettings, isLogin, RESTART_FIELDS } from "./rules.js";
import { page } from "./page.js";

const SESSION_COOKIE = "__Host-dlb_session";
const STATE_COOKIE = "__Host-dlb_state";
const SESSION_SECONDS = 7 * 24 * 3600;
const STATE_SECONDS = 600;
const SAVE_GAP_SECONDS = 3; // between two saves for one channel
const RESTART_GAP_SECONDS = 60; // between two saves that make the bot restart
const SEEN_WRITE_SECONDS = 120; // how often "last seen" is stored when nothing else changed
const MAX_BODY = 64 * 1024;
const MAX_REPORT = 2 * 1024 * 1024; // the bot sends every channel's settings in one go

const now = () => Math.floor(Date.now() / 1000);
const hex = (bytes) => [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");
const randomToken = () => hex(crypto.getRandomValues(new Uint8Array(32)));
const sha256 = async (text) => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));

// Comparing hashes of both sides keeps the time taken unrelated to where they differ.
async function sameSecret(a, b) {
  const [x, y] = await Promise.all([sha256(a), sha256(b)]);
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x.charCodeAt(i) ^ y.charCodeAt(i);
  return diff === 0;
}

const BASE_HEADERS = {
  "Cache-Control": "no-store",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Strict-Transport-Security": "max-age=31536000",
};
const json = (data, status = 200) => Response.json(data, { status, headers: BASE_HEADERS });

function redirect(to, cookies = []) {
  const headers = new Headers({ ...BASE_HEADERS, Location: to });
  for (const c of cookies) headers.append("Set-Cookie", c);
  return new Response(null, { status: 302, headers });
}
const setCookie = (name, value, age) => `${name}=${value}; Path=/; Max-Age=${age}; HttpOnly; Secure; SameSite=Lax`;

function readCookie(request, name) {
  for (const part of (request.headers.get("Cookie") || "").split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return rest.join("=");
  }
  return "";
}

// Parsed JSON object, or null for anything too big or not an object.
async function readJson(request, max = MAX_BODY) {
  if (Number(request.headers.get("Content-Length") || 0) > max) return null;
  const text = await request.text();
  if (text.length > max) return null;
  try {
    const data = JSON.parse(text);
    return data && typeof data === "object" && !Array.isArray(data) ? data : null;
  } catch {
    return null;
  }
}

async function currentLogin(request, env) {
  const token = readCookie(request, SESSION_COOKIE);
  if (!/^[0-9a-f]{64}$/.test(token)) return null;
  const row = await env.DB.prepare("SELECT login FROM sessions WHERE token_hash = ? AND expires_at > ?")
    .bind(await sha256(token), now()).first();
  return row ? row.login : null;
}

// ---- Twitch login ----------------------------------------------------------------------------------------------

function startLogin(url, env) {
  const state = randomToken();
  const to = new URL("https://id.twitch.tv/oauth2/authorize");
  to.search = new URLSearchParams({
    client_id: env.TWITCH_CLIENT_ID,
    redirect_uri: url.origin + "/auth/callback",
    response_type: "code",
    scope: "", // we only need to know who they are
    state,
  }).toString();
  return redirect(to.toString(), [setCookie(STATE_COOKIE, state, STATE_SECONDS)]);
}

// The login name Twitch gives for this code, or null. The Twitch token is used once and cancelled, never stored.
async function loginFromCode(code, url, env) {
  const form = (data) => ({ method: "POST", body: new URLSearchParams(data) });
  const answer = await fetch("https://id.twitch.tv/oauth2/token", form({
    client_id: env.TWITCH_CLIENT_ID,
    client_secret: env.TWITCH_CLIENT_SECRET,
    code,
    grant_type: "authorization_code",
    redirect_uri: url.origin + "/auth/callback",
  }));
  if (!answer.ok) return null;
  const { access_token: token } = await answer.json();
  if (typeof token !== "string" || !token) return null;
  try {
    const who = await fetch("https://api.twitch.tv/helix/users", {
      headers: { Authorization: "Bearer " + token, "Client-Id": env.TWITCH_CLIENT_ID },
    });
    if (!who.ok) return null;
    const login = (await who.json())?.data?.[0]?.login;
    return isLogin(login) ? login : null;
  } finally {
    await fetch("https://id.twitch.tv/oauth2/revoke", form({ client_id: env.TWITCH_CLIENT_ID, token })).catch(() => {});
  }
}

async function finishLogin(request, url, env) {
  const clearState = setCookie(STATE_COOKIE, "", 0);
  const state = url.searchParams.get("state") || "";
  const expected = readCookie(request, STATE_COOKIE);
  const code = url.searchParams.get("code");
  if (!/^[0-9a-f]{64}$/.test(expected) || !(await sameSecret(state, expected)) || !code) {
    return redirect("/?login=failed", [clearState]);
  }
  const login = await loginFromCode(code, url, env).catch(() => null);
  if (!login) return redirect("/?login=failed", [clearState]);
  const token = randomToken();
  await env.DB.batch([
    env.DB.prepare("DELETE FROM sessions WHERE expires_at <= ?").bind(now()),
    env.DB.prepare("INSERT INTO sessions (token_hash, login, expires_at) VALUES (?, ?, ?)")
      .bind(await sha256(token), login, now() + SESSION_SECONDS),
  ]);
  return redirect("/", [clearState, setCookie(SESSION_COOKIE, token, SESSION_SECONDS)]);
}

// ---- What the page calls ---------------------------------------------------------------------------------------

async function me(login, env) {
  const channel = await env.DB.prepare("SELECT settings, seen_at FROM channels WHERE login = ?").bind(login).first();
  if (!channel) return json({ login, inBot: false });
  const [edits, refusals] = await env.DB.batch([
    env.DB.prepare("SELECT field, value FROM edits WHERE channel = ?").bind(login),
    env.DB.prepare("SELECT field, reason FROM refusals WHERE channel = ?").bind(login),
  ]);
  return json({
    login,
    inBot: true,
    settings: JSON.parse(channel.settings),
    seenSecondsAgo: Math.max(0, now() - channel.seen_at),
    pending: Object.fromEntries(edits.results.map((r) => [r.field, JSON.parse(r.value)])),
    refused: Object.fromEntries(refusals.results.map((r) => [r.field, r.reason])),
  });
}

async function save(request, login, env) {
  const body = await readJson(request);
  const changes = body?.changes;
  if (!changes || typeof changes !== "object" || Array.isArray(changes)) return json({ error: "bad_request" }, 400);
  const fields = Object.keys(changes);
  if (fields.length < 1 || fields.length > 20) return json({ error: "bad_request" }, 400);
  const errors = {};
  for (const field of fields) {
    const reason = checkEdit(field, changes[field]);
    if (reason) errors[field] = reason;
  }
  if (Object.keys(errors).length) return json({ error: "invalid", errors }, 400);

  const restarts = fields.some((f) => RESTART_FIELDS.includes(f));
  // One statement claims the save, so two quick saves can't both pass. No row = not in the bot, or too soon.
  const claimed = await env.DB.prepare(
    "UPDATE channels SET saved_at = ?1, restart_at = CASE WHEN ?2 THEN ?1 ELSE restart_at END " +
    "WHERE login = ?3 AND saved_at <= ?1 - ?4 AND (NOT ?2 OR restart_at <= ?1 - ?5) RETURNING login",
  ).bind(now(), restarts ? 1 : 0, login, SAVE_GAP_SECONDS, RESTART_GAP_SECONDS).first();
  if (!claimed) {
    const exists = await env.DB.prepare("SELECT 1 AS x FROM channels WHERE login = ?").bind(login).first();
    return exists ? json({ error: "too_soon" }, 429) : json({ error: "not_in_bot" }, 403);
  }
  await env.DB.batch(fields.flatMap((field) => [
    env.DB.prepare("INSERT OR REPLACE INTO edits (channel, field, id, value, created_at) VALUES (?, ?, ?, ?, ?)")
      .bind(login, field, crypto.randomUUID(), JSON.stringify(changes[field]), now()),
    env.DB.prepare("DELETE FROM refusals WHERE channel = ? AND field = ?").bind(login, field),
  ]));
  return me(login, env);
}

// ---- What the bot calls ----------------------------------------------------------------------------------------

async function sync(request, env) {
  const given = (request.headers.get("Authorization") || "").replace(/^Bearer /, "");
  if (!env.SYNC_KEY || env.SYNC_KEY.length < 32 || !(await sameSecret(given, env.SYNC_KEY))) {
    return json({ error: "unauthorized" }, 401);
  }
  const body = await readJson(request, MAX_REPORT);
  const channels = body?.channels;
  const names = channels && typeof channels === "object" && !Array.isArray(channels) ? Object.keys(channels) : [];
  // An empty list would delete everybody, so it is refused.
  if (!names.length || names.length > 100 || !names.every(isLogin)) return json({ error: "bad_request" }, 400);

  const work = [];
  for (const r of Array.isArray(body.results) ? body.results.slice(0, 200) : []) {
    if (!r || ![r.channel, r.field, r.id].every((v) => typeof v === "string")) continue;
    if (r.ok !== true) {
      // Only when this exact change is still the waiting one: a newer save must not get an old refusal.
      work.push(env.DB.prepare(
        "INSERT OR REPLACE INTO refusals (channel, field, reason) SELECT channel, field, ? FROM edits " +
        "WHERE channel = ? AND field = ? AND id = ?",
      ).bind(String(r.reason || "refused").slice(0, 40), r.channel, r.field, r.id));
    }
    work.push(env.DB.prepare("DELETE FROM edits WHERE channel = ? AND field = ? AND id = ?").bind(r.channel, r.field, r.id));
  }

  const known = new Map(
    (await env.DB.prepare("SELECT login, settings, seen_at FROM channels").all()).results.map((r) => [r.login, r]),
  );
  for (const name of names) {
    const settings = JSON.stringify(cleanSettings(channels[name]));
    const old = known.get(name);
    if (old && old.settings === settings && now() - old.seen_at < SEEN_WRITE_SECONDS) continue;
    work.push(env.DB.prepare(
      "INSERT INTO channels (login, settings, seen_at) VALUES (?1, ?2, ?3) " +
      "ON CONFLICT (login) DO UPDATE SET settings = ?2, seen_at = ?3",
    ).bind(name, settings, now()));
  }
  for (const name of known.keys()) {
    if (names.includes(name)) continue; // still in the bot
    for (const [table, column] of [["channels", "login"], ["edits", "channel"], ["refusals", "channel"], ["sessions", "login"]]) {
      work.push(env.DB.prepare(`DELETE FROM ${table} WHERE ${column} = ?`).bind(name));
    }
  }
  if (work.length) await env.DB.batch(work);

  const waiting = await env.DB.prepare("SELECT channel, field, id, value FROM edits ORDER BY created_at").all();
  return json({ v: 1, edits: waiting.results.map((r) => ({ ...r, value: JSON.parse(r.value) })) });
}

// ---- Routes ----------------------------------------------------------------------------------------------------

async function handle(request, env) {
  const url = new URL(request.url);
  if (!env.PUBLIC_URL) throw new Error("PUBLIC_URL is not set");
  // Pages also serves every upload at its own extra address. Only the real one may be used.
  if (url.origin !== env.PUBLIC_URL) {
    return request.method === "GET" && url.pathname === "/" ? redirect(env.PUBLIC_URL + "/") : json({ error: "not_found" }, 404);
  }
  const route = request.method + " " + url.pathname;
  if (route === "POST /bot/sync") return sync(request, env);
  if (route === "GET /login") return startLogin(url, env);
  if (route === "GET /auth/callback") return finishLogin(request, url, env);
  if (route === "GET /") {
    const nonce = randomToken();
    return new Response(page(nonce), {
      headers: {
        ...BASE_HEADERS,
        "Content-Type": "text/html; charset=utf-8",
        "Content-Security-Policy":
          `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; connect-src 'self'; ` +
          "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
      },
    });
  }
  if (url.pathname.startsWith("/api/")) {
    // Another website can't send our Origin, so it can't save or log out for a signed-in streamer.
    if (request.method === "POST" && request.headers.get("Origin") !== url.origin) return json({ error: "forbidden" }, 403);
    const login = await currentLogin(request, env);
    if (!login) return json({ error: "signed_out" }, 401);
    if (route === "GET /api/me") return me(login, env);
    if (route === "POST /api/save") return save(request, login, env);
    if (route === "POST /api/logout") {
      await env.DB.prepare("DELETE FROM sessions WHERE token_hash = ?")
        .bind(await sha256(readCookie(request, SESSION_COOKIE))).run();
      const res = json({ ok: true });
      res.headers.append("Set-Cookie", setCookie(SESSION_COOKIE, "", 0));
      return res;
    }
  }
  return json({ error: "not_found" }, 404);
}

export default {
  async fetch(request, env) {
    try {
      return await handle(request, env);
    } catch (error) {
      console.error("request failed:", error?.message);
      return json({ error: "server_error" }, 500);
    }
  },
};
