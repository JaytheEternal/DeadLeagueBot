// Look at the page on this PC with made-up data: node test/preview.js, then open http://localhost:8799
// The login button signs in as "examplestreamer"; a pretend bot confirms changes after a few seconds.
import { createServer } from "node:http";
import { createHash } from "node:crypto";
import worker from "../src/worker.js";
import { fakeEnv } from "./fake-env.js";

const SITE = "http://localhost:8799";
const env = { ...fakeEnv(), PUBLIC_URL: SITE };
const TOKEN = "a".repeat(64);
const settings = { accounts: ["Example Player#NA1"], links: { opgg: "https://op.gg/example" }, steam: null, switches: {},
  socials: [], discordall: false, timers: [], commands: [],
  ads: { start: { on: true, text: "Ads are running for {length}, back soon!" }, end: { on: true, text: "Ads are over, welcome back!" } } };
const callBot = async (results) => (await worker.fetch(new Request(SITE + "/bot/sync", {
  method: "POST", headers: { Authorization: "Bearer " + env.SYNC_KEY },
  body: JSON.stringify({ v: 1, channels: { examplestreamer: settings }, results }),
}), env)).json();
async function pretendBot() {
  const { edits } = await callBot([]);
  if (!edits.length) return;
  for (const e of edits) {
    const [kind, name] = e.field.split(".");
    if (kind === "link") settings.links[name] = e.value;
    else if (kind === "switch") settings.switches[name] = e.value;
    else settings[kind] = e.value;
  }
  await callBot(edits.map((e) => ({ ...e, ok: true })));
}
await callBot([]);
setInterval(pretendBot, 6000);

createServer(async (req, res) => {
  if (req.url === "/login") {
    env.db.prepare("INSERT OR REPLACE INTO sessions VALUES (?, 'examplestreamer', 9999999999)")
      .run(createHash("sha256").update(TOKEN).digest("hex"));
    res.writeHead(302, { Location: "/", "Set-Cookie": `__Host-dlb_session=${TOKEN}; Path=/; HttpOnly; Secure; SameSite=Lax` });
    return res.end();
  }
  if (req.url === "/ads/connect") { // a pretend yes from Twitch, confirmed after 2 seconds
    env.db.exec("INSERT OR REPLACE INTO ads VALUES ('examplestreamer', '1', '', 'waiting')");
    setTimeout(() => env.db.exec("UPDATE ads SET status = 'on'"), 2000);
    res.writeHead(302, { Location: "/?ads=connected" });
    return res.end();
  }
  const chunks = [];
  for await (const c of req) chunks.push(c);
  const answer = await worker.fetch(new Request(SITE + req.url, {
    method: req.method, headers: req.headers, body: chunks.length ? Buffer.concat(chunks) : undefined,
  }), env);
  res.writeHead(answer.status, Object.fromEntries(answer.headers));
  res.end(await answer.text());
}).listen(8799, "127.0.0.1", () => console.log("Open " + SITE));
