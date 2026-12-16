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
