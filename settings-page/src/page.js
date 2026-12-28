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
#socialspreview { margin: 16px 0; } #louis { margin: 12px 0 8px; } .row label { flex: 1; } .row small { display: block; color: var(--dim); font-size: 14px; }
.field { padding: 8px 0; } .field label { display: block; margin-bottom: 4px; }
input[type=text] { width: 100%; padding: 10px 12px; font: inherit; color: var(--text); background: var(--bg); border: 1px solid var(--line); border-radius: 6px; }
input[type=checkbox] { appearance: none; flex: none; width: 44px; height: 24px; margin: 0; border-radius: 12px; background: #4a5160; position: relative; cursor: pointer; }
input[type=checkbox]::after { content: ""; position: absolute; top: 3px; left: 3px; width: 18px; height: 18px; border-radius: 50%; background: #fff; }
input[type=checkbox]:checked { background: var(--accent); } input[type=checkbox]:checked::after { left: 23px; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
button, .button { display: inline-block; font: inherit; font-weight: 600; padding: 10px 18px; border-radius: 6px; border: 1px solid var(--line); background: transparent; color: var(--text); cursor: pointer; text-decoration: none; white-space: nowrap; }
.primary { background: var(--accent); border-color: var(--accent); color: #1b1406; } button:disabled { opacity: .5; cursor: default; }
.note { font-size: 14px; margin: 4px 0 0; } .note.bad, .bad { color: var(--bad); } .note.wait { color: var(--accent); } .good { color: var(--good); }
#bar { position: fixed; inset: auto 0 0 0; background: var(--card); border-top: 1px solid var(--line); }
#bar div { max-width: 680px; margin: 0 auto; padding: 12px 16px; display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.account { display: flex; gap: 8px; margin-bottom: 8px; }
.pair { display: flex; gap: 8px; margin-bottom: 8px; } .pair .short { flex: 0 0 130px; width: 130px; }
.item { border: 1px solid var(--line); border-radius: 8px; padding: 16px; margin: 12px 0; }
.item .top { display: flex; gap: 12px; align-items: center; margin-bottom: 12px; }
textarea { display: block; width: 100%; min-height: 76px; padding: 10px 12px; font: inherit; color: var(--text); background: var(--bg); border: 1px solid var(--line); border-radius: 6px; resize: vertical; }
input[type=number], select { padding: 8px 10px; font: inherit; color: var(--text); background: var(--bg); border: 1px solid var(--line); border-radius: 6px; } input[type=number] { width: 84px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 8px 0; } .small { padding: 4px 10px; font-size: 14px; font-weight: 500; } .right { margin-left: auto; }
.chat { background: var(--bg); border-left: 3px solid var(--accent); padding: 8px 12px; margin: 8px 0; font-size: 14px; overflow-wrap: anywhere; } .chat b { color: var(--accent); }
.line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 10px 0; border-top: 1px solid var(--line); } .version { margin-bottom: 14px; }
/* Side by side when there is room. The columns are in reading order, so a phone shows the same panels under each other. */
@media (min-width: 800px) {
  .wide main { max-width: none; padding: 20px 20px 90px; } .wide header { margin-bottom: 8px; }
  .wide #bar div { max-width: none; padding: 12px 20px; justify-content: flex-end; }
  .cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; align-items: start; }
  .cols section { margin-bottom: 12px; padding: 16px; }
  .cols .row { padding: 8px 0; } .item { padding: 12px; }
}
@media (min-width: 1200px) { .cols { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
/* Everything on one screen, with tighter spacing. A panel that gets too long scrolls by itself; in the two that grow most,
   only the list scrolls, so the title and the Add button stay in view. */
@media (min-width: 1600px) and (min-height: 700px) {
  .wide { font-size: 14px; line-height: 1.45; } .wide .dim, .cols .row small, .cols .chat, .cols .note { font-size: 13px; }
  .wide main { height: 100vh; padding: 12px 16px 70px; display: flex; flex-direction: column; }
  .wide header { margin-bottom: 0; } .wide h1 { font-size: 20px; } .cols h2 { font-size: 16px; } .wide p { margin-bottom: 8px; }
  .wide button, .wide .button { padding: 6px 12px; } .wide .small { padding: 2px 8px; font-size: 13px; } .wide #bar div { padding: 10px 16px; }
  .cols input[type=text], .cols input[type=number], .cols select { padding: 6px 10px; } .cols textarea { min-height: 52px; padding: 6px 10px; }
  .wide #settings { flex: 1; min-height: 0; display: flex; flex-direction: column; }
  .cols { flex: 1; min-height: 0; grid-template-columns: 4fr 4fr 6fr 5fr 5fr; grid-template-rows: minmax(0, 1fr); align-items: stretch; }
  .col { display: flex; flex-direction: column; gap: 12px; min-height: 0; }
  .cols section { margin: 0; padding: 12px 14px; display: flex; flex-direction: column; flex: 0 1 auto; min-height: 0; overflow: auto; scrollbar-width: thin; }
  .cols section.newer { flex: none; max-height: 60%; } .cols .note:empty { display: none; }
  .cols section > * { flex: none; } .cols section > button { align-self: flex-start; }
  .cols section > #timers, .cols section > #commands { flex: 0 1 auto; min-height: 0; overflow: auto; scrollbar-width: thin; margin-bottom: 8px; }
  .cols .row { padding: 5px 0; } .cols .field { padding: 4px 0; } .cols .line { padding: 6px 0; } .cols .chips { margin: 6px 0; } .cols .chat { margin: 6px 0; padding: 6px 10px; }
  .cols .item { padding: 10px; margin: 0 0 10px; } .cols .item .top { margin-bottom: 8px; } .cols .version { margin-bottom: 8px; } .cols #socialspreview { margin: 10px 0; }
  .cols .account, .cols .pair { margin-bottom: 6px; } .cols .pair .short { flex-basis: 100px; width: 100px; }
}
@media (max-width: 480px) { .pair { flex-wrap: wrap; } .pair .short { flex: 1 1 100%; } }
`;

// No id or class may start with "ad" or "ads": ad blockers hide such elements on every website (EasyList has "###adsection").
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
  <div class="cols">
  <div class="col">
  <section><h2>What the bot posts</h2><p class="dim">Games are still counted while something is off.</p><div id="switches"></div>
    <button type="button" id="louis">I also use LouisGameDev's bot</button><p class="dim">Turns off what that bot already answers: !rank, !kda and !help.</p></section>
  </div><div class="col">
  <section><h2>League accounts</h2><p class="dim">Written as Name#TAG, up to 5. The bot restarts to apply this, which takes about a minute.</p>
    <div id="accounts"></div><button type="button" id="addaccount">Add account</button><p class="note" data-note="accounts"></p></section>
  <section><h2>Deadlock account</h2><p class="dim">Your SteamID64 or steamcommunity.com/profiles link. Leave it empty to turn Deadlock off. The bot restarts to apply this.</p>
    <input type="text" id="steam" aria-label="Deadlock account" maxlength="100" autocomplete="off"><p class="note" data-note="steam"></p></section>
  <section><h2>Links</h2><p class="dim">What the bot answers to these commands. Leave one empty to turn it off.</p><div id="links"></div></section>
  </div><div class="col">
  <section class="newer" hidden><h2>My socials</h2><p class="dim">Enter each link once. !socials, your timed messages and your commands all use this list.</p>
    <div id="socials"></div><button type="button" id="addsocial">Add link</button><p class="note" data-note="socials"></p>
    <div class="chat" id="socialspreview" hidden></div>
    <div class="row" id="discordrow"><label for="discordall">Show all socials on !discord<small>When off, !discord shows only your Discord link</small></label><input type="checkbox" role="switch" id="discordall"></div></section>
  <section id="breaksection" hidden><h2>Ad breaks</h2><p class="dim">The bot tells your chat when ads start and when they're over.</p>
    <div class="row"><span id="breakstext"></span><span><a class="button primary" id="breaksconnect" href="/ads/connect">Connect ads</a><button type="button" id="breaksdisconnect">Disconnect</button></span></div>
    <p class="note" id="breaksnote" role="status"></p>
    <div id="breaksmessages"></div><p class="note" data-note="ads"></p></section>
  </div><div class="col newer" hidden>
  <section><h2>Timed messages</h2><p class="dim">The bot posts these in your chat on a timer. If another bot already posts the same thing, turn it off there so chat doesn't see it twice.</p>
    <div id="timers"></div><button type="button" id="addtimer">Add timed message</button><p class="note" data-note="timers"></p></section>
  </div><div class="col newer" hidden>
  <section><h2>Your commands</h2><p class="dim">Viewers type the command, the bot replies. Using the name of a built-in command, like !discord, replaces it.</p>
    <div id="commands"></div><button type="button" id="addcommand">Add command</button><p class="note" data-note="commands"></p></section>
  </div>
  </div>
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
  bad_socials: "Check your socials: each needs a name and a full link.",
  bad_timers: "Check your timed messages.",
  bad_commands: "Check your commands.",
  bad_ads: "Check your ad break messages.",
  not_saved: "The bot couldn't save this. Please tell Jay.",
};
const INFO = [["socials", "My socials"], ["rank", "Rank"], ["session", "Session"], ["lastgame", "Last game"]];
const EXAMPLE = { rank: "Gold IV 56 LP", session: "7W 1L", lastgame: "win as Ahri (7/2/9)" };
const ADS = [["start", "When ads start", "Posts as the ad break begins"], ["end", "When ads are over", "Posts when the ad break ends"]];
const ADS_TEXT = {
  off: "Twitch only shares your ad breaks if you allow it. The bot can see when ads run. It can't start, stop or change them.",
  waiting: "Waiting for Twitch to confirm",
  on: "Connected",
  lost: "Twitch stopped sharing your ad breaks. This can happen after a password change. Connect again to turn the messages back on.",
};
const ADS_NOTES = {
  failed: "Your ads weren't connected. Please try again.",
  other: "That was a different Twitch account. Use the one you're logged in with here.",
};
const SITES = [["tiktok.com", "TikTok"], ["discord.gg", "Discord"], ["discord.com", "Discord"], ["x.com", "X"], ["twitter.com", "Twitter"],
  ["youtube.com", "YouTube"], ["youtu.be", "YouTube"], ["instagram.com", "Instagram"], ["bsky.app", "Bluesky"], ["ko-fi.com", "Ko-fi"], ["patreon.com", "Patreon"]];
const WHO = [["everyone", "Everyone"], ["subs", "Subscribers, VIPs and mods"], ["mods", "Mods only"]];
let data = null, base = {}, baseRows = 0, timer = null, newer = false, nextId = 0;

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

// ---- Socials, timed messages and commands ----
const all = (selector, inside) => [...(inside || document).querySelectorAll(selector)];
const oneLine = (text) => text.split(/\\s+/).filter(Boolean).join(" ");
const removeButton = (row, name) => {
  const b = make("button", { type: "button", textContent: "Remove", onclick: () => { row.remove(); refresh(); } });
  b.setAttribute("aria-label", "Remove " + name);
  return b;
};
function numberBox(cls, value, min, max, label) {
  const box = make("input", { type: "number", className: cls, value, min, max });
  box.setAttribute("aria-label", label);
  return box;
}
function withScheme(url) {
  url = url.trim();
  return url && !/^[a-z]+:/i.test(url) ? "https://" + url : url.replace(/^http:/i, "https:");
}
function siteName(url) {
  try {
    const host = new URL(withScheme(url)).hostname;
    return (SITES.find(([h]) => host === h || host.endsWith("." + h)) || [])[1] || "";
  } catch { return ""; }
}

function addSocial(item) {
  const name = make("input", { type: "text", className: "short", value: item.name, maxLength: 20, placeholder: "TikTok", autocomplete: "off" });
  const url = make("input", { type: "text", className: "url", value: item.url, maxLength: 200, placeholder: "https://www.tiktok.com/@you", autocomplete: "off" });
  name.setAttribute("aria-label", "Name"); url.setAttribute("aria-label", "Link");
  url.oninput = () => { if (!name.value.trim()) name.value = siteName(url.value); };
  const row = make("div", { className: "pair" }, name, url);
  row.append(removeButton(row, "this link"));
  $("socials").append(row);
  return url;
}
const readSocials = () => all("#socials .pair")
  .map((r) => ({ name: oneLine(r.querySelector(".short").value), url: withScheme(r.querySelector(".url").value) }))
  .filter((s) => s.name || s.url);
const socialsLine = () => readSocials().map((s) => s.name + ": " + s.url).join(" \u00b7 ");
const LENGTH = /\\{length\\}/gi; // only in ad break messages
function inChat(text, ad) {
  if (ad) text = text.replace(LENGTH, "90 seconds");
  return oneLine(text).replace(/\\{([a-z]+)\\}/gi, (whole, word) => {
    word = word.toLowerCase();
    return word === "socials" ? socialsLine() || "(your socials)" : EXAMPLE[word] || whole;
  });
}

// A message box with the live info buttons and a preview.
function messageBox(value, label, ad) {
  const area = make("textarea", { value, maxLength: 450 });
  area.setAttribute("aria-label", label);
  const chips = make("div", { className: "chips" }, make("span", { className: "dim", textContent: "Insert:" }));
  for (const [word, title] of ad ? [["length", "Ad length"], ...INFO] : INFO) {
    chips.append(make("button", { type: "button", className: "small", textContent: title, onclick: () => {
      area.setRangeText("{" + word + "}", area.selectionStart, area.selectionEnd, "end"); area.focus(); refresh();
    } }));
  }
  return make("div", { className: ad ? "version break" : "version" }, area, chips, make("div", { className: "chat", hidden: true }));
}
function previews() {
  for (const box of all(".version")) {
    const text = box.querySelector("textarea").value.trim(), chat = box.querySelector(".chat"), shown = inChat(text, box.classList.contains("break"));
    chat.hidden = !text;
    const live = /\\{(rank|session|lastgame)\\}/i.test(text);
    chat.replaceChildren(make("b", { textContent: "DeadLeagueBot: " }), shown);
    if (live) chat.append(make("div", { className: "dim", textContent: "Rank, session and last game are examples here. Chat gets the real ones." }));
    if (shown.length > 450) chat.append(make("div", { className: "bad", textContent: "Too long for one chat message: " + shown.length + " of 450 characters." }));
  }
  const line = socialsLine();
  $("socialspreview").hidden = !line;
  $("socialspreview").replaceChildren(make("b", { textContent: "!socials: " }), line);
}

function addTimer(t) {
  const id = "t" + nextId++;
  const on = make("input", { type: "checkbox", className: "on", checked: t.on });
  on.setAttribute("role", "switch"); on.setAttribute("aria-label", "On");
  const name = make("input", { type: "text", className: "name", value: t.name, maxLength: 30, placeholder: "Name, only you see it", autocomplete: "off" });
  name.setAttribute("aria-label", "Name");
  const versions = make("div", { className: "versions" });
  const more = make("button", { type: "button", className: "small", textContent: "Add another version" });
  const count = () => { more.hidden = all(".version", versions).length >= 3; };
  const addVersion = (text) => {
    const first = !versions.children.length, box = messageBox(text, "Message");
    if (!first) {
      const b = make("button", { type: "button", className: "small right", textContent: "Remove version", onclick: () => { box.remove(); count(); refresh(); } });
      box.querySelector(".chips").append(b);
    }
    versions.append(box); count();
    return box.querySelector("textarea");
  };
  (t.messages.length ? t.messages : [""]).forEach(addVersion);
  more.onclick = () => { addVersion("").focus(); refresh(); };
  const offline = make("input", { type: "checkbox", id: id + "off", className: "offon", checked: t.offline !== null });
  offline.setAttribute("role", "switch");
  const offlineLine = make("div", { className: "line" }, "Every", numberBox("offline", t.offline ?? 60, 15, 1440, "Minutes between posts while offline"), "minutes while offline");
  const showOffline = () => { offlineLine.hidden = !offline.checked; };
  offline.onchange = showOffline; showOffline();
  const item = make("div", { className: "item timer" });
  item.append(
    make("div", { className: "top" }, on, name, removeButton(item, "this timed message")),
    versions,
    make("div", { className: "chips" }, more, make("span", { className: "dim", textContent: "Up to 3. The bot posts them in turn." })),
    make("div", { className: "line" }, "Every", numberBox("every", t.every, 5, 240, "Minutes between posts while live"), "minutes while you're live"),
    make("div", { className: "row" }, make("label", { htmlFor: offline.id }, "Post while offline too", make("small", { textContent: "When off, it only posts during streams" })), offline),
    offlineLine,
    make("div", { className: "line" }, "Only if chat had at least", numberBox("lines", t.lines, 1, 100, "Chat messages needed"), "messages in the last 5 minutes"),
  );
  $("timers").append(item);
  return item;
}
const readTimers = () => all("#timers .timer").map((r) => ({
  name: oneLine(r.querySelector(".name").value),
  on: r.querySelector(".on").checked,
  messages: all("textarea", r).map((a) => oneLine(a.value)).filter(Boolean),
  every: Number(r.querySelector(".every").value),
  offline: r.querySelector(".offon").checked ? Number(r.querySelector(".offline").value) : null,
  lines: Number(r.querySelector(".lines").value),
}));

function addCommand(c) {
  const name = make("input", { type: "text", className: "name", value: c.name ? "!" + c.name : "", maxLength: 26, placeholder: "!command", autocomplete: "off" });
  name.setAttribute("aria-label", "Command");
  const who = make("select", { className: "who" }, ...WHO.map(([value, text]) => make("option", { value, textContent: text })));
  who.value = c.who; who.setAttribute("aria-label", "Who can use it");
  const item = make("div", { className: "item command" });
  item.append(
    make("div", { className: "top" }, name, removeButton(item, "this command")),
    messageBox(c.reply, "Reply"),
    make("div", { className: "line" }, "Who can use it", who),
    make("div", { className: "line" }, "Wait", numberBox("cooldown", c.cooldown, 5, 3600, "Seconds between uses"), "seconds before it works again"),
  );
  $("commands").append(item);
  return name;
}
const readCommands = () => all("#commands .command").map((r) => ({
  name: r.querySelector(".name").value.trim().replace(/^!/, "").toLowerCase(),
  reply: oneLine(r.querySelector("textarea").value),
  cooldown: Number(r.querySelector(".cooldown").value),
  who: r.querySelector(".who").value,
}));

function addAd([key, title, hint], value) {
  const on = make("input", { type: "checkbox", id: "breaks." + key, checked: value.on });
  on.setAttribute("role", "switch");
  $("breaksmessages").append(make("div", { className: "row" }, make("label", { htmlFor: on.id }, title, make("small", { textContent: hint })), on),
    messageBox(value.text, title, true));
}
const readAds = () => Object.fromEntries(ADS.map(([key], i) =>
  [key, { on: $("breaks." + key).checked, text: oneLine(all("#breaksmessages textarea")[i].value) }]));

// What is wrong with a list, in words, or "". The server and the bot check everything again.
const twice = (names) => names.find((n, i) => names.findIndex((m) => m.toLowerCase() === n.toLowerCase()) !== i);
const within = (n, min, max) => Number.isInteger(n) && n >= min && n <= max;
function badText(text, ad) {
  if (ad) text = text.replace(LENGTH, "150 seconds");
  if (!text) return "write a message.";
  if ("/.!".includes(text[0])) return "a message can't start with " + text[0];
  const words = [...text.matchAll(/\\{([a-z]+)\\}/gi)].map((m) => m[1]);
  const odd = words.find((w) => !INFO.some(([known]) => known === w.toLowerCase()));
  if (odd) return "{" + odd + "} isn't something the bot can fill in.";
  if (words.some((w) => w.toLowerCase() === "socials") && !readSocials().length) return "add a link under My socials first.";
  return inChat(text).length > 450 ? "the message is too long." : "";
}
const CHECKS = {
  socials(list) {
    for (const s of list) {
      if (!s.name) return "Give each link a name.";
      if (/^[/.!]|[{}]/.test(s.name)) return "Please pick another name for " + s.name + ".";
      let ok = false;
      try { ok = new URL(s.url).protocol === "https:" && new URL(s.url).hostname.includes(".") && !/[\\s{}]/.test(s.url); } catch {}
      if (!ok) return s.name + " needs a full link, like https://www.tiktok.com/@you";
    }
    if (twice(list.map((s) => s.name))) return "Two links have the same name.";
    if (list.filter((s) => siteName(s.url) === "Discord").length > 1) return "Use one Discord link.";
    if (!list.length && all("textarea").some((a) => /\\{socials\\}/i.test(a.value))) return "A message or command still uses My socials. Take it out there first.";
    return socialsLine().length > 400 ? "Together these are too long for one chat message. Shorten or remove a link." : "";
  },
  timers(list) {
    for (const t of list) {
      if (!t.name) return "Give each timed message a name.";
      const bad = t.messages.length ? t.messages.map(badText).find(Boolean) : badText("");
      if (bad) return t.name + ": " + bad;
      if (!within(t.every, 5, 240)) return t.name + ": use 5 to 240 minutes while live.";
      if (t.offline !== null && !within(t.offline, 15, 1440)) return t.name + ": use 15 to 1440 minutes while offline.";
      if (!within(t.lines, 1, 100)) return t.name + ": use 1 to 100 chat messages.";
    }
    return twice(list.map((t) => t.name)) ? "Two timed messages have the same name." : "";
  },
  commands(list) {
    for (const c of list) {
      if (!/^[a-z0-9_]{1,25}$/.test(c.name)) return "A command is one word: letters, numbers and _ only.";
      if (c.name === "dlb") return "!dlb is the bot's own settings command. Please pick another name.";
      const bad = badText(c.reply);
      if (bad) return "!" + c.name + ": " + bad;
      if (!within(c.cooldown, 5, 3600)) return "!" + c.name + ": use 5 to 3600 seconds.";
    }
    const same = twice(list.map((c) => c.name));
    return same ? "!" + same + " is there twice." : "";
  },
  ads(value) {
    for (const [key, title] of ADS) {
      const bad = badText(value[key].text, true);
      if (bad) return title + ": " + bad;
    }
    return "";
  },
};

// The form as {field: value}, in the shape the server takes.
function readForm() {
  const out = {};
  for (const [name] of SWITCHES) out["switch." + name] = $("switch." + name).checked;
  for (const [name] of LINKS) out["link." + name] = $("link." + name).value.trim() || null;
  out.accounts = [...document.querySelectorAll(".account input")].map((i) => i.value.trim()).filter(Boolean);
  out.steam = $("steam").value.trim() || null;
  if (newer) {
    delete out["link.discord"]; // it is part of My socials
    Object.assign(out, { socials: readSocials(), discordall: $("discordall").checked, timers: readTimers(), commands: readCommands() });
  }
  if (data.settings.ads) out.ads = readAds();
  return out;
}
function changes() {
  const form = readForm(), out = {};
  for (const key of Object.keys(form)) if (JSON.stringify(form[key]) !== JSON.stringify(base[key])) out[key] = form[key];
  return out;
}
// An empty new row is nothing to save yet, but a reload must not take it away either.
const countRows = () => all(".account, .pair, .timer, .command, .version").length;
const editing = () => Object.keys(changes()).length > 0 || countRows() !== baseRows;
function refresh() {
  $("save").disabled = !Object.keys(changes()).length;
  $("addaccount").disabled = document.querySelectorAll(".account").length >= 5;
  $("addsocial").disabled = all("#socials .pair").length >= 8;
  $("addtimer").disabled = all("#timers .timer").length >= 5;
  $("addcommand").disabled = all("#commands .command").length >= 20;
  previews();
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
  newer = Array.isArray(s.socials);
  for (const el of all(".newer")) el.hidden = !newer;
  $("link.discord").closest(".field").hidden = newer;
  if (newer) {
    for (const id of ["socials", "timers", "commands"]) $(id).replaceChildren();
    value("socials", s.socials).forEach(addSocial);
    $("discordall").checked = value("discordall", s.discordall);
    value("timers", s.timers).forEach(addTimer);
    value("commands", s.commands).forEach(addCommand);
  }
  $("breaksmessages").replaceChildren();
  if (s.ads) for (const part of ADS) addAd(part, value("ads", s.ads)[part[0]]);
  base = readForm(); baseRows = countRows();
}
let adsTimer = null;
function showAds() {
  show("breaksection", Boolean(data.settings.ads));
  $("breakstext").textContent = ADS_TEXT[data.ads];
  show("breaksconnect", data.ads === "off" || data.ads === "lost"); show("breaksdisconnect", data.ads !== "off");
  show("breaksmessages", data.ads !== "off");
  const word = new URLSearchParams(location.search).get("ads");
  if (word && data.settings.ads) {
    $("breaksnote").textContent = ADS_NOTES[word] || ""; $("breaksnote").className = "note bad";
    history.replaceState(null, "", "/");
    $("breaksection").scrollIntoView();
  }
  clearTimeout(adsTimer);
  if (data.ads === "waiting") adsTimer = setTimeout(load, 3000);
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
  const keep = data && editing();
  data = fresh;
  show("signedout", false); show("logout", true);
  show("notinbot", !data.inBot); show("settings", data.inBot); show("bar", data.inBot);
  document.body.classList.toggle("wide", data.inBot);
  if (!data.inBot) { $("who").textContent = data.login; return; }
  $("channel").textContent = data.login;
  if (!keep) fill();
  status(); showAds(); refresh();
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
      show("signedout", true); document.body.classList.remove("wide");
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
  const wrong = {};
  for (const [field, check] of Object.entries(CHECKS)) {
    const text = todo[field] ? check(todo[field]) : "";
    if (text) wrong[field] = text;
  }
  if (Object.keys(wrong).length) { notes(wrong, "bad"); say("Not saved. See above.", "bad"); refresh(); return; }
  say("Saving");
  try {
    const res = await call("/api/save", { changes: todo });
    if (res.status === 200) { base = readForm(); baseRows = countRows(); render(res.body); return; }
    if (res.body.error === "invalid") { notes(mapValues(res.body.errors, reason), "bad"); say("Not saved. See above.", "bad"); }
    else if (res.status === 429) say("Not saved. Please wait a minute between changes.", "bad");
    else if (res.status === 401) say("Not saved. Please reload the page and log in again.", "bad");
    else say("Not saved. Please try again.", "bad");
  } catch { say("Not saved. Check your connection and try again.", "bad"); }
  refresh();
};
$("breaksconnect").onclick = (e) => {
  if (!Object.keys(changes()).length) return;
  e.preventDefault(); // leaving the page would lose them
  $("breaksnote").textContent = "You have unsaved changes. Save them first, then connect."; $("breaksnote").className = "note bad";
};
$("breaksdisconnect").onclick = async () => {
  try {
    const res = await call("/api/ads/disconnect", {});
    if (res.status !== 200) throw new Error();
    $("breaksnote").textContent = ""; render(res.body);
  } catch { $("breaksnote").textContent = "That didn't work. Please try again."; $("breaksnote").className = "note bad"; }
};
$("louis").onclick = () => { for (const name of LOUIS) $("switch." + name).checked = false; refresh(); };
$("logout").onclick = async () => { await call("/api/logout", {}).catch(() => {}); location.href = "/"; };
$("addaccount").onclick = () => { addAccount("").focus(); refresh(); };
$("addsocial").onclick = () => { addSocial({ name: "", url: "" }).focus(); refresh(); };
$("addtimer").onclick = () => {
  const first = !all("#timers .timer").length && readSocials().length;
  addTimer({ name: first ? "Socials" : "", on: true, messages: [first ? "Enjoying the stream? Follow me everywhere: {socials}" : ""],
    every: 10, offline: null, lines: 10 }).querySelector(first ? "textarea" : ".name").focus();
  refresh();
};
$("addcommand").onclick = () => { addCommand({ name: "", reply: "", cooldown: 10, who: "everyone" }).focus(); refresh(); };
$("settings").addEventListener("input", refresh);
$("settings").addEventListener("submit", (e) => { e.preventDefault(); if (!$("save").disabled) $("save").click(); });
load();
`;

export const page = (nonce) => `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DeadLeagueBot settings</title><style nonce="${nonce}">${STYLE}</style></head>
<body>${BODY}<script nonce="${nonce}">${SCRIPT}</script></body></html>`;
