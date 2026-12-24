// POST /api/signup — every email signup on kjontheair.com goes straight into Kit.
// Needs one Netlify environment variable (never in this repo): KIT_API_KEY
// If Kit can't be reached, the page saves the signup in Netlify Forms ("signup-backup") instead.
export const config = { path: "/api/signup" };

// Kit tag numbers. Each signup page sends its list name; the tags are decided here.
const TAG = {
  community: 25836985,   // Purrcon Community
  catLife: 25836836,     // KJ's Krew:Cat Life & The SuPURR Society
  vibes: 25836751,       // KJ's Krew:Positive Vibes for Your Life
  newsletter: 27819822,  // Site: Pawsitive Vibes signup
  grayson: 25836837,     // KJ's Krew:Send me Grayson Foundation updates (Grayson news only)
  keynote: 25836749,     // wellbeingfest
  workplace: 27819823,   // Site: Interest - Workplace well-being
  partner: 27819824,     // Site: Interest - Partnerships
  renewal: 27819826,     // Site: PurrCon 2027 renewal form
};
const LISTS = {
  community: [TAG.community, TAG.catLife],
  guide: [TAG.community, TAG.catLife, TAG.keynote],
  newsletter: [TAG.newsletter, TAG.vibes],
  grayson: [TAG.grayson],
  renewal: [TAG.renewal],
};
const INTERESTS = { workplace: TAG.workplace, partner: TAG.partner };

const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
const clean = (v, max) => String(v ?? "").replace(/[\u0000-\u001f<>]/g, "").trim().slice(0, max);

export default async (req) => {
  if (req.method !== "POST") return json({ ok: false, reason: "method" }, 405);
  let b;
  try { b = await req.json(); } catch { return json({ ok: false, reason: "bad-form" }, 400); }
  if (!b || typeof b !== "object") return json({ ok: false, reason: "bad-form" }, 400);
  if (b.website) return json({ ok: true }); // honeypot for bots

  const email = clean(b.email, 254).toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return json({ ok: false, reason: "email" }, 400);
  if (!Object.hasOwn(LISTS, b.list)) return json({ ok: false, reason: "list" }, 400);

  const key = process.env.KIT_API_KEY;
  if (!key) { console.error("signup: KIT_API_KEY is not set in Netlify"); return json({ ok: false, reason: "setup" }, 503); }

  const kit = async (path, body, tries = 3) => {
    const r = await fetch("https://api.kit.com/v4" + path, {
      method: "POST",
      headers: { "X-Kit-Api-Key": key, "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(5000),
    });
    if (r.status === 429 && tries > 1) { // Kit is busy: wait a moment and try again
      await new Promise((done) => setTimeout(done, 1500));
      return kit(path, body, tries - 1);
    }
    if (!r.ok) throw new Error(`Kit ${r.status} on ${path}`);
    return r.json();
  };

  const picked = (Array.isArray(b.interests) ? b.interests : []).filter((i) => Object.hasOwn(INTERESTS, i)).map((i) => INTERESTS[i]);
  const tags = [...new Set([...LISTS[b.list], ...picked])];
  try {
    const body = { email_address: email };
    const first = clean(b.first, 60), last = clean(b.last, 60);
    if (first) body.first_name = first;
    if (last) body.fields = { last_name: last };
    const { subscriber } = await kit("/subscribers", body);
    await Promise.all(tags.map((id) => kit(`/tags/${id}/subscribers`, { email_address: email })));
    // Someone who unsubscribed before: Kit won't email them until KJ helps them back on, so use the backup.
    if (subscriber.state !== "active") return json({ ok: false, reason: "not-active" });
    return json({ ok: true });
  } catch (e) {
    console.error("signup:", e.message); // never logs the person's email
    return json({ ok: false, reason: "kit" }, 502);
  }
};
