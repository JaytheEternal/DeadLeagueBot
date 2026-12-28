// Ad breaks: Twitch calls /twitch/events when one starts (EventSub), the bot picks it up at /bot/ads.
// This needs the streamer's one-time OK (channel:read:ads) but no stored token: we act with the app's own token.
export const ADS_SCOPE = "channel:read:ads";
const TYPE = "channel.ad_break.begin";
const SUBSCRIPTIONS = "https://api.twitch.tv/helix/eventsub/subscriptions";
const MAX_EVENT = 64 * 1024;
const MAX_AGE_SECONDS = 600; // Twitch's advice: ignore older messages, they may be replayed
const KEEP_SECONDS = 3600;
const LATE_SECONDS = 60; // a finished break stays visible this long, for a bot that asks late

const now = () => Math.floor(Date.now() / 1000);
const bytes = (text) => new TextEncoder().encode(text);
const hex = (buffer) => [...new Uint8Array(buffer)].map((b) => b.toString(16).padStart(2, "0")).join("");
const hmacKey = (secret, use) => crypto.subtle.importKey("raw", bytes(secret), { name: "HMAC", hash: "SHA-256" }, false, [use]);
const callback = (env) => env.PUBLIC_URL + "/twitch/events";

// What Twitch signs its messages with. Made from the app's secret, so there is no extra secret to look after.
// If the app's secret changes, streamers have to connect their ads again.
async function eventSecret(env) {
  return hex(await crypto.subtle.sign("HMAC", await hmacKey(env.TWITCH_CLIENT_SECRET, "sign"), bytes("eventsub")));
}

async function appHeaders(env) {
  const answer = await fetch("https://id.twitch.tv/oauth2/token", { method: "POST", body: new URLSearchParams({
    client_id: env.TWITCH_CLIENT_ID, client_secret: env.TWITCH_CLIENT_SECRET, grant_type: "client_credentials" }) });
  const token = answer.ok ? (await answer.json()).access_token : "";
  if (!token) throw new Error("no app token");
  return { Authorization: "Bearer " + token, "Client-Id": env.TWITCH_CLIENT_ID, "Content-Type": "application/json" };
}

// ---- Connect and disconnect ------------------------------------------------------------------------------------

async function subscribe(userId, env) {
  const headers = await appHeaders(env);
  const answer = await fetch(SUBSCRIPTIONS, { method: "POST", headers, body: JSON.stringify({
    type: TYPE, version: "1", condition: { broadcaster_user_id: userId },
    transport: { method: "webhook", callback: callback(env), secret: await eventSecret(env) } }) });
  if (answer.status === 202) return { id: (await answer.json()).data[0].id, status: "waiting" };
  if (answer.status !== 409) throw new Error("subscribe " + answer.status);
  // Already there, for example when the button was pressed twice.
  const list = await fetch(SUBSCRIPTIONS + "?user_id=" + encodeURIComponent(userId), { headers });
  const old = list.ok ? (await list.json()).data.find((s) => s.type === TYPE && s.transport?.callback === callback(env) &&
    s.condition?.broadcaster_user_id === userId && ["enabled", "webhook_callback_verification_pending"].includes(s.status)) : null;
  if (!old) throw new Error("subscription not found");
  return { id: old.id, status: old.status === "enabled" ? "on" : "waiting" };
}

// True when Twitch took the request. Its check of our address may arrive before this is finished, so the row comes first.
export async function connectAds(channel, userId, env) {
  const old = await env.DB.prepare("SELECT user_id, sub_id, status FROM ads WHERE channel = ?").bind(channel).first();
  const put = (user, sub, status) => env.DB.prepare("INSERT OR REPLACE INTO ads (channel, user_id, sub_id, status) VALUES (?, ?, ?, ?)")
    .bind(channel, user, sub, status).run();
  await put(userId, "", "waiting");
  try {
    const made = await subscribe(userId, env);
    await env.DB.prepare("UPDATE ads SET sub_id = ?1, status = CASE WHEN status = 'on' THEN 'on' ELSE ?2 END WHERE channel = ?3")
      .bind(made.id, made.status, channel).run();
    return true;
  } catch (error) {
    console.error("connecting ads failed:", error?.message);
    if (old) await put(old.user_id, old.sub_id, old.status);
    else await env.DB.prepare("DELETE FROM ads WHERE channel = ?").bind(channel).run();
    return false;
  }
}

