// Devanture : réglages publics dont le navigateur a besoin (aucun secret ici).
import { env, paymentsReady } from './_lib.js';

export default function handler(req, res) {
  res.setHeader('Cache-Control', 'public, max-age=300');
  res.status(200).json({
    supabaseUrl: env('SUPABASE_URL'),
    supabaseAnonKey: env('SUPABASE_ANON_KEY'),
    payments: paymentsReady(),
    price: env('PRO_PRICE_LABEL') || '14,99 €',
    trialDays: 7
  });
}
