import test from "node:test";
import assert from "node:assert/strict";
import worker from "../src/worker.js";
import { checkEdit } from "../src/rules.js";
import { fakeEnv } from "./fake-env.js";

const SITE = "https://settings.example";
const SETTINGS = { accounts: ["One#NA1"], links: { opgg: "https://op.gg/x" }, steam: null, switches: { help: false } };

function call(env, method, path, { cookie, body, headers = {}, origin = SITE } = {}) {
  const h = new Headers(headers);
  if (cookie) h.set("Cookie", cookie);
  if (method === "POST" && origin) h.set("Origin", origin);
  const text = body === undefined ? undefined : typeof body === "string" ? body : JSON.stringify(body);
  return worker.fetch(new Request(SITE + path, { method, headers: h, body: text, redirect: "manual" }), env);
}
const sync = (env, body, key = env.SYNC_KEY) =>
  call(env, "POST", "/bot/sync", { body, origin: null, headers: { Authorization: "Bearer " + key } });
const save = (env, cookie, changes, extra = {}) => call(env, "POST", "/api/save", { cookie, body: { changes }, ...extra });
const cookiePair = (res, name) =>
  res.headers.getSetCookie().find((c) => c.startsWith(name + "=") && !c.includes("Max-Age=0"))?.split(";")[0];

// Runs the real login with a pretend Twitch that says the visitor is `login`.
async function logIn(env, login, { state, twitch } = {}) {
  const seen = [];
  const real = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    seen.push([String(url), init]);
    if (twitch) return twitch(String(url));
    if (url.endsWith("/token")) return Response.json({ access_token: "tok" });
    if (url.endsWith("/users")) return Response.json({ data: [{ login }] });
    return new Response(null, { status: 200 });
  };
  try {
    const start = await call(env, "GET", "/login");
    const sent = new URL(start.headers.get("Location")).searchParams;
    const res = await call(env, "GET", `/auth/callback?code=abc&state=${state ?? sent.get("state")}`, {
      cookie: cookiePair(start, "__Host-dlb_state"),
    });
    return { res, seen, sent, cookie: cookiePair(res, "__Host-dlb_session") };
  } finally {
    globalThis.fetch = real;
  }
}
async function ready(login = "alice") {
  const env = fakeEnv();
  await sync(env, { v: 1, channels: { alice: SETTINGS, bob: SETTINGS } });
  return { env, cookie: (await logIn(env, login)).cookie };
}
const rewind = (env, seconds) => env.db.exec(`UPDATE channels SET saved_at = saved_at - ${seconds}, restart_at = restart_at - ${seconds}`);

