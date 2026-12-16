-- SmartFarmAI multi-device sync foundation (Supabase Postgres)
-- Apply after creating a Supabase project. Auth users are managed by Supabase Auth.

create extension if not exists pgcrypto;

create table if not exists public.farms (
  id uuid primary key default gen_random_uuid(),
  display_name text not null default 'مزرعتي',
  created_by uuid not null references auth.users(id) on delete restrict,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.farm_members (
  farm_id uuid not null references public.farms(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  role text not null check (role in ('owner','editor','viewer')),
  created_at timestamptz not null default now(),
  primary key (farm_id, user_id)
);

create unique index if not exists farm_single_owner
  on public.farm_members(farm_id) where role = 'owner';

create table if not exists public.farm_sync_records (
  farm_id uuid not null references public.farms(id) on delete cascade,
  record_id text not null,
  mutation_id uuid not null,
  entity_type text not null,
  payload jsonb not null,
  revision bigint not null default 1,
  device_id text not null,
  updated_by uuid not null references auth.users(id),
  updated_at timestamptz not null default now(),
  deleted_at timestamptz,
  primary key (farm_id, record_id),
  unique (farm_id, mutation_id)
);

create index if not exists farm_sync_records_cursor
  on public.farm_sync_records(farm_id, updated_at, record_id);

create or replace function public.is_farm_member(target_farm uuid)
returns boolean
language sql stable security definer
set search_path = public
as $$
  select exists (
    select 1 from public.farm_members
    where farm_id = target_farm and user_id = auth.uid()
  );
$$;

create or replace function public.has_farm_role(target_farm uuid, allowed_roles text[])
returns boolean
language sql stable security definer
set search_path = public
as $$
  select exists (
    select 1 from public.farm_members
    where farm_id = target_farm
      and user_id = auth.uid()
      and role = any(allowed_roles)
  );
$$;

alter table public.farms enable row level security;
alter table public.farm_members enable row level security;
alter table public.farm_sync_records enable row level security;

create policy "members can read their farms"
on public.farms for select
using (public.is_farm_member(id));

create policy "authenticated user can create a farm"
on public.farms for insert
to authenticated
with check (created_by = auth.uid());

create policy "owner can update farm"
on public.farms for update
using (public.has_farm_role(id, array['owner']))
with check (public.has_farm_role(id, array['owner']));

create policy "members can read memberships"
on public.farm_members for select
using (public.is_farm_member(farm_id));

-- Membership creation is intentionally restricted to a trusted onboarding
-- operation/server-side function; clients cannot grant themselves roles.
create policy "editors and owners can read farm records"
on public.farm_sync_records for select
using (public.is_farm_member(farm_id));

create policy "owners and editors can insert farm records"
on public.farm_sync_records for insert
to authenticated
with check (
  updated_by = auth.uid()
  and public.has_farm_role(farm_id, array['owner','editor'])
);

create policy "owners and editors can update farm records"
on public.farm_sync_records for update
to authenticated
using (public.has_farm_role(farm_id, array['owner','editor']))
with check (
  updated_by = auth.uid()
  and public.has_farm_role(farm_id, array['owner','editor'])
);

create policy "owners can delete sync records"
on public.farm_sync_records for delete
using (public.has_farm_role(farm_id, array['owner']));

grant select, insert, update on public.farms to authenticated;
grant select on public.farm_members to authenticated;
grant select, insert, update, delete on public.farm_sync_records to authenticated;


-- Atomic first-farm onboarding: the caller becomes the farm's sole owner.
create or replace function public.create_farm_workspace(farm_name text default 'مزرعتي')
returns uuid
language plpgsql
security definer
set search_path = public
as $$
declare
  new_farm_id uuid;
begin
  if auth.uid() is null then
    raise exception 'Authentication required';
  end if;

  insert into public.farms(display_name, created_by)
  values (coalesce(nullif(trim(farm_name), ''), 'مزرعتي'), auth.uid())
  returning id into new_farm_id;

  insert into public.farm_members(farm_id, user_id, role)
  values (new_farm_id, auth.uid(), 'owner');

  return new_farm_id;
end;
$$;

revoke all on function public.create_farm_workspace(text) from public;
grant execute on function public.create_farm_workspace(text) to authenticated;
