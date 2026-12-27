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
  return { accounts, links, steam: text(src.steam, 40), switches };
}
