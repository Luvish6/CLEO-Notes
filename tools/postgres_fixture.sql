-- Native PostgreSQL stand-ins for managed prerequisites. No GoTrue/storage-api server.
create role anon nologin;
create role authenticated nologin;
create schema auth;
create schema storage;
create table auth.users(id uuid primary key,email text not null unique,email_confirmed_at timestamptz);
create function auth.uid() returns uuid language sql stable as
$$ select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
create table storage.buckets(id text primary key,name text not null,public boolean not null,
    file_size_limit bigint,allowed_mime_types text[]);
create table storage.objects(bucket_id text references storage.buckets(id),name text,data bytea not null,
    mime text not null,primary key(bucket_id,name));
create function storage.foldername(name text) returns text[] language sql immutable as
$$ select string_to_array(name,'/') $$;
alter table storage.objects enable row level security;
grant usage on schema auth,storage to anon,authenticated;
grant select,insert,update,delete on storage.objects to anon,authenticated;
