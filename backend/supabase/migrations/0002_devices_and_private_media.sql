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
