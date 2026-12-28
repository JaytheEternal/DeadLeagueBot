// Ad breaks: connecting, what Twitch calls, what the bot calls. A pretend Twitch, no network.
import test from "node:test";
import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import worker from "../src/worker.js";
import { checkEdit } from "../src/rules.js";
import { fakeEnv } from "./fake-env.js";

const SITE = "https://settings.example";
const HOOK = SITE + "/twitch/events";
const DEFAULTS = { start: { on: true, text: "Ads are running for {length}, back soon!" }, end: { on: true, text: "Ads are over, welcome back!" } };
const SETTINGS = { accounts: ["One#NA1"], links: {}, steam: null, switches: {}, socials: [], discordall: false, timers: [], commands: [], ads: DEFAULTS };

function call(env, method, path, { cookie, body, headers = {}, origin = SITE } = {}) {
  const h = new Headers(headers);
  if (cookie) h.set("Cookie", cookie);
  if (method === "POST" && origin) h.set("Origin", origin);
  return worker.fetch(new Request(SITE + path, { method, headers: h, body: body === undefined ? undefined : typeof body === "string" ? body : JSON.stringify(body), redirect: "manual" }), env);
}
const bot = (env, method, path, body) => call(env, method, path, { body, origin: null, headers: { Authorization: "Bearer " + env.SYNC_KEY } });
const report = (env, names = ["alice", "bob"]) => bot(env, "POST", "/bot/sync", { v: 1, channels: Object.fromEntries(names.map((n) => [n, SETTINGS])) });
const me = async (env, cookie) => (await call(env, "GET", "/api/me", { cookie })).json();
const asks = async (env) => (await bot(env, "GET", "/bot/ads")).json();
const cookiePair = (res, name) => res.headers.getSetCookie().find((c) => c.startsWith(name + "=") && !c.includes("Max-Age=0"))?.split(";")[0];

// A pretend Twitch. `scopes`: what the streamer allowed. `create`: what it answers to a new subscription.
function twitch({ login = "alice", scopes = [], create = () => Response.json({ data: [{ id: "sub1" }] }, { status: 202 }), list = [] } = {}) {
  const seen = [];
  const fetch = async (url, init = {}) => {
    url = String(url);
    const data = init.body instanceof URLSearchParams ? Object.fromEntries(init.body) : init.body ? JSON.parse(init.body) : null;
    seen.push({ url, method: init.method || "GET", data, auth: init.headers?.Authorization });
    if (url.endsWith("/token")) return Response.json(data.grant_type === "client_credentials" ? { access_token: "app" } : { access_token: "user", scope: scopes });
    if (url.endsWith("/helix/users")) return Response.json({ data: [{ id: "77", login }] });
    if (url.includes("/eventsub/")) return init.method === "POST" ? create() : init.method === "DELETE" ? new Response(null, { status: 204 }) : Response.json({ data: list });
    return new Response(null, { status: 200 });
  };
  return { seen, fetch, revoked: () => seen.some((c) => c.url.endsWith("/revoke")) };
}
async function during(fake, work) {
  const real = globalThis.fetch;
  globalThis.fetch = fake.fetch;
  try { return await work(); } finally { globalThis.fetch = real; }
}
const visit = (env, path, cookie, answer = "code=abc") => during(env.twitch, async () => {
  const start = await call(env, "GET", path, { cookie });
  const sent = new URL(start.headers.get("Location"), SITE).searchParams;
  const cookies = [cookie, cookiePair(start, "__Host-dlb_state")].filter(Boolean).join("; ");
  return { sent, res: await call(env, "GET", `/auth/callback?${answer}&state=${sent.get("state")}`, { cookie: cookies }) };
});
async function signedIn(login = "alice") {
  const env = fakeEnv();
  await report(env);
  env.twitch = twitch({ login });
  return { env, cookie: cookiePair((await visit(env, "/login")).res, "__Host-dlb_session") };
}

function event(env, type, body, { id = "m1", at = Date.now(), secret, sign } = {}) {
  const text = JSON.stringify(body), stamp = new Date(at).toISOString();
  const key = secret ?? createHmac("sha256", env.TWITCH_CLIENT_SECRET).update("eventsub").digest("hex");
  return call(env, "POST", "/twitch/events", { origin: null, body: text, headers: {
    "Twitch-Eventsub-Message-Id": id, "Twitch-Eventsub-Message-Timestamp": stamp, "Twitch-Eventsub-Message-Type": type,
    "Twitch-Eventsub-Message-Signature": sign ?? "sha256=" + createHmac("sha256", key).update(id + stamp + text).digest("hex"),
  } });
}
const sub = (id = "sub1", user = "77") => ({ id, type: "channel.ad_break.begin", condition: { broadcaster_user_id: user } });
const confirm = (env) => event(env, "webhook_callback_verification", { challenge: "say-this", subscription: sub() });
const adBreak = (env, secondsAgo, duration, extra) => event(env, "notification", { subscription: sub(), event: {
  broadcaster_user_id: "77", duration_seconds: duration, started_at: new Date(Date.now() - secondsAgo * 1000).toISOString(), is_automatic: true } }, extra);
