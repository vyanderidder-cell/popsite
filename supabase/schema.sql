-- Devanture : schéma de la base (Supabase / Postgres).
-- À coller une fois dans Supabase → SQL Editor → Run. Le script peut être relancé sans casse.

-- ---------------------------------------------------------------- profils
create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  email text not null default '',
  prenom text not null default '',
  ville text not null default '',
  tel text not null default '',
  prefs jsonb not null default '{}'::jsonb,
  -- abonnement : écrit uniquement par le serveur (webhook Stripe)
  plan text not null default 'free' check (plan in ('free', 'pro')),
  sub_status text not null default '',
  pro_until timestamptz,
  trial_used boolean not null default false,
  stripe_customer_id text unique,
  stripe_subscription_id text,
  created_at timestamptz not null default now()
);

alter table public.profiles enable row level security;
drop policy if exists "profil : lecture" on public.profiles;
create policy "profil : lecture" on public.profiles for select to authenticated using (id = auth.uid());
drop policy if exists "profil : modification" on public.profiles;
create policy "profil : modification" on public.profiles for update to authenticated using (id = auth.uid()) with check (id = auth.uid());
-- l'utilisateur ne peut modifier que ces colonnes (jamais son abonnement)
revoke insert, update, delete on public.profiles from anon, authenticated;
grant select on public.profiles to authenticated;
grant update (prenom, ville, tel, prefs) on public.profiles to authenticated;

-- profil créé automatiquement à l'inscription
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, email, prenom, ville)
  values (new.id, coalesce(new.email, ''),
          left(coalesce(new.raw_user_meta_data ->> 'prenom', ''), 80),
          left(coalesce(new.raw_user_meta_data ->> 'ville', ''), 80))
  on conflict (id) do nothing;
  return new;
end $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------------------------------------------------------------- commerces suivis
create table if not exists public.leads (
  user_id uuid not null references auth.users (id) on delete cascade,
  id text not null check (length(id) between 1 and 40),
  data jsonb not null,
  updated_at timestamptz not null default now(),
  primary key (user_id, id)
);
alter table public.leads enable row level security;
drop policy if exists "commerces : à soi" on public.leads;
create policy "commerces : à soi" on public.leads for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid() and pg_column_size(data) < 200000);
grant select, insert, update, delete on public.leads to authenticated;

-- ---------------------------------------------------------------- compteurs du mois
create table if not exists public.usage (
  user_id uuid not null references auth.users (id) on delete cascade,
  month text not null,
  scans int not null default 0,
  maq int not null default 0,
  primary key (user_id, month)
);
alter table public.usage enable row level security;
drop policy if exists "compteurs : lecture" on public.usage;
create policy "compteurs : lecture" on public.usage for select to authenticated using (user_id = auth.uid());
revoke insert, update, delete on public.usage from anon, authenticated;
grant select on public.usage to authenticated;

-- Pro actif ? (abonnement en cours ou payé jusqu'à une date)
create or replace function public.is_pro(p public.profiles) returns boolean
language sql stable as $$
  select p.plan = 'pro' and (p.sub_status in ('active', 'trialing', 'past_due') or (p.pro_until is not null and p.pro_until > now()));
$$;

-- consomme un scan ou une maquette si le quota du mois le permet
create or replace function public.consume(kind text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid();
  m text := to_char(now() at time zone 'Europe/Paris', 'YYYY-MM');
  p public.profiles;
  pro boolean;
  lim int;
  used int;
begin
  if uid is null then raise exception 'non connecté'; end if;
  if kind not in ('scans', 'maq') then raise exception 'type inconnu'; end if;
  select * into p from public.profiles where id = uid;
  if not found then raise exception 'profil introuvable'; end if;
  pro := public.is_pro(p);
  lim := case when kind = 'scans' then (case when pro then 60 else 1 end)
              else (case when pro then 100 else 1 end) end;
  insert into public.usage (user_id, month) values (uid, m) on conflict do nothing;
  if kind = 'scans' then
    update public.usage set scans = scans + 1 where user_id = uid and month = m and scans < lim returning scans into used;
  else
    update public.usage set maq = maq + 1 where user_id = uid and month = m and maq < lim returning maq into used;
  end if;
  if used is null then
    return jsonb_build_object('ok', false, 'limit', lim, 'pro', pro);
  end if;
  return jsonb_build_object('ok', true, 'used', used, 'limit', lim, 'pro', pro);
end $$;
revoke all on function public.consume(text) from public, anon;
grant execute on function public.consume(text) to authenticated;

-- ---------------------------------------------------------------- inscriptions « préviens-moi »
create table if not exists public.signups (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  source text not null default 'autre',
  email text not null,
  prenom text not null default '',
  ville text not null default ''
);
alter table public.signups enable row level security;
-- aucune policy : seul le serveur (clé service) lit et écrit
revoke all on public.signups from anon, authenticated;

-- ---------------------------------------------------------------- événements Stripe déjà traités
create table if not exists public.stripe_events (
  id text primary key,
  at timestamptz not null default now()
);
alter table public.stripe_events enable row level security;
revoke all on public.stripe_events from anon, authenticated;
