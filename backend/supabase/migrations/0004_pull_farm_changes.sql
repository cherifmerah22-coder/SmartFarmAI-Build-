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
