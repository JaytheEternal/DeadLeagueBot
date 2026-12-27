// The whole page. Everything that comes from the server is written with textContent or .value, never as HTML.
const STYLE = `
:root { color-scheme: dark; --bg:#0f1115; --card:#181b22; --line:#2b303b; --text:#e9ebf0; --dim:#a0a7b5; --accent:#e0a84a; --bad:#ff8f80; --good:#7fd6a0; }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--bg); color: var(--text); font: 16px/1.5 system-ui, "Segoe UI", sans-serif; }
main { max-width: 680px; margin: 0 auto; padding: 32px 16px 120px; }
header { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-bottom: 24px; }
h1 { font-size: 24px; margin: 0; } h2 { font-size: 18px; margin: 0 0 4px; }
p { margin: 0 0 12px; } .dim { color: var(--dim); font-size: 14px; }
section { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 20px; margin-bottom: 16px; }
.row { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 12px 0; border-top: 1px solid var(--line); }
#louis { margin: 12px 0 8px; } .row label { flex: 1; } .row small { display: block; color: var(--dim); font-size: 14px; }
.field { padding: 8px 0; } .field label { display: block; margin-bottom: 4px; }
input[type=text] { width: 100%; padding: 10px 12px; font: inherit; color: var(--text); background: var(--bg); border: 1px solid var(--line); border-radius: 6px; }
input[type=checkbox] { appearance: none; flex: none; width: 44px; height: 24px; margin: 0; border-radius: 12px; background: #4a5160; position: relative; cursor: pointer; }
input[type=checkbox]::after { content: ""; position: absolute; top: 3px; left: 3px; width: 18px; height: 18px; border-radius: 50%; background: #fff; }
input[type=checkbox]:checked { background: var(--accent); } input[type=checkbox]:checked::after { left: 23px; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
button, .button { display: inline-block; font: inherit; font-weight: 600; padding: 10px 18px; border-radius: 6px; border: 1px solid var(--line); background: transparent; color: var(--text); cursor: pointer; text-decoration: none; }
.primary { background: var(--accent); border-color: var(--accent); color: #1b1406; } button:disabled { opacity: .5; cursor: default; }
.note { font-size: 14px; margin: 4px 0 0; } .note.bad, .bad { color: var(--bad); } .note.wait { color: var(--accent); } .good { color: var(--good); }
#bar { position: fixed; inset: auto 0 0 0; background: var(--card); border-top: 1px solid var(--line); }
#bar div { max-width: 680px; margin: 0 auto; padding: 12px 16px; display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.account { display: flex; gap: 8px; margin-bottom: 8px; }
`;

const BODY = `
<main>
<header><h1>DeadLeagueBot settings</h1><button id="logout" hidden>Log out</button></header>
<section id="signedout" hidden>
  <h2>Set up the bot for your channel</h2>
  <p>Log in with Twitch to change what the bot does in your chat. The page only learns your Twitch name. It can't post or change anything on your channel.</p>
  <p id="loginfailed" class="bad" hidden>The Twitch login didn't finish. Please try again.</p>
  <a class="button primary" href="/login">Log in with Twitch</a>
</section>
<section id="notinbot" hidden>
  <h2>The bot isn't in your channel</h2>
  <p>You're logged in as <b id="who"></b>, but DeadLeagueBot isn't running there. Ask Jay to add it.</p>
</section>
<p id="broken" class="bad" role="alert" hidden>The settings couldn't be loaded. Reload the page to try again.</p>
<form id="settings" hidden>
  <p>Channel: <b id="channel"></b> <span id="online" class="dim"></span></p>
  <section><h2>What the bot posts</h2><p class="dim">Games are still counted while something is off.</p><div id="switches"></div>
    <button type="button" id="louis">I also use LouisGameDev's bot</button><p class="dim">Turns off what that bot already answers: !rank, !kda and !help.</p></section>
  <section><h2>League accounts</h2><p class="dim">Written as Name#TAG, up to 5. The bot restarts to apply this, which takes about a minute.</p>
    <div id="accounts"></div><button type="button" id="addaccount">Add account</button><p class="note" data-note="accounts"></p></section>
  <section><h2>Deadlock account</h2><p class="dim">Your SteamID64 or steamcommunity.com/profiles link. Leave it empty to turn Deadlock off. The bot restarts to apply this.</p>
    <input type="text" id="steam" aria-label="Deadlock account" maxlength="100" autocomplete="off"><p class="note" data-note="steam"></p></section>
  <section><h2>Links</h2><p class="dim">What the bot answers to these commands. Leave one empty to turn it off.</p><div id="links"></div></section>
</form>
</main>
<div id="bar" hidden><div><span id="status" role="status"></span><button id="save" class="primary" disabled>Save</button></div></div>
`;

