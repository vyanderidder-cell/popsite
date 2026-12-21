// Teste supabase/schema.sql dans un Postgres en mémoire (PGlite), avec une imitation minimale de Supabase Auth.
// Lancement : node scripts/test-db.mjs
import { PGlite } from '@electric-sql/pglite';
import { readFileSync } from 'node:fs';

const db = new PGlite();
let fails = 0, n = 0;
const ok = (cond, msg) => { n++; if (cond) console.log('  ok  ', msg); else { fails++; console.log('  ÉCHEC', msg); } };
const throws = async (fn, msg) => { try { await fn(); ok(false, msg); } catch (e) { ok(true, msg); } };

await db.exec(`
  create role anon nologin; create role authenticated nologin; create role service_role nologin bypassrls;
  create schema auth;
  create table auth.users (id uuid primary key, email text, raw_user_meta_data jsonb default '{}'::jsonb);
  create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
  grant usage on schema auth to anon, authenticated, service_role;
  grant usage on schema public to anon, authenticated, service_role;
  grant execute on function auth.uid() to anon, authenticated;
`);
await db.exec(readFileSync(new URL('../supabase/schema.sql', import.meta.url), 'utf8'));
await db.exec(readFileSync(new URL('../supabase/schema.sql', import.meta.url), 'utf8')); // relançable
ok(true, 'le schéma s\'applique deux fois de suite');

const A = '11111111-1111-1111-1111-111111111111', B = '22222222-2222-2222-2222-222222222222';
await db.query(`insert into auth.users (id, email, raw_user_meta_data) values ($1, 'a@test.fr', '{"prenom":"Alice","ville":"Mâcon"}'), ($2, 'b@test.fr', '{}')`, [A, B]);
const prof = (await db.query('select * from public.profiles where id = $1', [A])).rows[0];
ok(prof && prof.prenom === 'Alice' && prof.ville === 'Mâcon' && prof.plan === 'free', 'profil créé à l\'inscription avec prénom et ville');

const as = async (uid, fn) => {
  await db.exec(`set role authenticated; select set_config('request.jwt.claim.sub', '${uid}', false);`);
  try { return await fn(); } finally { await db.exec(`reset role; select set_config('request.jwt.claim.sub', '', false);`); }
};

await as(A, async () => {
  const r = await db.query('select id from public.profiles');
  ok(r.rows.length === 1 && r.rows[0].id === A, 'chacun ne voit que son profil');
  await db.query(`update public.profiles set prenom = 'Alix', prefs = '{"radius":3000}' where id = $1`, [A]);
  await throws(() => db.query(`update public.profiles set plan = 'pro' where id = $1`, [A]), 'impossible de se mettre Pro soi-même');
  await throws(() => db.query(`update public.profiles set pro_until = now() + interval '1 year' where id = $1`, [A]), 'impossible de se prolonger soi-même');
  await db.query(`insert into public.leads (user_id, id, data) values ($1, 'n123', '{"name":"Chez Paul"}')`, [A]);
  await throws(() => db.query(`insert into public.leads (user_id, id, data) values ($1, 'n9', '{}')`, [B]), 'impossible d\'écrire un commerce chez un autre');
  await throws(() => db.query(`insert into public.usage (user_id, month) values ($1, '2099-01')`, [A]), 'impossible d\'écrire ses compteurs directement');
  const c1 = (await db.query(`select public.consume('scans') r`)).rows[0].r;
  const c2 = (await db.query(`select public.consume('scans') r`)).rows[0].r;
  ok(c1.ok === true && c1.used === 1 && c1.limit === 1, 'gratuit : 1er scan accepté');
  ok(c2.ok === false, 'gratuit : 2e scan refusé');
  const m1 = (await db.query(`select public.consume('maq') r`)).rows[0].r;
  const m2 = (await db.query(`select public.consume('maq') r`)).rows[0].r;
  ok(m1.ok && !m2.ok, 'gratuit : 1 maquette par mois');
  await throws(() => db.query(`select public.consume('autre')`), 'type de compteur inconnu refusé');
  await throws(() => db.query('select * from public.signups'), 'les inscriptions sont illisibles pour un utilisateur');
});
ok((await db.query('select prenom from public.profiles where id = $1', [A])).rows[0].prenom === 'Alix', 'le prénom modifié est enregistré');

await as(B, async () => {
  ok((await db.query('select * from public.leads')).rows.length === 0, 'B ne voit pas les commerces de A');
});

// passage Pro par le serveur (webhook)
await db.query(`update public.profiles set plan = 'pro', sub_status = 'active' where id = $1`, [A]);
await as(A, async () => {
  const c = (await db.query(`select public.consume('scans') r`)).rows[0].r;
  ok(c.ok && c.limit === 60 && c.pro, 'Pro : le quota passe à 60 scans');
});
await db.query(`update public.profiles set sub_status = 'canceled', pro_until = now() - interval '1 day' where id = $1`, [A]);
await as(A, async () => {
  const c = (await db.query(`select public.consume('maq') r`)).rows[0].r;
  ok(!c.ok && !c.pro, 'abonnement terminé : retour au gratuit');
});

await as(A, async () => { await throws(() => db.query(`select public.consume('scans')`).then(() => db.exec(`select set_config('request.jwt.claim.sub', '', false); select public.consume('scans');`)), 'non connecté : refusé'); });

console.log(`\n${n - fails}/${n} vérifications passent`);
process.exit(fails ? 1 : 0);
