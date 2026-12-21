// Devanture : Stripe prévient ici quand un abonnement démarre, change ou s'arrête. C'est la seule source de vérité de Pro.
import { admin, stripe, env, rawBody, send } from './_lib.js';

export const config = { api: { bodyParser: false } };

const unix = t => (t ? new Date(t * 1000).toISOString() : null);

async function syncSubscription(sub) {
  const db = admin();
  const customer = typeof sub.customer === 'string' ? sub.customer : sub.customer && sub.customer.id;
  let uid = sub.metadata && sub.metadata.user_id;
  if (!uid && customer) {
    const { data } = await db.from('profiles').select('id').eq('stripe_customer_id', customer).maybeSingle();
    uid = data && data.id;
  }
  if (!uid) { console.warn('webhook : abonnement sans utilisateur', sub.id); return; }
  const item = sub.items && sub.items.data && sub.items.data[0];
  const end = sub.current_period_end || (item && item.current_period_end) || null;
  const row = {
    plan: 'pro',
    sub_status: sub.status,
    pro_until: unix(sub.ended_at && sub.status === 'canceled' ? sub.ended_at : end),
    stripe_subscription_id: sub.id,
    stripe_customer_id: customer || null,
    trial_used: true
  };
  const { error } = await db.from('profiles').update(row).eq('id', uid);
  if (error) throw error;
}

export default async function handler(req, res) {
  if (req.method !== 'POST') return send(res, 405, { ok: false });
  let event;
  try {
    const buf = await rawBody(req);
    event = stripe().webhooks.constructEvent(buf, req.headers['stripe-signature'], env('STRIPE_WEBHOOK_SECRET'));
  } catch (e) {
    console.warn('webhook : signature refusée', e && e.message);
    return send(res, 400, { ok: false });
  }
  try {
    const db = admin();
    const { error: dup } = await db.from('stripe_events').insert({ id: event.id });
    if (dup && dup.code === '23505') return send(res, 200, { ok: true, deja: true }); // déjà traité
    if (dup) throw dup;

    const o = event.data.object;
    if (event.type === 'checkout.session.completed' && o.mode === 'subscription' && o.subscription) {
      const sub = await stripe().subscriptions.retrieve(typeof o.subscription === 'string' ? o.subscription : o.subscription.id);
      if (!sub.metadata || !sub.metadata.user_id) sub.metadata = { ...(sub.metadata || {}), user_id: o.client_reference_id };
      await syncSubscription(sub);
    } else if (['customer.subscription.created', 'customer.subscription.updated', 'customer.subscription.deleted', 'customer.subscription.paused', 'customer.subscription.resumed'].includes(event.type)) {
      await syncSubscription(o);
    }
    return send(res, 200, { ok: true });
  } catch (e) {
    console.error('webhook', event.type, e && e.message);
    // on oublie l'événement pour que Stripe le renvoie
    try { await admin().from('stripe_events').delete().eq('id', event.id); } catch (e2) { }
    return send(res, 500, { ok: false });
  }
}