const SCRIPT = `
"use strict";
const $ = (id) => document.getElementById(id);
const SWITCHES = [
  ["lolrecaps", "League recaps", "Posts the result after each League game"],
  ["lolrank", "League rank", "!rank"],
  ["lolkda", "League KDA", "!kda"],
  ["lolstats", "Other League stats", "!cs !kp !damage !vision !stats"],
  ["dlrecaps", "Deadlock recaps", "Posts the result after each Deadlock game"],
  ["dlstats", "Deadlock stats", "!rank !stats !kda"],
  ["session", "Session and record", "!session !record"],
  ["greetings", "Greetings", "!hello !hi !gm !gn !lurk !unlurk"],
  ["help", "Command list", "!help !commands"],
];
const LOUIS = ["lolrank", "lolkda", "help"]; // same list as the "louis" preset in the bot
const LINKS = [["opgg", "!opgg"], ["deeplol", "!deeplol"], ["discord", "!discord"]];
const REASONS = {
  bad_accounts: "Use Name#TAG, up to 5 accounts, each one once.",
  bad_steam: "Use your SteamID64 or a steamcommunity.com/profiles link.",
  bad_link: "Use an https link to the right site: op.gg, deeplol.gg or discord.",
  not_saved: "The bot couldn't save this. Please tell Jay.",
};
let data = null, base = {}, timer = null;

function make(tag, props, ...kids) { const el = Object.assign(document.createElement(tag), props); el.append(...kids); return el; }
function show(id, on) { $(id).hidden = !on; }

for (const [name, title, hint] of SWITCHES) {
  const box = make("input", { type: "checkbox", id: "switch." + name });
  box.setAttribute("role", "switch");
  const label = make("label", { htmlFor: box.id }, title, make("small", { textContent: hint }));
  const note = make("p", { className: "note" }); note.dataset.note = box.id;
  label.append(note);
  $("switches").append(make("div", { className: "row" }, label, box));
}
for (const [name, title] of LINKS) {
  const input = make("input", { type: "text", id: "link." + name, maxLength: 200, autocomplete: "off" });
  const note = make("p", { className: "note" }); note.dataset.note = input.id;
  $("links").append(make("div", { className: "field" }, make("label", { htmlFor: input.id, textContent: title }), input, note));
}

function addAccount(value) {
  const input = make("input", { type: "text", value: value || "", maxLength: 22, placeholder: "Name#TAG", autocomplete: "off" });
  input.setAttribute("aria-label", "League account");
  const remove = make("button", { type: "button", textContent: "Remove" });
  const row = make("div", { className: "account" }, input, remove);
  remove.onclick = () => { row.remove(); refresh(); };
  $("accounts").append(row);
  return input;
}

// The form as {field: value}, in the shape the server takes.
function readForm() {
  const out = {};
  for (const [name] of SWITCHES) out["switch." + name] = $("switch." + name).checked;
  for (const [name] of LINKS) out["link." + name] = $("link." + name).value.trim() || null;
  out.accounts = [...document.querySelectorAll(".account input")].map((i) => i.value.trim()).filter(Boolean);
  out.steam = $("steam").value.trim() || null;
  return out;
}
function changes() {
  const form = readForm(), out = {};
  for (const key of Object.keys(form)) if (JSON.stringify(form[key]) !== JSON.stringify(base[key])) out[key] = form[key];
  return out;
}
function refresh() {
  $("save").disabled = !Object.keys(changes()).length;
  $("addaccount").disabled = document.querySelectorAll(".account").length >= 5;
}
function say(text, kind) { $("status").textContent = text; $("status").className = kind || ""; }
function notes(map, kind) {
  for (const [field, text] of Object.entries(map)) {
    const el = document.querySelector('[data-note="' + field + '"]');
    if (el) { el.textContent = text; el.className = "note " + kind; }
  }
}
const reason = (code) => REASONS[code] || "The bot didn't accept this.";
const mapValues = (obj, fn) => Object.fromEntries(Object.entries(obj).map(([k, v]) => [k, fn(v)]));

function fill() {
  const s = data.settings, p = data.pending;
  const value = (field, current) => (Object.hasOwn(p, field) ? p[field] : current);
  for (const [name] of SWITCHES) $("switch." + name).checked = value("switch." + name, s.switches[name]);
  for (const [name] of LINKS) $("link." + name).value = value("link." + name, s.links[name]) || "";
  $("accounts").replaceChildren();
  for (const a of value("accounts", s.accounts)) addAccount(a);
  $("steam").value = value("steam", s.steam) || "";
  base = readForm();
}
function status() {
  document.querySelectorAll("[data-note]").forEach((el) => { el.textContent = ""; });
  notes(mapValues(data.pending, () => "Waiting for the bot"), "wait");
  notes(mapValues(data.refused, reason), "bad");
  const online = data.seenSecondsAgo < 600;
  $("online").textContent = online ? "(bot online)" : "(bot offline)";
  const waiting = Object.keys(data.pending).length > 0;
  if (waiting) say(online ? "Saved. The bot picks it up within a minute." : "Saved. The bot is offline and will pick it up when it's back.");
  else if (Object.keys(data.refused).length) say("The bot didn't accept a change. See above.", "bad");
  else if (timer) say("Done. The bot is using your settings.", "good");
  clearTimeout(timer);
  timer = waiting ? setTimeout(load, 10000) : null;
}
function render(fresh) {
  const editing = data && Object.keys(changes()).length > 0;
  data = fresh;
  show("signedout", false); show("logout", true);
  show("notinbot", !data.inBot); show("settings", data.inBot); show("bar", data.inBot);
  if (!data.inBot) { $("who").textContent = data.login; return; }
  $("channel").textContent = data.login;
  if (!editing) fill();
  status(); refresh();
}
async function call(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return { status: res.status, body: await res.json().catch(() => ({})) };
}
async function load() {
  try {
    const res = await call("/api/me");
    if (res.status === 401) {
      for (const id of ["settings", "bar", "logout", "notinbot"]) show(id, false);
      show("signedout", true);
      show("loginfailed", new URLSearchParams(location.search).get("login") === "failed");
    } else if (res.status === 200) render(res.body);
    else throw new Error();
  } catch {
    if (data) timer = setTimeout(load, 30000); else show("broken", true);
  }
}
$("save").onclick = async () => {
  const todo = changes();
  $("save").disabled = true;
  if (todo.accounts && !todo.accounts.length) {
    notes({ accounts: "Keep at least one account." }, "bad"); say("Not saved.", "bad"); refresh(); return;
  }
  say("Saving");
  try {
    const res = await call("/api/save", { changes: todo });
    if (res.status === 200) { base = readForm(); render(res.body); return; }
    if (res.body.error === "invalid") { notes(mapValues(res.body.errors, reason), "bad"); say("Not saved. See above.", "bad"); }
    else if (res.status === 429) say("Not saved. Please wait a minute between changes.", "bad");
    else if (res.status === 401) say("Not saved. Please reload the page and log in again.", "bad");
    else say("Not saved. Please try again.", "bad");
  } catch { say("Not saved. Check your connection and try again.", "bad"); }
  refresh();
};
$("louis").onclick = () => { for (const name of LOUIS) $("switch." + name).checked = false; refresh(); };
$("logout").onclick = async () => { await call("/api/logout", {}).catch(() => {}); location.href = "/"; };
$("addaccount").onclick = () => { addAccount("").focus(); refresh(); };
$("settings").addEventListener("input", refresh);
$("settings").addEventListener("submit", (e) => { e.preventDefault(); if (!$("save").disabled) $("save").click(); });
load();
`;

export const page = (nonce) => `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DeadLeagueBot settings</title><style nonce="${nonce}">${STYLE}</style></head>
<body>${BODY}<script nonce="${nonce}">${SCRIPT}</script></body></html>`;
