-- SmartFarmAI Supabase setup bundle
-- Apply this file ONCE in Supabase SQL Editor, in one run, after creating a project.
-- Contains migrations 0001-0004. Do not expose a service_role key in the APK.

-- ===== BEGIN backend/supabase/migrations/0001_account_sync.sql =====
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

-- ===== END backend/supabase/migrations/0001_account_sync.sql =====

-- ===== BEGIN backend/supabase/migrations/0002_devices_and_private_media.sql =====
-- SmartFarmAI device registry and private farm media storage.
-- Requires 0001_account_sync.sql and Supabase Storage.

create table if not exists public.farm_devices (
  id uuid primary key default gen_random_uuid(),
  farm_id uuid not null references public.farms(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  device_key text not null,
  device_label text not null default 'Android device',
  created_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  revoked_at timestamptz,
  unique (farm_id, user_id, device_key)
);

create index if not exists farm_devices_active
  on public.farm_devices(farm_id, user_id)
  where revoked_at is null;

alter table public.farm_devices enable row level security;

drop policy if exists "users can register their own device" on public.farm_devices;
create policy "users can register their own device"
on public.farm_devices for insert to authenticated
with check (user_id = auth.uid() and public.is_farm_member(farm_id));

drop policy if exists "users can read own devices and owners can read all" on public.farm_devices;
create policy "users can read own devices and owners can read all"
on public.farm_devices for select to authenticated
using (user_id = auth.uid() or public.has_farm_role(farm_id, array['owner']));

drop policy if exists "users can update own device heartbeat" on public.farm_devices;
create policy "users can update own device heartbeat"
on public.farm_devices for update to authenticated
using (user_id = auth.uid() and revoked_at is null)
with check (user_id = auth.uid());

drop policy if exists "owner can revoke devices" on public.farm_devices;
create policy "owner can revoke devices"
on public.farm_devices for update to authenticated
using (public.has_farm_role(farm_id, array['owner']))
with check (public.has_farm_role(farm_id, array['owner']));

grant select, insert, update on public.farm_devices to authenticated;

-- Parse a farm UUID safely. Invalid object paths return NULL instead of raising.
create or replace function public.safe_farm_uuid_from_path(object_name text)
returns uuid
language plpgsql
stable
set search_path = public, storage
as $$
declare
  folder text;
begin
  folder := (storage.foldername(object_name))[1];
  if folder is null
     or folder !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then
    return null;
  end if;
  return folder::uuid;
exception when others then
  return null;
end;
$$;

revoke all on function public.safe_farm_uuid_from_path(text) from public;
grant execute on function public.safe_farm_uuid_from_path(text) to authenticated;

insert into storage.buckets (id, name, public, file_size_limit)
values ('smartfarmai-farm-private', 'smartfarmai-farm-private', false, 20971520)
on conflict (id) do update
set public = false, file_size_limit = 20971520;

drop policy if exists "farm members can read private farm media" on storage.objects;
create policy "farm members can read private farm media"
on storage.objects for select to authenticated
using (
  bucket_id = 'smartfarmai-farm-private'
  and public.safe_farm_uuid_from_path(name) is not null
  and public.is_farm_member(public.safe_farm_uuid_from_path(name))
);

drop policy if exists "farm editors can upload private farm media" on storage.objects;
create policy "farm editors can upload private farm media"
on storage.objects for insert to authenticated
with check (
  bucket_id = 'smartfarmai-farm-private'
  and public.safe_farm_uuid_from_path(name) is not null
  and public.has_farm_role(public.safe_farm_uuid_from_path(name), array['owner','editor'])
);

drop policy if exists "farm editors can update private farm media" on storage.objects;
create policy "farm editors can update private farm media"
on storage.objects for update to authenticated
using (
  bucket_id = 'smartfarmai-farm-private'
  and public.safe_farm_uuid_from_path(name) is not null
  and public.has_farm_role(public.safe_farm_uuid_from_path(name), array['owner','editor'])
)
with check (
  bucket_id = 'smartfarmai-farm-private'
  and public.safe_farm_uuid_from_path(name) is not null
  and public.has_farm_role(public.safe_farm_uuid_from_path(name), array['owner','editor'])
);

drop policy if exists "farm owners can delete private farm media" on storage.objects;
create policy "farm owners can delete private farm media"
on storage.objects for delete to authenticated
using (
  bucket_id = 'smartfarmai-farm-private'
  and public.safe_farm_uuid_from_path(name) is not null
  and public.has_farm_role(public.safe_farm_uuid_from_path(name), array['owner'])
);

-- ===== END backend/supabase/migrations/0002_devices_and_private_media.sql =====

-- ===== BEGIN backend/supabase/migrations/0003_atomic_sync_mutations.sql =====
-- Atomic, idempotent sync writes with optimistic revision checks.
-- Android clients should call this RPC instead of writing farm_sync_records directly.

create or replace function public.apply_farm_mutation(
  target_farm uuid,
  target_record_id text,
  target_mutation_id uuid,
  target_entity_type text,
  target_payload jsonb,
  expected_revision bigint,
  target_device_id text,
  target_deleted_at timestamptz default null
)
returns table(record_id text, revision bigint, updated_at timestamptz, already_applied boolean)
language plpgsql
security definer
set search_path = public
as $$
declare
  prior public.farm_sync_records%rowtype;
  saved public.farm_sync_records%rowtype;
begin
  if auth.uid() is null then
    raise exception 'Authentication required';
  end if;
  if not public.has_farm_role(target_farm, array['owner','editor']) then
    raise exception 'Farm edit permission required';
  end if;
  if target_record_id is null or length(trim(target_record_id)) = 0
     or length(target_record_id) > 200 then
    raise exception 'Invalid record id';
  end if;
  if target_entity_type is null or length(trim(target_entity_type)) = 0
     or length(target_entity_type) > 80 then
    raise exception 'Invalid entity type';
  end if;
  if target_mutation_id is null or target_payload is null or target_device_id is null
     or length(target_device_id) > 200 then
    raise exception 'Invalid mutation';
  end if;

  select * into prior
  from public.farm_sync_records r
  where r.farm_id = target_farm and r.mutation_id = target_mutation_id;

  if found then
    if prior.record_id <> target_record_id or prior.entity_type <> target_entity_type then
      raise exception 'Mutation id reused for a different record';
    end if;
    return query select prior.record_id, prior.revision, prior.updated_at, true;
    return;
  end if;

  if expected_revision is null or expected_revision < 0 then
    raise exception 'Invalid expected revision';
  end if;

  if expected_revision = 0 then
    insert into public.farm_sync_records(
      farm_id, record_id, mutation_id, entity_type, payload,
      revision, device_id, updated_by, updated_at, deleted_at
    ) values (
      target_farm, target_record_id, target_mutation_id, target_entity_type,
      target_payload, 1, target_device_id, auth.uid(), now(), target_deleted_at
    )
    on conflict (farm_id, record_id) do nothing
    returning * into saved;
  else
    update public.farm_sync_records r
    set mutation_id = target_mutation_id,
        entity_type = target_entity_type,
        payload = target_payload,
        revision = r.revision + 1,
        device_id = target_device_id,
        updated_by = auth.uid(),
        updated_at = now(),
        deleted_at = target_deleted_at
    where r.farm_id = target_farm
      and r.record_id = target_record_id
      and r.revision = expected_revision
    returning * into saved;
  end if;

  if not found then
    raise exception using
      message = 'SYNC_CONFLICT: remote record changed; fetch latest revision before retrying',
      errcode = '40001';
  end if;

  return query select saved.record_id, saved.revision, saved.updated_at, false;
end;
$$;

revoke all on function public.apply_farm_mutation(uuid,text,uuid,text,jsonb,bigint,text,timestamptz) from public;
grant execute on function public.apply_farm_mutation(uuid,text,uuid,text,jsonb,bigint,text,timestamptz) to authenticated;

-- Clients use the checked RPC above; direct writes would bypass revision checks.
drop policy if exists "owners and editors can insert farm records" on public.farm_sync_records;
drop policy if exists "owners and editors can update farm records" on public.farm_sync_records;

-- ===== END backend/supabase/migrations/0003_atomic_sync_mutations.sql =====

-- ===== BEGIN backend/supabase/migrations/0004_pull_farm_changes.sql =====
-- Authenticated, revision-preserving pull API for offline-first farm sync.
-- Returns tombstones as well as live records; clients must advance the cursor
-- using the final row's (updated_at, record_id) pair.

create or replace function public.get_farm_changes(
  target_farm uuid,
  cursor_updated_at timestamptz default null,
  cursor_record_id text default '',
  requested_limit integer default 200
)
returns table(
  record_id text,
  mutation_id uuid,
  entity_type text,
  payload jsonb,
  revision bigint,
  device_id text,
  updated_by uuid,
  updated_at timestamptz,
  deleted_at timestamptz
)
language plpgsql
stable
security definer
set search_path = public
as $$
declare
  safe_limit integer;
begin
  if auth.uid() is null then
    raise exception 'Authentication required';
  end if;
  if not public.is_farm_member(target_farm) then
    raise exception 'Farm membership required';
  end if;

  safe_limit := greatest(1, least(coalesce(requested_limit, 200), 500));

  return query
  select r.record_id, r.mutation_id, r.entity_type, r.payload,
         r.revision, r.device_id, r.updated_by, r.updated_at, r.deleted_at
  from public.farm_sync_records r
  where r.farm_id = target_farm
    and (
      cursor_updated_at is null
      or (r.updated_at, r.record_id) > (cursor_updated_at, coalesce(cursor_record_id, ''))
    )
  order by r.updated_at asc, r.record_id asc
  limit safe_limit;
end;
$$;

revoke all on function public.get_farm_changes(uuid,timestamptz,text,integer) from public;
grant execute on function public.get_farm_changes(uuid,timestamptz,text,integer) to authenticated;

-- ===== END backend/supabase/migrations/0004_pull_farm_changes.sql =====
