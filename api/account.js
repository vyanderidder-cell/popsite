// Devanture : suppression définitive du compte (droit à l'effacement, RGPD). Résilie aussi l'abonnement Stripe.
import { admin, stripe, currentUser, send, paymentsReady } from './_lib.js';

export default async function handler(req, res) {
  if (req.method !== 'DELETE') return send(res, 405, { ok: false });
  try {
    const user = await currentUser(req);
    if (!user) return send(res, 401, { ok: false, error: 'connexion requise' });
    const db = admin();
    const { data: p } = await db.from('profiles').select('stripe_subscription_id, sub_status').eq('id', user.id).single();
    if (p && p.stripe_subscription_id && paymentsReady() && !['canceled', 'incomplete_expired'].includes(p.sub_status)) {
      try { await stripe().subscriptions.cancel(p.stripe_subscription_id); } catch (e) { console.warn('résiliation', e && e.message); }
    }
    const { error } = await db.auth.admin.deleteUser(user.id); // profil, commerces et compteurs partent en cascade
    if (error) throw error;
    return send(res, 200, { ok: true });
  } catch (e) {
    console.error('account', e && e.message);
    return send(res, 500, { ok: false, error: 'la suppression a échoué' });
  }
}
