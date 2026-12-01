-- Radar Stages : base privée pour Contacts, Mon suivi et préférences.
-- À coller dans Supabase → SQL Editor → Run (une seule fois).
-- Chaque ligne appartient à ton compte (user_id) : personne d'autre ne peut la lire, même avec la clé publique.

create table if not exists public.contacts (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  name text not null,
  firm text, role text, team text, email text, phone text, linkedin text, how_met text,
  last_exchange date, next_followup date,
  notes jsonb not null default '[]'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists public.notebook (
  user_id uuid primary key default auth.uid() references auth.users on delete cascade,
  content text not null default '',
  updated_at timestamptz not null default now()
);

create table if not exists public.prefs (
  user_id uuid primary key default auth.uid() references auth.users on delete cascade,
  data jsonb not null default '{}'::jsonb
);

alter table public.contacts enable row level security;
alter table public.notebook enable row level security;
alter table public.prefs    enable row level security;

drop policy if exists "own contacts" on public.contacts;
drop policy if exists "own notebook" on public.notebook;
drop policy if exists "own prefs"    on public.prefs;
create policy "own contacts" on public.contacts for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "own notebook" on public.notebook for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "own prefs"    on public.prefs    for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());

-- Droits d'accès : seulement aux utilisateurs connectés (toi), jamais au public (anon).
grant usage on schema public to authenticated;
grant select, insert, update, delete on public.contacts, public.notebook, public.prefs to authenticated;
revoke all on public.contacts, public.notebook, public.prefs from anon;
