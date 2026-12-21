// Devanture : ouvre l'espace client Stripe (changer de carte, voir les factures, résilier).
import { admin, stripe, currentUser, siteUrl, send, paymentsReady } from './_lib.js';

export default async function handler(req, res) {
  if (req.method !== 'POST') return send(res, 405, { ok: false });
  if (!paymentsReady()) return send(res, 503, { ok: false, error: 'paiement non configuré' });
  try {
    const user = await currentUser(req);
    if (!user) return send(res, 401, { ok: false, error: 'connexion requise' });
    const { data: p } = await admin().from('profiles').select('stripe_customer_id').eq('id', user.id).single();
    if (!p || !p.stripe_customer_id) return send(res, 404, { ok: false, error: 'aucun abonnement' });
    const s = await stripe().billingPortal.sessions.create({ customer: p.stripe_customer_id, return_url: `${siteUrl(req)}/#compte`, locale: 'fr' });
    return send(res, 200, { ok: true, url: s.url });
  } catch (e) {
    console.error('portal', e && e.message);
    return send(res, 500, { ok: false, error: 'l\'espace client n\'a pas pu s\'ouvrir' });
  }
}
