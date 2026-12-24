// Runs the website's real signup code against Kit with KJ's own test address,
// checks the tags, then cleans up. Writes reports/site-signup-test.json. No emails sent.
import fs from "node:fs";
import handler from "./site_signup.mjs";
const KEY = process.env.KIT_API_KEY, EMAIL = "kjontheair+kittest2@gmail.com", out = {};
const api = async (m, p) => { const r = await fetch("https://api.kit.com/v4" + p, { method: m, headers: { "X-Kit-Api-Key": KEY, Accept: "application/json" } }); const t = await r.text(); return r.ok ? (t ? JSON.parse(t) : {}) : { error: r.status + " " + t.slice(0, 200) }; };
const find = async () => (await api("GET", `/subscribers?email_address=${encodeURIComponent(EMAIL)}&status=all`)).subscribers?.[0];
for (const [list, interests] of [["community", ["community", "workplace", "partner"]], ["guide", []], ["newsletter", []], ["grayson", []], ["renewal", []]]) {
  const res = await handler(new Request("https://x/api/signup", { method: "POST", body: JSON.stringify({ list, interests, first: "KJ", last: "Test", email: EMAIL }) }));
  await new Promise((r) => setTimeout(r, 3000));
  const s = await find();
  const tags = s ? (await api("GET", `/subscribers/${s.id}/tags?per_page=100`)).tags : [];
  out[list] = { http: res.status, reply: await res.json(), state: s?.state, name: s?.first_name, last: s?.fields?.last_name, tags: tags?.map((t) => t.name) };
  for (const t of tags || []) await api("DELETE", `/tags/${t.id}/subscribers/${s.id}`);
}
const s = await find();
if (s) out.cleanup = await api("POST", `/subscribers/${s.id}/unsubscribe`);
out.state_after_cleanup = (await find())?.state;
fs.writeFileSync("reports/site-signup-test.json", JSON.stringify(out, null, 2));
console.log(JSON.stringify(out, null, 2));