async function connected() {
  const { env, cookie } = await signedIn();
  env.twitch = twitch({ scopes: ["channel:read:ads"] });
  const { res, sent } = await visit(env, "/ads/connect", cookie);
  return { env, cookie, res, sent };
}

test("connect: asks only for the ads permission, keeps no token, waits for Twitch's check, then is on", async () => {
  const { env, cookie, res, sent } = await connected();
  assert.equal(sent.get("scope"), "channel:read:ads");
  assert.equal(sent.get("redirect_uri"), SITE + "/auth/callback");
  assert.equal(res.headers.get("Location"), "/?ads=connected");
  const made = env.twitch.seen.find((c) => c.url.includes("/eventsub/"));
  assert.equal(made.auth, "Bearer app");
  assert.deepEqual([made.data.type, made.data.version, made.data.condition], ["channel.ad_break.begin", "1", { broadcaster_user_id: "77" }]);
  assert.equal(made.data.transport.callback, HOOK);
  assert.match(made.data.transport.secret, /^[0-9a-f]{64}$/);
  assert.equal(env.twitch.revoked(), false); // cancelling could take the permission back
  assert.doesNotMatch(JSON.stringify(env.db.prepare("SELECT * FROM ads").all()), /user"|app"/);
  assert.equal((await me(env, cookie)).ads, "waiting");
  const answer = await confirm(env);
  assert.equal(answer.status, 200);
  assert.equal(await answer.text(), "say-this");
  assert.equal(answer.headers.get("Content-Type"), "text/plain");
  assert.equal((await me(env, cookie)).ads, "on");
});
test("connect: Twitch's check may come before Twitch's answer", async () => {
  const { env, cookie } = await signedIn();
  env.twitch = twitch({ scopes: ["channel:read:ads"], create: async () => {
    assert.equal((await confirm(env)).status, 200);
    return Response.json({ data: [{ id: "sub1" }] }, { status: 202 });
  } });
  await visit(env, "/ads/connect", cookie);
  assert.equal((await me(env, cookie)).ads, "on");
});
test("connect: no, a different account, no permission or Twitch trouble changes nothing", async () => {
  for (const [fake, answer, word, revoked] of [
    [{ scopes: ["channel:read:ads"] }, "error=access_denied", "failed", false],
    [{ scopes: ["channel:read:ads"], login: "bob" }, "code=abc", "other", true],
    [{ scopes: [] }, "code=abc", "failed", true],
    [{ scopes: ["channel:read:ads"], create: () => new Response("{}", { status: 403 }) }, "code=abc", "failed", false],
  ]) {
    const { env, cookie } = await signedIn();
    env.twitch = twitch(fake);
    const { res } = await visit(env, "/ads/connect", cookie, answer);
    assert.equal(res.headers.get("Location"), "/?ads=" + word);
    assert.equal(env.twitch.revoked(), revoked);
    assert.equal((await me(env, cookie)).ads, "off");
  }
});
test("connect: a failed second try keeps the working one; an existing subscription is used again", async () => {
  const { env, cookie } = await connected();
  await confirm(env);
  env.twitch = twitch({ scopes: ["channel:read:ads"], create: () => new Response("{}", { status: 500 }) });
  await visit(env, "/ads/connect", cookie);
  assert.equal((await me(env, cookie)).ads, "on");
  env.twitch = twitch({ scopes: ["channel:read:ads"], create: () => new Response("{}", { status: 409 }),
    list: [{ ...sub("other"), status: "enabled", transport: { callback: "https://elsewhere.example" } }, { ...sub("sub9"), status: "enabled", transport: { callback: HOOK } }] });
  await visit(env, "/ads/connect", cookie);
  assert.equal(env.db.prepare("SELECT sub_id FROM ads").get().sub_id, "sub9");
  assert.equal((await me(env, cookie)).ads, "on");
});
test("connect needs a signed-in streamer the bot is in", async () => {
  const env = fakeEnv();
  await report(env);
  assert.equal((await call(env, "GET", "/ads/connect")).headers.get("Location"), "/");
  const stranger = await signedIn("carol");
  assert.equal((await call(stranger.env, "GET", "/ads/connect", { cookie: stranger.cookie })).headers.get("Location"), "/");
});
test("a plain login cancels its token, except when ads are connected", async () => {
  const { env } = await signedIn();
  assert.equal(env.twitch.revoked(), true);
  const second = await connected();
  second.env.twitch = twitch();
  assert.ok(cookiePair((await visit(second.env, "/login")).res, "__Host-dlb_session"));
  assert.equal(second.env.twitch.revoked(), false);
});
test("only messages signed by Twitch, and recent ones, count", async () => {
  const { env } = await connected();
  await confirm(env);
  assert.equal((await adBreak(env, 1, 90, { secret: "wrong" })).status, 403);
  assert.equal((await adBreak(env, 1, 90, { sign: "" })).status, 403);
  assert.equal((await adBreak(env, 1, 90, { sign: "sha256=" + "0".repeat(64) })).status, 403);
  assert.equal((await adBreak(env, 1, 90, { at: Date.now() - 700_000 })).status, 403);
  assert.deepEqual((await asks(env)).breaks, []);
  assert.equal((await adBreak(env, 1, 90)).status, 204);
  assert.equal((await asks(env)).breaks.length, 1);
});
test("the bot gets ages, each break once, and only for connected channels", async () => {
  const { env } = await connected();
  assert.equal((await asks(env)).connected, 0);
  await confirm(env);
  await adBreak(env, 5, 90, { id: "a" });
  await adBreak(env, 5, 90, { id: "a" }); // Twitch may send one twice
  await event(env, "notification", { subscription: sub("x", "88"), event: { duration_seconds: 90, started_at: new Date().toISOString() } }, { id: "b" });
  await adBreak(env, 5, "ninety", { id: "c" });
  const answer = await asks(env);
  assert.equal(answer.v, 1);
  assert.equal(answer.connected, 1);
  assert.equal(answer.breaks.length, 1);
  const [{ id, channel, age, duration }] = answer.breaks;
  assert.deepEqual([id, channel, duration], ["a", "alice", 90]);
  assert.ok(age >= 5 && age <= 7);
  assert.equal((await call(env, "GET", "/bot/ads")).status, 401);
});
test("a finished break leaves after a minute, old ones are deleted", async () => {
  const { env } = await connected();
  await confirm(env);
  await adBreak(env, 140, 90, { id: "a" });
  await adBreak(env, 160, 90, { id: "b" });
  assert.deepEqual((await asks(env)).breaks.map((b) => b.id), ["a"]);
  env.db.exec("UPDATE ad_breaks SET started_at = started_at - 4000");
  await adBreak(env, 0, 30, { id: "c" });
  assert.equal(env.db.prepare("SELECT COUNT(*) AS n FROM ad_breaks").get().n, 1);
});
test("when Twitch stops it, the page says so", async () => {
  const { env, cookie } = await connected();
  await confirm(env);
  assert.equal((await event(env, "revocation", { subscription: { ...sub(), status: "authorization_revoked" } })).status, 204);
  assert.equal((await me(env, cookie)).ads, "lost");
  assert.equal((await asks(env)).connected, 0);
});
test("disconnect removes everything, also at Twitch, even when Twitch can't be reached", async () => {
  for (const broken of [false, true]) {
    const { env, cookie } = await connected();
    await confirm(env);
    await adBreak(env, 1, 90);
    env.twitch = twitch();
    if (broken) env.twitch.fetch = async () => { throw new Error("no network"); };
    const res = await during(env.twitch, () => call(env, "POST", "/api/ads/disconnect", { cookie }));
    assert.equal((await res.json()).ads, "off");
    assert.equal(env.db.prepare("SELECT COUNT(*) AS n FROM ad_breaks").get().n, 0);
    if (!broken) assert.ok(env.twitch.seen.some((c) => c.method === "DELETE" && c.url.endsWith("?id=sub1")));
    assert.equal((await confirm(env)).status, 404); // a late check doesn't bring it back
    assert.equal((await call(env, "POST", "/api/ads/disconnect", { cookie, origin: "https://evil.example" })).status, 403);
  }
});
test("a channel removed from the bot is disconnected too", async () => {
  const { env } = await connected();
  await confirm(env);
  env.twitch = twitch();
  await during(env.twitch, () => report(env, ["bob"]));
  assert.equal(env.db.prepare("SELECT COUNT(*) AS n FROM ads").get().n, 0);
  assert.ok(env.twitch.seen.some((c) => c.method === "DELETE"));
});
test("message rules, and what the bot reports", async () => {
  const withText = (text) => ({ start: { on: true, text }, end: DEFAULTS.end });
  for (const good of [DEFAULTS, withText("{LENGTH} of ads. {socials}"), withText("x".repeat(450))]) assert.equal(checkEdit("ads", good), null);
  for (const bad of [null, [], {}, { start: DEFAULTS.start }, { ...DEFAULTS, more: 1 }, { ...DEFAULTS, end: { on: 1, text: "x" } }, withText(""), withText("/ban x"),
    withText("{size}"), withText("{length}" + "x".repeat(440))]) assert.equal(checkEdit("ads", bad), "bad_ads", JSON.stringify(bad)?.slice(0, 60));
  assert.equal(checkEdit("timers", [{ name: "A", on: true, messages: ["{length}"], every: 10, offline: null, lines: 10 }]), "bad_timers");
  const { env, cookie } = await signedIn();
  assert.deepEqual((await me(env, cookie)).settings.ads, DEFAULTS);
});