test("login: sends state, stores only a hash, cancels the Twitch token", async () => {
  const env = fakeEnv();
  const { res, seen, sent, cookie } = await logIn(env, "alice");
  assert.equal(sent.get("redirect_uri"), SITE + "/auth/callback");
  assert.equal(res.headers.get("Location"), "/");
  assert.match(res.headers.getSetCookie().join("\n"), /__Host-dlb_session=[0-9a-f]{64}; Path=\/; Max-Age=\d+; HttpOnly; Secure; SameSite=Lax/);
  assert.notEqual(env.db.prepare("SELECT token_hash FROM sessions").get().token_hash, cookie.split("=")[1]);
  assert.ok(seen.some(([u]) => u.endsWith("/revoke")));
});
test("login: wrong state, no state cookie, or Twitch saying no gives no session", async () => {
  const env = fakeEnv();
  assert.equal((await logIn(env, "alice", { state: "0".repeat(64) })).cookie, undefined);
  assert.equal((await logIn(env, "alice", { twitch: () => new Response("{}", { status: 400 }) })).cookie, undefined);
  assert.equal((await logIn(env, "not a login!")).cookie, undefined);
  const bare = await call(env, "GET", "/auth/callback?code=abc&state=");
  assert.equal(bare.headers.get("Location"), "/?login=failed");
  assert.equal(env.db.prepare("SELECT COUNT(*) AS n FROM sessions").get().n, 0);
});
test("signed out, forged and expired cookies get nothing", async () => {
  const { env, cookie } = await ready();
  assert.equal((await call(env, "GET", "/api/me")).status, 401);
  assert.equal((await call(env, "GET", "/api/me", { cookie: "__Host-dlb_session=" + "a".repeat(64) })).status, 401);
  env.db.exec("UPDATE sessions SET expires_at = 1");
  assert.equal((await call(env, "GET", "/api/me", { cookie })).status, 401);
});
test("a streamer sees and changes only their own channel", async () => {
  const { env, cookie } = await ready();
  const me = await (await call(env, "GET", "/api/me", { cookie })).json();
  assert.equal(me.login, "alice");
  assert.deepEqual(me.settings.accounts, ["One#NA1"]);
  assert.equal(me.settings.switches.help, false);
  assert.equal(me.settings.switches.lolrecaps, true);
  const res = await call(env, "POST", "/api/save", { cookie, body: { channel: "bob", login: "bob", changes: { "switch.help": true } } });
  assert.equal(res.status, 200);
  assert.deepEqual(env.db.prepare("SELECT channel FROM edits").all().map((r) => r.channel), ["alice"]);
});
test("a streamer the bot is not in can't save", async () => {
  const { env, cookie } = await ready("stranger");
  assert.deepEqual(await (await call(env, "GET", "/api/me", { cookie })).json(), { login: "stranger", inBot: false });
  assert.equal((await save(env, cookie, { "switch.help": true })).status, 403);
  assert.equal(env.db.prepare("SELECT COUNT(*) AS n FROM edits").get().n, 0);
});
test("saves and logouts from another website are refused", async () => {
  const { env, cookie } = await ready();
  for (const origin of ["https://evil.example", "null", null]) {
    assert.equal((await save(env, cookie, { "switch.help": true }, { origin })).status, 403);
    assert.equal((await call(env, "POST", "/api/logout", { cookie, body: {}, origin })).status, 403);
  }
  assert.equal((await call(env, "GET", "/api/me", { cookie })).status, 200);
});
test("logout ends the session on the server", async () => {
  const { env, cookie } = await ready();
  assert.equal((await call(env, "POST", "/api/logout", { cookie, body: {} })).status, 200);
  assert.equal((await call(env, "GET", "/api/me", { cookie })).status, 401);
});
test("one bad value means nothing is saved", async () => {
  const { env, cookie } = await ready();
  const res = await save(env, cookie, { "switch.help": true, "link.opgg": "https://evil.example/op.gg" });
  assert.equal(res.status, 400);
  assert.deepEqual((await res.json()).errors, { "link.opgg": "bad_link" });
  assert.equal(env.db.prepare("SELECT COUNT(*) AS n FROM edits").get().n, 0);
  for (const body of ["[]", "x", "{}", { changes: [] }, { changes: {} }]) {
    assert.equal((await call(env, "POST", "/api/save", { cookie, body })).status, 400);
  }
});
test("value rules", () => {
  const good = [["link.opgg", "https://www.op.gg/a"], ["link.discord", "https://discord.gg/a"], ["link.deeplol", null],
    ["accounts", ["Some Test Name#NA1", "Two#EUW"]], ["steam", "76561197960278073"], ["steam", null], ["switch.lolkda", false]];
  for (const [f, v] of good) assert.equal(checkEdit(f, v), null, f);
  const bad = [["link.opgg", "http://op.gg/a"], ["link.opgg", "https://op.gg.evil.com"], ["link.opgg", "https://evilop.gg"],
    ["link.opgg", "https://op.gg@evil.com"], ["link.opgg", "https://a:b@op.gg/"], ["link.opgg", "https://op.gg/a b"],
    ["link.opgg", "https://op.gg/" + "a".repeat(200)], ["link.constructor", null], ["link.opgg.x", null],
    ["accounts", []], ["accounts", ["nohash"]], ["accounts", ["ab#NA1"]], ["accounts", [" Two#NA1"]], ["accounts", ["Two  Go#NA1"]], ["accounts", ["Seventeen letters#NA1"]], ["accounts", ["Two\nGo#NA1"]], ["accounts", ["One#NA1", "one#na1"]], ["accounts", "One#NA1"],
    ["accounts", ["Aaa#1a", "Bbb#1a", "Ccc#1a", "Ddd#1a", "Eee#1a", "Fff#1a"]], ["steam", "  "], ["steam", 5],
    ["switch.help", "false"], ["switch.nope", true], ["riot_id", "x"], ["__proto__", {}]];
  for (const [f, v] of bad) assert.notEqual(checkEdit(f, v), null, f + " " + JSON.stringify(v));
});
test("too many saves are slowed down, restarts more so", async () => {
  const { env, cookie } = await ready();
  assert.equal((await save(env, cookie, { accounts: ["Two#NA1"] })).status, 200);
  assert.equal((await save(env, cookie, { "switch.help": true })).status, 429);
  rewind(env, 5);
  assert.equal((await save(env, cookie, { steam: null })).status, 429);
  assert.equal((await save(env, cookie, { "switch.help": true })).status, 200);
  rewind(env, 61);
  assert.equal((await save(env, cookie, { steam: null })).status, 200);
});
test("sync needs the key, and a missing or short key on the server never opens it", async () => {
  const env = fakeEnv();
  const body = { v: 1, channels: { alice: SETTINGS } };
  assert.equal((await sync(env, body, "wrong")).status, 401);
  for (const key of [undefined, "", "short"]) {
    env.SYNC_KEY = key;
    assert.equal((await sync(env, body, key ?? "")).status, 401);
    assert.equal((await sync(env, body, "undefined")).status, 401);
  }
  assert.equal(env.db.prepare("SELECT COUNT(*) AS n FROM channels").get().n, 0);
});
test("a change goes to the bot, stays until confirmed, then leaves", async () => {
  const { env, cookie } = await ready();
  await save(env, cookie, { "switch.help": true });
  const body = { v: 1, channels: { alice: SETTINGS, bob: SETTINGS } };
  const [edit] = (await (await sync(env, body)).json()).edits;
  assert.deepEqual([edit.channel, edit.field, edit.value], ["alice", "switch.help", true]);
  assert.equal((await (await sync(env, body)).json()).edits.length, 1);
  const done = await (await sync(env, { ...body, results: [{ ...edit, ok: true }] })).json();
  assert.deepEqual(done.edits, []);
});
test("a newer save survives the answer to an older one", async () => {
  const { env, cookie } = await ready();
  const body = { v: 1, channels: { alice: SETTINGS, bob: SETTINGS } };
  await save(env, cookie, { steam: "111" });
  const [old] = (await (await sync(env, body)).json()).edits;
  rewind(env, 61);
  await save(env, cookie, { steam: "222" });
  const { edits } = await (await sync(env, { ...body, results: [{ ...old, ok: false, reason: "bad_steam" }] })).json();
  assert.deepEqual(edits.map((e) => e.value), ["222"]);
  assert.deepEqual((await (await call(env, "GET", "/api/me", { cookie })).json()).refused, {});
});
test("a refused change is shown to the streamer until the next save", async () => {
  const { env, cookie } = await ready();
  const body = { v: 1, channels: { alice: SETTINGS, bob: SETTINGS } };
  await save(env, cookie, { steam: "111" });
  const [edit] = (await (await sync(env, body)).json()).edits;
  await sync(env, { ...body, results: [{ ...edit, ok: false, reason: "bad_steam" }] });
  const me = async () => (await call(env, "GET", "/api/me", { cookie })).json();
  assert.deepEqual([(await me()).pending, (await me()).refused], [{}, { steam: "bad_steam" }]);
  rewind(env, 61);
  await save(env, cookie, { steam: "222" });
  assert.deepEqual((await me()).refused, {});
});
test("a channel removed from the bot loses its data and its session", async () => {
  const { env, cookie } = await ready();
  await save(env, cookie, { "switch.help": true });
  await sync(env, { v: 1, channels: { bob: SETTINGS } });
  assert.equal((await call(env, "GET", "/api/me", { cookie })).status, 401);
  for (const table of ["edits", "sessions"]) assert.equal(env.db.prepare(`SELECT COUNT(*) AS n FROM ${table}`).get().n, 0);
  assert.deepEqual(env.db.prepare("SELECT login FROM channels").all().map((r) => r.login), ["bob"]);
});
test("a bad or empty sync deletes nobody", async () => {
  const { env } = await ready();
  for (const body of [{}, { channels: {} }, { channels: [] }, { channels: { "Bad Name": {} } }, "x", "x".repeat(70000)]) {
    assert.equal((await sync(env, body)).status, 400);
  }
  assert.equal(env.db.prepare("SELECT COUNT(*) AS n FROM channels").get().n, 2);
});
test("only known settings are stored", async () => {
  const env = fakeEnv();
  await sync(env, { v: 1, channels: { alice: { ...SETTINGS, secret: "x", links: { opgg: 5, evil: "y" } } } });
  const stored = JSON.parse(env.db.prepare("SELECT settings FROM channels").get().settings);
  assert.deepEqual(Object.keys(stored), ["accounts", "links", "steam", "switches"]);
  assert.deepEqual(stored.links, { opgg: null, deeplol: null, discord: null });
});
test("an unchanged sync writes nothing", async () => {
  const { env } = await ready();
  const count = () => env.db.prepare("SELECT total_changes() AS n").get().n;
  const before = count();
  await sync(env, { v: 1, channels: { alice: SETTINGS, bob: SETTINGS } });
  assert.equal(count(), before);
});
test("any other address only leads to the real one", async () => {
  const { env, cookie } = await ready();
  const other = "https://abc123.settings.example";
  const go = (method, path, headers = {}) =>
    worker.fetch(new Request(other + path, { method, headers, redirect: "manual" }), env);
  assert.equal((await go("GET", "/")).headers.get("Location"), SITE + "/");
  assert.equal((await go("GET", "/login")).status, 404);
  assert.equal((await go("GET", "/api/me", { Cookie: cookie })).status, 404);
  assert.equal((await go("POST", "/bot/sync", { Authorization: "Bearer " + env.SYNC_KEY })).status, 404);
  delete env.PUBLIC_URL;
  assert.equal((await call(env, "GET", "/")).status, 500);
});
test("the page is served locked down; unknown addresses are 404", async () => {
  const env = fakeEnv();
  const res = await call(env, "GET", "/");
  assert.match(res.headers.get("Content-Security-Policy"), /default-src 'none'; script-src 'nonce-[0-9a-f]{64}'/);
  assert.equal(res.headers.get("X-Frame-Options"), "DENY");
  assert.equal((await call(env, "GET", "/bot/sync")).status, 404);
});
// ---- Socials, timed messages and commands (v1.3) ----
const SOCIAL = { name: "TikTok", url: "https://www.tiktok.com/@a" };
const TIMER = { name: "Socials", on: true, messages: ["Follow me: {socials}"], every: 10, offline: 60, lines: 10 };
const COMMAND = { name: "hug", reply: "A hug for chat", cooldown: 10, who: "everyone" };
const NEW_BOT = { ...SETTINGS, socials: [SOCIAL], discordall: true, timers: [TIMER], commands: [COMMAND] };

