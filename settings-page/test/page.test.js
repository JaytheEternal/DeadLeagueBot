// Runs the real page in a hidden Edge or Chrome, with made-up answers from the server. Skipped if neither is installed.
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { page } from "../src/page.js";

const BROWSER = [
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "/opt/pw-browsers/chromium", "/usr/bin/google-chrome", "/usr/bin/chromium",
].find(existsSync);

// These run inside the page: before its own script, and after it.
function server() {
  window.me = { login: "examplestreamer", inBot: true, seenSecondsAgo: 1, pending: {}, refused: {}, ads: "off",
    settings: { accounts: ["One#NA1"], links: {}, steam: null, switches: {}, socials: [], discordall: false, commands: [],
      timers: [{ name: "Old", on: true, messages: ["hello"], every: 10, offline: null, lines: 10 }],
      ads: { start: { on: true, text: "Ads" }, end: { on: true, text: "Back" } } } };
  window.asked = 0;
  window.fetch = async (path, init) => {
    asked++;
    if (path === "/api/save") Object.assign(me.pending, JSON.parse(init.body).changes);
    return new Response(JSON.stringify(me));
  };
}
async function steps() {
  const out = {}, wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const count = (what) => document.querySelectorAll(what).length;
  const more = () => [...document.querySelectorAll("#timers button")].find((b) => b.textContent === "Add another version");
  try {
    await wait(50);
    me.settings.steam = "76561190000000000"; await load();
    out.untouched = $("steam").value; // nothing was touched yet, so a reload shows what the bot has now
    for (const [name, button, rows] of [["link", () => $("addsocial"), "#socials .pair"], ["account", () => $("addaccount"), ".account"],
      ["timer", () => $("addtimer"), ".timer"], ["command", () => $("addcommand"), ".command"], ["version", more, "#timers .version"]]) {
      const before = count(rows);
      button().click();
      const clicked = count(rows) - before;
      await load();
      out[name] = [clicked, count(rows) - before];
      fill(); refresh();
    }

    // The page asks again by itself every 3 seconds while Twitch confirms the ads
    me.ads = "waiting"; await load();
    $("addsocial").click();
    let from = asked; await wait(7000);
    out.adsWaiting = { reloads: asked - from, rows: count("#socials .pair") };
    me.ads = "on"; await wait(3500); fill(); refresh();
    // Ad blockers hide elements with names like "adsection" on every website
    out.names = [...new Set([...document.querySelectorAll("[id], [class]")].flatMap((el) => [el.id, ...el.classList]))].filter(Boolean);
    out.breaks = [...document.querySelectorAll("section")].filter((s) => s.offsetHeight && s.querySelector("h2").textContent === "Ad breaks").length;

    // and every 10 seconds after a save, until the bot has it
    $("switch.help").click(); await $("save").onclick();
    $("addsocial").click();
    from = asked; await wait(11000);
    out.afterSave = { reloads: asked - from, rows: count("#socials .pair") };

    // An empty row is nothing to save, and taking it away again lets the page follow the bot as before
    out.nothingToSave = $("save").disabled;
    document.querySelector("#socials .pair button")?.click();
    me.pending = {}; me.settings.socials = [{ name: "TikTok", url: "https://www.tiktok.com/@x" }]; await load();
    out.follows = readSocials();

    // Saving the row that was added shows what was saved, and the page follows the bot again
    $("addsocial").click();
    document.querySelectorAll("#socials .url")[1].value = "https://x.com/x"; document.querySelectorAll("#socials .short")[1].value = "X";
    await $("save").onclick();
    out.saved = me.pending.socials?.map((s) => s.name);
    me.settings.socials = []; me.pending = {}; await load();
    out.followsAfterSave = count("#socials .pair");
  } catch (e) { out.error = String(e.stack || e); }
  document.body.replaceChildren(make("pre", { id: "result", textContent: btoa(JSON.stringify(out)) }));
}

test("a row you just added stays while the page reloads by itself", { skip: !BROWSER && "no browser" }, () => {
  const dir = mkdtempSync(join(tmpdir(), "dlb-page-"));
  try {
    const file = join(dir, "page.html");
    writeFileSync(file, page("n")
      .replace('<script nonce="n">', () => `<script>(${server})()</script><script nonce="n">`)
      .replace("</body>", () => `<script>(${steps})()</script></body>`));
    const html = execFileSync(BROWSER, ["--headless", "--disable-gpu", "--no-sandbox", "--no-first-run", "--user-data-dir=" + join(dir, "profile"),
      "--virtual-time-budget=60000", "--dump-dom", pathToFileURL(file).href], { encoding: "utf8", timeout: 60000, stdio: ["ignore", "pipe", "ignore"] });
    const out = JSON.parse(Buffer.from(/<pre id="result">([^<]+)</.exec(html)[1], "base64"));
    assert.equal(out.error, undefined);
    assert.equal(out.untouched, "76561190000000000");
    for (const name of ["link", "account", "timer", "command", "version"]) assert.deepEqual(out[name], [1, 1], name);
    assert.ok(out.adsWaiting.reloads >= 2 && out.afterSave.reloads >= 1, "the page did reload: " + JSON.stringify(out));
    assert.equal(out.breaks, 1, "the Ad breaks section shows");
    assert.ok(out.names.length > 30);
    assert.deepEqual(out.names.filter((n) => /^ads?(?!d)/i.test(n)), [], "names an ad blocker may hide");
    assert.equal(out.adsWaiting.rows, 1);
    assert.equal(out.afterSave.rows, 1);
    assert.equal(out.nothingToSave, true);
    assert.deepEqual(out.follows, [{ name: "TikTok", url: "https://www.tiktok.com/@x" }]);
    assert.deepEqual(out.saved, ["TikTok", "X"]);
    assert.equal(out.followsAfterSave, 0);
  } finally { rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); }
});
