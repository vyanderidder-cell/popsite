// Devanture : ouvre une page de paiement Stripe pour passer Pro (abonnement mensuel, essai offert une fois).
import { admin, stripe, env, currentUser, siteUrl, send, paymentsReady } from './_lib.js';

export default async function handler(req, res) {
  if (req.method !== 'POST') return send(res, 405, { ok: false });
  if (!paymentsReady()) return send(res, 503, { ok: false, error: 'paiement non configuré' });
  try {
    const user = await currentUser(req);
    if (!user) return send(res, 401, { ok: false, error: 'connexion requise' });
    const db = admin(), st = stripe();
    const { data: p, error } = await db.from('profiles').select('*').eq('id', user.id).single();
    if (error || !p) return send(res, 404, { ok: false, error: 'profil introuvable' });
    if (p.plan === 'pro' && ['active', 'trialing', 'past_due'].includes(p.sub_status)) return send(res, 409, { ok: false, error: 'déjà Pro' });

    let customer = p.stripe_customer_id;
    if (!customer) {
      const c = await st.customers.create({ email: user.email, name: p.prenom || undefined, metadata: { user_id: user.id } });
      customer = c.id;
      await db.from('profiles').update({ stripe_customer_id: customer }).eq('id', user.id);
    }

    const site = siteUrl(req);
    const session = await st.checkout.sessions.create({
      mode: 'subscription',
      customer,
      client_reference_id: user.id,
      line_items: [{ price: env('STRIPE_PRICE_ID'), quantity: 1 }],
      subscription_data: { metadata: { user_id: user.id }, ...(p.trial_used ? {} : { trial_period_days: 7 }) },
      allow_promotion_codes: true,
      locale: 'fr',
      success_url: `${site}/?paiement=ok#compte`,
      cancel_url: `${site}/?paiement=annule#tarifs`
    });
    return send(res, 200, { ok: true, url: session.url });
  } catch (e) {
    console.error('checkout', e && e.message);
    return send(res, 500, { ok: false, error: 'le paiement n\'a pas pu démarrer' });
  }
}
