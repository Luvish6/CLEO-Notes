-- Apply after the rehearsed link_notes migrations, while application writers are stopped.
create role cleo_runtime_user nologin inherit nobypassrls;
grant authenticated to cleo_runtime_user;
grant cleo_runtime_user to postgres;

alter table link_notes.profiles add column runtime_id bigint generated always as identity unique;
create schema cleo_runtime;
revoke all on schema cleo_runtime from public, anon, authenticated;
grant usage on schema cleo_runtime to cleo_runtime_user;

create table cleo_runtime.sessions (
    token text primary key,
    owner uuid not null references auth.users(id) on delete cascade,
    expires bigint not null,
    access_token text not null,
    refresh_token text not null,
    access_expires bigint not null
);
create index runtime_sessions_owner on cleo_runtime.sessions(owner);
create index runtime_sessions_expiry on cleo_runtime.sessions(expires);
create table cleo_runtime.ai_cache (
    owner uuid not null references auth.users(id) on delete cascade,
    cache_key text not null,
    payload text not null,
    created bigint not null,
    primary key(owner,cache_key)
);
create table cleo_runtime.object_cleanup (
    key text primary key,
    owner uuid not null
);
alter table cleo_runtime.sessions enable row level security;
alter table cleo_runtime.ai_cache enable row level security;
alter table cleo_runtime.object_cleanup enable row level security;
revoke all on all tables in schema cleo_runtime from public, anon, authenticated;
grant select, insert, update, delete on cleo_runtime.ai_cache to cleo_runtime_user;
grant select, insert, update, delete on link_notes.capture_scopes, link_notes.capture_receipts to cleo_runtime_user;
create policy runtime_cache on cleo_runtime.ai_cache to cleo_runtime_user
    using (owner = (select auth.uid())) with check (owner = (select auth.uid()));
create policy runtime_scopes on link_notes.capture_scopes to cleo_runtime_user
    using (owner = (select auth.uid())) with check (owner = (select auth.uid()));
create policy runtime_receipts on link_notes.capture_receipts to cleo_runtime_user
    using (owner = (select auth.uid())) with check (owner = (select auth.uid()));

create function cleo_runtime.queue_item_objects() returns trigger language plpgsql security definer
set search_path = '' as $$
begin
    insert into cleo_runtime.object_cleanup(key,owner)
    select key, old.owner from (values (old.attachment_key), (old.thumbnail_key)) as objects(key)
    where key is not null
    on conflict (key) do nothing;
    return old;
end;
$$;
revoke all on function cleo_runtime.queue_item_objects() from public, anon, authenticated;
create trigger runtime_item_objects after delete on link_notes.items
    for each row execute function cleo_runtime.queue_item_objects();
create trigger runtime_replaced_objects after update of attachment_key,thumbnail_key on link_notes.items
    for each row when (old.attachment_key is distinct from new.attachment_key
                    or old.thumbnail_key is distinct from new.thumbnail_key)
    execute function cleo_runtime.queue_item_objects();