test("socials, timed message and command rules", () => {
  const discord = (path) => ({ name: path, url: "https://discord.gg/" + path });
  const sized = (n) => ["a", "b", "c", "d"].map((name) => ({ name, url: "https://x.com/" + "a".repeat(n - 14) }));
  const good = [["socials", []], ["socials", [SOCIAL, discord("a")]], ["socials", sized(94)], ["discordall", false], ["timers", []], ["commands", []],
    ["timers", [{ ...TIMER, messages: ["{RANK} { x } {1}", "b\nc", "c"], every: 5, offline: null, lines: 1 }]],
    ["timers", [{ ...TIMER, messages: ["a".repeat(450)], every: 240, offline: 1440, lines: 100 }]],
    ["commands", [{ ...COMMAND, name: "discord", cooldown: 5, who: "subs" }, { ...COMMAND, cooldown: 3600, who: "mods" }]]];
  for (const [f, v] of good) assert.equal(checkEdit(f, v), null, f + " " + JSON.stringify(v).slice(0, 80));
  const socials = [null, {}, [null], [{ name: "a" }], [{ ...SOCIAL, name: "" }], [{ ...SOCIAL, name: "a".repeat(21) }], [{ ...SOCIAL, name: "/a" }],
    [{ ...SOCIAL, name: "{rank}" }], [SOCIAL, { ...SOCIAL, name: "tiktok" }], [discord("a"), discord("b")], sized(95),
    Array.from({ length: 9 }, (_, i) => ({ name: "n" + i, url: "https://x.com/a" })),
    ...["http://x.com/a", "https://localhost", "https://a:b@x.com", "https://x.com/a b", "https://x.com/{rank}", "javascript:alert(1)", "https://x.com/" + "a".repeat(200), 5]
      .map((url) => [{ name: "a", url }])];
  for (const v of socials) assert.equal(checkEdit("socials", v), "bad_socials", JSON.stringify(v).slice(0, 80));
  const timers = [{ name: "" }, { name: "a".repeat(31) }, { on: 1 }, { messages: [] }, { messages: ["a", "b", "c", "d"] }, { messages: ["/ban a"] },
    { messages: [".me a"] }, { messages: ["!rank"] }, { messages: [" /ban a"] }, { messages: ["{foo}"] }, { messages: [" "] }, { messages: ["a".repeat(451)] },
    { every: 4 }, { every: 241 }, { every: 10.5 }, { every: "10" }, { offline: 14 }, { offline: 1441 }, { offline: undefined }, { lines: 0 }, { lines: 101 }];
  for (const change of timers) assert.equal(checkEdit("timers", [{ ...TIMER, ...change }]), "bad_timers", JSON.stringify(change).slice(0, 80));
  assert.equal(checkEdit("timers", [TIMER, { ...TIMER, name: "SOCIALS" }]), "bad_timers");
  assert.equal(checkEdit("timers", Array.from({ length: 6 }, (_, i) => ({ ...TIMER, name: "n" + i }))), "bad_timers");
  const commands = [{ name: "dlb" }, { name: "!hug" }, { name: "Hug" }, { name: "a b" }, { name: "" }, { name: "a".repeat(26) }, { name: "a\n" }, { reply: "/ban a" },
    { reply: "" }, { cooldown: 4 }, { cooldown: 3601 }, { who: "vips" }, { who: undefined }];
  for (const change of commands) assert.equal(checkEdit("commands", [{ ...COMMAND, ...change }]), "bad_commands", JSON.stringify(change));
  assert.equal(checkEdit("commands", [COMMAND, COMMAND]), "bad_commands");
  assert.equal(checkEdit("commands", Array.from({ length: 21 }, (_, i) => ({ ...COMMAND, name: "n" + i }))), "bad_commands");
  assert.equal(checkEdit("discordall", "yes"), "bad_switch");
});
test("what a new bot reports is kept, cleaned; an older bot leaves the new parts out", async () => {
  const env = fakeEnv();
  const stored = () => JSON.parse(env.db.prepare("SELECT settings FROM channels").get().settings);
  await sync(env, { v: 1, channels: { alice: { ...NEW_BOT, timers: [{ ...TIMER, secret: "x" }, null, "x"], commands: [{ ...COMMAND, who: "x" }] } } });
  assert.deepEqual(stored().socials, [SOCIAL]);
  assert.equal(stored().discordall, true);
  assert.deepEqual(stored().timers, [TIMER]);
  assert.deepEqual(stored().commands, [{ ...COMMAND, who: "mods" }]);
  await sync(env, { v: 1, channels: { alice: SETTINGS } });
  assert.deepEqual(Object.keys(stored()), ["accounts", "links", "steam", "switches"]);
});
test("a full report from every channel fits, a full save too", async () => {
  const env = fakeEnv();
  const long = "\u{1F409}".repeat(200);
  const full = { ...NEW_BOT, timers: Array.from({ length: 5 }, (_, i) => ({ ...TIMER, name: "n" + i, messages: [long, long, long] })),
    commands: Array.from({ length: 20 }, (_, i) => ({ ...COMMAND, name: "n" + i, reply: long })) };
  const channels = Object.fromEntries(Array.from({ length: 10 }, (_, i) => ["chan" + i, full]));
  channels.alice = full;
  assert.equal((await sync(env, { v: 1, channels })).status, 200);
  const { cookie } = await logIn(env, "alice");
  assert.equal((await save(env, cookie, { socials: [], discordall: false, timers: full.timers, commands: full.commands })).status, 200);
  const me = await (await call(env, "GET", "/api/me", { cookie })).json();
  assert.deepEqual(me.pending.timers, full.timers);
  assert.equal(me.settings.commands[0].reply, long);
});
