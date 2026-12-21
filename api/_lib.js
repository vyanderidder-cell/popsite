// Devanture : outils communs des fonctions serveur (le « _ » empêche Vercel d'en faire une route).
import { createClient } from '@supabase/supabase-js';
import Stripe from 'stripe';

export const env = k => (process.env[k] || '').trim();

let _admin = null;
export function admin() {
  if (!_admin) {
    if (!env('SUPABASE_URL') || !env('SUPABASE_SERVICE_ROLE_KEY')) throw new Error('Supabase non configuré');
    _admin = createClient(env('SUPABASE_URL'), env('SUPABASE_SERVICE_ROLE_KEY'), { auth: { persistSession: false, autoRefreshToken: false } });
  }
  return _admin;
}

let _stripe = null;
export function stripe() {
  if (!_stripe) {
    if (!env('STRIPE_SECRET_KEY')) throw new Error('Stripe non configuré');
    _stripe = new Stripe(env('STRIPE_SECRET_KEY'));
  }
  return _stripe;
}

export const paymentsReady = () => !!(env('STRIPE_SECRET_KEY') && env('STRIPE_PRICE_ID'));

// adresse publique du site (pour les retours de Stripe)
export function siteUrl(req) {
  const s = env('SITE_URL');
  if (s) return s.replace(/\/+$/, '');
  const host = req.headers['x-forwarded-host'] || req.headers.host;
  const proto = req.headers['x-forwarded-proto'] || 'https';
  return `${proto}://${host}`;
}

// utilisateur connecté, d'après le jeton Supabase envoyé dans « Authorization: Bearer … »
export async function currentUser(req) {
  const h = String(req.headers.authorization || '');
  const token = h.startsWith('Bearer ') ? h.slice(7) : '';
  if (!token) return null;
  const { data, error } = await admin().auth.getUser(token);
  if (error || !data || !data.user) return null;
  return data.user;
}

export function send(res, status, body) {
  res.setHeader('Cache-Control', 'no-store');
  res.status(status).json(body);
}

export async function rawBody(req) {
  const chunks = [];
  for await (const c of req) chunks.push(typeof c === 'string' ? Buffer.from(c) : c);
  return Buffer.concat(chunks);
}

export async function jsonBody(req) {
  let b = req.body;
  if (typeof b === 'string') { try { b = JSON.parse(b); } catch (e) { b = {}; } }
  return b || {};
}

export const isEmail = s => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s);
