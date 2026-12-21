// Devanture : page Gestion. Inscrits, comptes et abonnés, réservé à qui a la clé ADMIN_KEY.
import { admin, env, send } from './_lib.js';

export default async function handler(req, res) {
  const key = req.headers['x-admin-key'] || (req.query && req.query.key) || '';
  if (!env('ADMIN_KEY') || key !== env('ADMIN_KEY')) return send(res, 401, { ok: false });
  try {
    const db = admin();
    const [s, p] = await Promise.all([
      db.from('signups').select('at, source, email, prenom, ville').order('at', { ascending: false }).limit(5000),
      db.from('profiles').select('created_at, email, prenom, ville, plan, sub_status').order('created_at', { ascending: false }).limit(5000)
    ]);
    if (s.error) throw s.error;
    if (p.error) throw p.error;
    const rows = [
      ...p.data.map(x => ({ at: x.created_at, source: ['active', 'trialing', 'past_due'].includes(x.sub_status) ? 'abonne' : 'compte', email: x.email, prenom: x.prenom, ville: x.ville })),
      ...s.data
    ].sort((a, b) => String(b.at).localeCompare(String(a.at)));
    return send(res, 200, { ok: true, rows });
  } catch (e) {
    console.error('inscrits', e && e.message);
    return send(res, 500, { ok: false });
  }
}
