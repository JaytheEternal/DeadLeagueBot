// What a setting may look like. The bot checks everything again before it saves; these checks give a quick answer.
export const LINK_HOSTS = {
  opgg: ["op.gg"],
  deeplol: ["deeplol.gg"],
  discord: ["discord.gg", "discord.com"],
};
export const SWITCHES = ["lolrecaps", "lolrank", "lolkda", "lolstats", "dlrecaps", "dlstats", "session", "greetings", "help"];
export const RESTART_FIELDS = ["accounts", "steam"]; // the bot restarts to apply these
// Name (3 to 16 characters, single spaces allowed inside) # tag.
const RIOT_ID = /^(?=[^#]{3,16}#)[^#\s]+(?: [^#\s]+)*#[A-Za-z0-9]{2,5}$/;
export const WHO = ["everyone", "subs", "mods"];
const INFO = ["socials", "rank", "session", "lastgame"]; // what {word} in a message may be
const LOGIN = /^[a-z0-9_]{1,25}$/;

export const isLogin = (v) => typeof v === "string" && LOGIN.test(v);

function linkOk(name, url) {
  if (typeof url !== "string" || !url.startsWith("https://") || url.length > 200 || /\s/.test(url)) return false;
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return false;
  }
  if (parsed.username || parsed.password) return false;
  const host = parsed.hostname.toLowerCase();
  return LINK_HOSTS[name].some((h) => host === h || host.endsWith("." + h));
}

// ---- Socials, timed messages and commands: the same limits as custom_chat.py in the bot -------------------------

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const whole = (v, min, max) => Number.isInteger(v) && v >= min && v <= max;
// One line without control characters, or "" when it is empty, too long or not text.
function line(v, max) {
  if (typeof v !== "string") return "";
  const text = v.replace(/[\u0000-\u0020\u007f]+/g, " ").trim();
  return [...text].length <= max ? text : "";
}
const unique = (names) => new Set(names.map((n) => n.toLowerCase())).size === names.length;

// Twitch reads "/" and "." at the start as its own commands, and "!" could set off another bot.
function messageOk(v) {
  const text = line(v, 450);
  if (!text || /^[/.!]/.test(text)) return false;
  return [...text.matchAll(/\{([A-Za-z]+)\}/g)].every((m) => INFO.includes(m[1].toLowerCase()));
}
function socialLinkOk(url) {
  if (typeof url !== "string" || !url.startsWith("https://") || url.length > 200 || /[\s{}\u0000-\u0020\u007f]/.test(url)) return false;
  try {
    const parsed = new URL(url);
    return !parsed.username && !parsed.password && parsed.hostname.includes(".");
  } catch {
    return false;
  }
}
// Ad break messages may also say how long the break is; "150 seconds" is the longest text {length} becomes.
function adsOk(v) {
  if (!isObject(v) || Object.keys(v).sort().join() !== "end,start") return false;
  return [v.start, v.end].every((m) => isObject(m) && Object.keys(m).sort().join() === "on,text" && typeof m.on === "boolean" &&
    typeof m.text === "string" && messageOk(m.text.replace(/\{length\}/gi, "150 seconds")));
}
const isDiscord = (url) => LINK_HOSTS.discord.some((h) => new URL(url).hostname === h || new URL(url).hostname.endsWith("." + h));

function socialsOk(v) {
  if (!Array.isArray(v) || v.length > 8) return false;
  if (!v.every((s) => isObject(s) && line(s.name, 20) && !/^[/.!]|[{}]/.test(line(s.name, 20)) && socialLinkOk(s.url))) return false;
  if (!unique(v.map((s) => line(s.name, 20))) || v.filter((s) => isDiscord(s.url)).length > 1) return false;
  return [...v.map((s) => line(s.name, 20) + ": " + s.url).join(" · ")].length <= 400;
}
function timersOk(v) {
  if (!Array.isArray(v) || v.length > 5) return false;
  return v.every((t) => isObject(t) && line(t.name, 30) && typeof t.on === "boolean" &&
    Array.isArray(t.messages) && whole(t.messages.length, 1, 3) && t.messages.every(messageOk) &&
    whole(t.every, 5, 240) && (t.offline === null || whole(t.offline, 15, 1440)) && whole(t.lines, 1, 100)) &&
    unique(v.map((t) => line(t.name, 30)));
}
function commandsOk(v) {
  if (!Array.isArray(v) || v.length > 20) return false;
  return v.every((c) => isObject(c) && typeof c.name === "string" && /^[a-z0-9_]{1,25}$/.test(c.name) && c.name !== "dlb" &&
    messageOk(c.reply) && whole(c.cooldown, 5, 3600) && WHO.includes(c.who)) && unique(v.map((c) => c.name));
}

// null when the value is fine, else a short reason code.
export function checkEdit(field, value) {
  if (typeof field !== "string") return "unknown_field";
  if (field === "accounts") {
    if (!Array.isArray(value) || value.length < 1 || value.length > 5) return "bad_accounts";
    if (!value.every((v) => typeof v === "string" && RIOT_ID.test(v))) return "bad_accounts";
    return new Set(value.map((v) => v.toLowerCase())).size === value.length ? null : "bad_accounts";
  }
  if (field === "steam") {
    if (value === null) return null;
    return typeof value === "string" && value.trim() && value.length <= 100 ? null : "bad_steam";
  }
  if (field === "socials") return socialsOk(value) ? null : "bad_socials";
  if (field === "discordall") return typeof value === "boolean" ? null : "bad_switch";
  if (field === "timers") return timersOk(value) ? null : "bad_timers";
  if (field === "commands") return commandsOk(value) ? null : "bad_commands";
  if (field === "ads") return adsOk(value) ? null : "bad_ads";
  const [kind, name, extra] = field.split(".");
  if (extra !== undefined) return "unknown_field";
  if (kind === "link" && Object.hasOwn(LINK_HOSTS, name)) {
    return value === null || linkOk(name, value) ? null : "bad_link";
  }
  if (kind === "switch" && SWITCHES.includes(name)) return typeof value === "boolean" ? null : "bad_switch";
  return "unknown_field";
}

// Keep only the known parts of what the bot reports, so nothing else is ever stored.
export function cleanSettings(raw) {
  const src = raw && typeof raw === "object" ? raw : {};
  const text = (v, max) => (typeof v === "string" && v && v.length <= max ? v : null);
  const links = {};
  for (const name of Object.keys(LINK_HOSTS)) links[name] = text(src.links?.[name], 200);
  const switches = {};
  for (const name of SWITCHES) switches[name] = src.switches?.[name] !== false;
  const accounts = Array.isArray(src.accounts) ? src.accounts.filter((a) => text(a, 40)).slice(0, 5) : [];
  const settings = { accounts, links, steam: text(src.steam, 40), switches };
  // A bot older than v1.3 doesn't report these. Then the page leaves their sections out.
  if (!Array.isArray(src.socials)) return settings;
  const items = (v, max) => (Array.isArray(v) ? v.filter(isObject).slice(0, max) : []);
  const number = (v, other) => (Number.isInteger(v) ? v : other);
  settings.socials = items(src.socials, 9).map((s) => ({ name: text(s.name, 20) || "", url: text(s.url, 200) || "" }));
  settings.discordall = src.discordall === true;
  settings.timers = items(src.timers, 5).map((t) => ({
    name: text(t.name, 30) || "",
    on: t.on === true,
    messages: (Array.isArray(t.messages) ? t.messages : []).map((m) => text(m, 1000) || "").slice(0, 3),
    every: number(t.every, 10),
    offline: number(t.offline, null),
    lines: number(t.lines, 10),
  }));
  settings.commands = items(src.commands, 20).map((c) => ({
    name: text(c.name, 25) || "",
    reply: text(c.reply, 1000) || "",
    cooldown: number(c.cooldown, 10),
    who: WHO.includes(c.who) ? c.who : "mods",
  }));
  // Bots before v1.4 don't report this one.
  if (isObject(src.ads)) {
    const message = (m) => ({ on: m?.on === true, text: text(m?.text, 1000) || "" });
    settings.ads = { start: message(src.ads.start), end: message(src.ads.end) };
  }
  return settings;
}
