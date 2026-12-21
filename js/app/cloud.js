/* Devanture : comptes et données en ligne (Supabase) + paiement (fonctions /api).
   Si le serveur n'est pas configuré (aperçu local), `ready` reste faux et l'appli garde tout sur l'appareil. */

export const C = {
  ready: false,      // Supabase joignable et configuré
  payments: false,   // Stripe configuré côté serveur
  trialDays: 7,
  user: null,        // utilisateur Supabase connecté
  profile: null,     // ligne de public.profiles
  usage: null,       // { month, scans, maq }
  recovery: false    // arrivé par un lien « mot de passe oublié »
};

let sb = null;
const listeners = [];
export const onChange = fn => listeners.push(fn);
const emit = why => listeners.forEach(fn => { try { fn(why); } catch (e) { console.error(e); } });

const month = () => new Date().toLocaleString('sv-SE', { timeZone: 'Europe/Paris' }).slice(0, 7);
const PRO_STATUS = ['active', 'trialing', 'past_due'];

export function isProProfile(p = C.profile) {
  if (!p || p.plan !== 'pro') return false;
  return PRO_STATUS.includes(p.sub_status) || (!!p.pro_until && new Date(p.pro_until) > new Date());
}

export async function init() {
  if (!/^https?:$/.test(location.protocol)) return C;
  let cfg;
  try { const r = await fetch('/api/config', { cache: 'no-store' }); if (!r.ok) return C; cfg = await r.json(); } catch (e) { return C; }
  if (!cfg || !cfg.supabaseUrl || !cfg.supabaseAnonKey) return C;
  const { createClient } = await import('../vendor/supabase.js');
  sb = createClient(cfg.supabaseUrl, cfg.supabaseAnonKey, { auth: { flowType: 'pkce', persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, storageKey: 'devanture-auth' } });
  C.ready = true; C.payments = !!cfg.payments; C.trialDays = cfg.trialDays || 7;
  sb.auth.onAuthStateChange((event, session) => {
    if (event === 'PASSWORD_RECOVERY') { C.recovery = true; }
    const u = session ? session.user : null;
    const changed = (u && u.id) !== (C.user && C.user.id);
    C.user = u;
    if (!u) { C.profile = null; C.usage = null; }
    if (changed || event === 'PASSWORD_RECOVERY') setTimeout(() => refresh().then(() => emit(event)), 0);
  });
  const { data } = await sb.auth.getSession();
  C.user = data.session ? data.session.user : null;
  if (C.user) await refresh();
  // nettoie ?code=… laissé par un lien de confirmation
  if (/[?&](code|error_description)=/.test(location.search)) history.replaceState(null, '', location.pathname + location.hash);
  return C;
}

export async function refresh() {
  if (!sb || !C.user) return;
  const [p, u] = await Promise.all([
    sb.from('profiles').select('*').eq('id', C.user.id).maybeSingle(),
    sb.from('usage').select('*').eq('user_id', C.user.id).eq('month', month()).maybeSingle()
  ]);
  if (!p.error) C.profile = p.data;
  C.usage = { month: month(), scans: (u.data && u.data.scans) || 0, maq: (u.data && u.data.maq) || 0 };
}

const frErr = e => {
  const m = String((e && e.message) || e || '');
  if (/Invalid login credentials/i.test(m)) return 'E-mail ou mot de passe incorrect.';
  if (/Email not confirmed/i.test(m)) return 'Confirme d\'abord ton e-mail : clique le lien reçu dans ta boîte.';
  if (/already registered|already been registered/i.test(m)) return 'Un compte existe déjà avec cet e-mail. Connecte-toi.';
  if (/Password should be|password.*(short|weak)/i.test(m)) return 'Mot de passe trop faible : 8 caractères minimum.';
  if (/rate limit|too many/i.test(m)) return 'Trop d\'essais d\'affilée. Patiente une minute.';
  if (/network|fetch/i.test(m)) return 'Connexion impossible. Vérifie ton réseau.';
  return 'Ça n\'a pas marché. Réessaie dans un instant.';
};
const back = () => location.origin + '/';

