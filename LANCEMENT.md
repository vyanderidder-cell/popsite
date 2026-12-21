# Lancement de Devanture : réglages à faire une fois

Ces étapes branchent les vrais comptes (Supabase) et le paiement (Stripe). Fais-les dans l'ordre.
Commence en **mode test de Stripe** ; on passe en mode réel juste avant le lancement.

## 1. Supabase (comptes et base de données)
1. Sur supabase.com : **New project**, nom `devanture`, région **Europe (Paris ou Frankfurt)**. Garde le mot de passe de la base de côté.
2. **SQL Editor** → New query → colle tout le fichier `supabase/schema.sql` → **Run**.
3. **Authentication → URL Configuration** :
   - Site URL : l'adresse du site (ex. `https://popsite-pi.vercel.app`).
   - Redirect URLs : ajoute la même adresse avec `/**` à la fin, et l'adresse des aperçus Vercel (`https://*-vyanderidder-cells-projects.vercel.app/**`).
4. **Authentication → Providers → Email** : laisse « Confirm email » activé.
5. **Project Settings → API** : note l'URL, la clé `anon public` et la clé `service_role` (secrète).

> Les e-mails envoyés par Supabase sans réglage sont limités à quelques-uns par heure. Avant le lancement,
> branche un service d'e-mail (par exemple Resend, gratuit jusqu'à 3 000 mails par mois) dans
> **Authentication → Emails → SMTP Settings**.

## 2. Stripe (paiement), en mode test
1. Active le **mode test** (interrupteur en haut du tableau de bord).
2. **Catalogue de produits → Ajouter un produit** : « Devanture Pro », prix **récurrent**, **14,99 € par mois**. Copie l'identifiant du prix (`price_…`).
3. **Paramètres → Facturation → Portail client** : active-le, autorise la résiliation et la mise à jour de la carte.
4. **Développeurs → Webhooks → Ajouter une destination** :
   - URL : `https://TON-SITE/api/stripe-webhook`
   - Événements : `checkout.session.completed`, `customer.subscription.created`, `customer.subscription.updated`, `customer.subscription.deleted`.
   - Copie le **secret de signature** (`whsec_…`).
5. **Développeurs → Clés API** : copie la clé secrète de test (`sk_test_…`).

## 3. Vercel (variables)
Projet `popsite` → **Settings → Environment Variables** : ajoute chaque variable de `.env.example`
(pour Production et Preview), puis redéploie.

## 4. Vérifier
- `/api/config` doit afficher l'URL Supabase et `"payments": true`.
- Crée un compte, confirme l'e-mail, lance l'essai Pro avec la carte de test Stripe `4242 4242 4242 4242`
  (date future, n'importe quel code) : le badge doit passer à « Essai Pro ».

## 5. Passage en réel (juste avant le lancement)
Refais l'étape 2 en **mode réel** (produit, portail, webhook, clé `sk_live_…`), remplace les trois variables Stripe dans Vercel, redéploie.

## Tester la base en local
```
node scripts/test-db.mjs
```