// Our own rows go first: from then on nothing is stored or posted, even if Twitch can't be reached.
export async function disconnectAds(channel, env) {
  const row = await env.DB.prepare("SELECT sub_id FROM ads WHERE channel = ?").bind(channel).first();
  if (!row) return;
  await env.DB.batch([
    env.DB.prepare("DELETE FROM ads WHERE channel = ?").bind(channel),
    env.DB.prepare("DELETE FROM ad_breaks WHERE channel = ?").bind(channel),
  ]);
  if (!row.sub_id) return;
  try {
    await fetch(SUBSCRIPTIONS + "?id=" + encodeURIComponent(row.sub_id), { method: "DELETE", headers: await appHeaders(env) });
  } catch (error) {
    console.error("removing the subscription failed:", error?.message);
  }
}

export async function adsStatus(channel, env) {
  const row = await env.DB.prepare("SELECT status FROM ads WHERE channel = ?").bind(channel).first();
  return row ? row.status : "off";
}

// ---- What Twitch calls -----------------------------------------------------------------------------------------

async function signedByTwitch(request, text, env) {
  const get = (name) => request.headers.get("Twitch-Eventsub-Message-" + name) || "";
  const signature = /^sha256=([0-9a-f]{64})$/.exec(get("Signature"));
  const sent = Date.parse(get("Timestamp")) / 1000;
  if (!signature || !get("Id") || !(Math.abs(now() - sent) <= MAX_AGE_SECONDS)) return false;
  const given = Uint8Array.from(signature[1].match(/../g), (pair) => parseInt(pair, 16));
  return crypto.subtle.verify("HMAC", await hmacKey(await eventSecret(env), "verify"), given, bytes(get("Id") + get("Timestamp") + text));
}

export async function twitchEvent(request, env, headers) {
  const reply = (status) => new Response(null, { status, headers });
  if (Number(request.headers.get("Content-Length") || 0) > MAX_EVENT) return reply(413);
  const text = await request.text();
  if (text.length > MAX_EVENT) return reply(413);
  if (!(await signedByTwitch(request, text, env))) return reply(403);
  const body = JSON.parse(text);
  const sub = body.subscription;
  if (sub?.type !== TYPE) return reply(204);
  const userId = String(sub.condition?.broadcaster_user_id || "");
  const kind = request.headers.get("Twitch-Eventsub-Message-Type");

  if (kind === "webhook_callback_verification") {
    const row = await env.DB.prepare("UPDATE ads SET status = 'on', sub_id = ? WHERE user_id = ? RETURNING channel")
      .bind(String(sub.id), userId).first();
    if (!row) return reply(404); // disconnected in the meantime: don't let it start
    const challenge = String(body.challenge);
    return new Response(challenge, { headers: { ...headers, "Content-Type": "text/plain", "Content-Length": String(bytes(challenge).length) } });
  }
  if (kind === "revocation") {
    await env.DB.prepare("UPDATE ads SET status = 'lost' WHERE sub_id = ?").bind(String(sub.id)).run();
  } else if (kind === "notification") {
    const duration = Number(body.event?.duration_seconds);
    const started = Math.floor(Date.parse(body.event?.started_at) / 1000);
    if (Number.isInteger(duration) && duration >= 1 && duration <= 3600 && Number.isInteger(started)) {
      await env.DB.batch([
        env.DB.prepare("DELETE FROM ad_breaks WHERE started_at < ?").bind(now() - KEEP_SECONDS),
        env.DB.prepare("INSERT OR IGNORE INTO ad_breaks (id, channel, started_at, duration) SELECT ?, channel, ?, ? FROM ads WHERE user_id = ?")
          .bind(request.headers.get("Twitch-Eventsub-Message-Id"), started, duration, userId),
      ]);
    }
  }
  return reply(204);
}

// ---- What the bot calls ----------------------------------------------------------------------------------------

// Ages instead of times: then the clock of the bot's computer doesn't matter.
export async function breaksForBot(env) {
  const [count, breaks] = await env.DB.batch([
    env.DB.prepare("SELECT COUNT(*) AS n FROM ads WHERE status = 'on'"),
    env.DB.prepare("SELECT id, channel, started_at, duration FROM ad_breaks WHERE started_at + duration > ? ORDER BY started_at")
      .bind(now() - LATE_SECONDS),
  ]);
  return { v: 1, connected: count.results[0].n, breaks: breaks.results.map((b) => (
    { id: b.id, channel: b.channel, age: Math.max(0, now() - b.started_at), duration: b.duration })) };
}