export async function signUp({ email, password, prenom, ville }) {
  const { data, error } = await sb.auth.signUp({ email, password, options: { data: { prenom, ville }, emailRedirectTo: back() } });
  if (error) return { error: frErr(error) };
  // Supabase répond sans erreur (et sans identité) si l'e-mail existe déjà, pour ne pas le révéler
  if (data.user && Array.isArray(data.user.identities) && data.user.identities.length === 0) return { error: 'Un compte existe déjà avec cet e-mail. Connecte-toi.' };
  return { confirm: !data.session };
}
export async function signIn({ email, password }) {
  const { error } = await sb.auth.signInWithPassword({ email, password });
  if (error) return { error: frErr(error) };
  await refresh();
  return {};
}
export async function signOut() {
  clearTimeout(pushT); pending = null;
  if (sb) { try { await sb.auth.signOut({ scope: 'local' }); } catch (e) { } }
  C.user = null; C.profile = null; C.usage = null; synced.clear();
}
export async function forgot(email) {
  const { error } = await sb.auth.resetPasswordForEmail(email, { redirectTo: back() });
  return error ? { error: frErr(error) } : {};
}
export async function setPassword(password) {
  const { error } = await sb.auth.updateUser({ password });
  if (error) return { error: frErr(error) };
  C.recovery = false; return {};
}

export async function saveProfile(fields) {
  const row = {};
  for (const k of ['prenom', 'ville', 'tel', 'prefs']) if (k in fields) row[k] = fields[k];
  const { error } = await sb.from('profiles').update(row).eq('id', C.user.id);
  if (!error && C.profile) Object.assign(C.profile, row);
  return !error;
}

/* ------------- commerces : chargement et envoi des seuls changements ------------- */
const synced = new Map(); // id -> JSON envoyé
export async function loadLeads() {
  const out = {};
  let from = 0;
  for (;;) {
    const { data, error } = await sb.from('leads').select('id, data').eq('user_id', C.user.id).range(from, from + 999);
    if (error) throw error;
    for (const r of data) { out[r.id] = r.data; synced.set(r.id, JSON.stringify(r.data)); }
    if (data.length < 1000) break;
    from += 1000;
  }
  return out;
}
let pushT = 0, pushing = null, pending = null;
export function pushLeads(leads) {
  if (!C.user) return;
  pending = leads; clearTimeout(pushT);
  pushT = setTimeout(flush, 800);
}
export async function flush() {
  if (!pending || !C.user) return;
  if (pushing) { await pushing; }
  const leads = pending; pending = null;
  const up = [], del = [];
  for (const [id, L] of Object.entries(leads)) { const j = JSON.stringify(L); if (synced.get(id) !== j) up.push({ user_id: C.user.id, id, data: L, updated_at: new Date().toISOString(), _j: j }); }
  for (const id of synced.keys()) if (!(id in leads)) del.push(id);
  if (!up.length && !del.length) return;
  pushing = (async () => {
    try {
      for (let i = 0; i < up.length; i += 200) {
        const part = up.slice(i, i + 200);
        const { error } = await sb.from('leads').upsert(part.map(({ _j, ...r }) => r));
        if (error) throw error;
        part.forEach(r => synced.set(r.id, r._j));
      }
      if (del.length) {
        const { error } = await sb.from('leads').delete().eq('user_id', C.user.id).in('id', del);
        if (error) throw error;
        del.forEach(id => synced.delete(id));
      }
    } catch (e) { console.warn('synchro', e && e.message); pending = pending || leads; pushT = setTimeout(flush, 5000); }
  })();
  await pushing; pushing = null;
}
export function forgetSynced() { synced.clear(); }

/* ------------- compteurs ------------- */
export async function consume(kind) {
  const { data, error } = await sb.rpc('consume', { kind });
  if (error) return { ok: false, error: true };
  if (data.ok && C.usage) C.usage[kind] = data.used;
  else if (!data.ok && C.usage) C.usage[kind] = Math.max(C.usage[kind], data.limit);
  return data;
}

/* ------------- paiement ------------- */
async function call(path, method) {
  const { data } = await sb.auth.getSession();
  const token = data.session && data.session.access_token;
  const r = await fetch(path, { method, headers: { Authorization: 'Bearer ' + token } });
  let j = {}; try { j = await r.json(); } catch (e) { }
  return { status: r.status, ...j };
}
export const checkout = () => call('/api/checkout', 'POST');
export const portal = () => call('/api/portal', 'POST');
export const deleteAccount = () => call('/api/account', 'DELETE');
