// Devanture : enregistre une demande « Préviens-moi » dans la base privée (table signups, lisible par le serveur seulement).
import { admin, env, jsonBody, send, isEmail } from './_lib.js';

const seen = new Map();

export default async function handler(req, res) {
  // contrôle de santé réservé à l'admin : /api/inscription?key=...&test=1 enregistre une ligne « test »
  if (req.method === 'GET' && env('ADMIN_KEY') && req.query && req.query.key === env('ADMIN_KEY') && req.query.test) {
    const { error } = await admin().from('signups').insert({ source: 'test', email: 'test@devanture', prenom: 'Test' });
    return send(res, error ? 500 : 200, { ok: !error });
  }
  if (req.method !== 'POST') return send(res, 405, { ok: false });
  const b = await jsonBody(req);
  if (b.site) return send(res, 200, { ok: true }); // piège à robots
  const email = String(b.email || '').trim().toLowerCase().slice(0, 200);
  if (!isEmail(email)) return send(res, 400, { ok: false });
  // anti-rafale très simple (par instance)
  const ip = String(req.headers['x-forwarded-for'] || '').split(',')[0];
  const now = Date.now(), last = seen.get(ip) || 0;
  if (now - last < 3000) return send(res, 429, { ok: false });
  seen.set(ip, now);
  const source = ['inscription', 'pro'].includes(b.source) ? b.source : 'autre';
  try {
    const { error } = await admin().from('signups').insert({ source, email, prenom: String(b.prenom || '').slice(0, 80), ville: String(b.ville || '').slice(0, 80) });
    if (error) throw error;
    return send(res, 200, { ok: true });
  } catch (e) {
    console.error('signups', e && e.message);
    return send(res, 500, { ok: false });
  }
}
