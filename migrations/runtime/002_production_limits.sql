create table cleo_runtime.request_limits (
    bucket text not null,
    minute bigint not null,
    hits integer not null check (hits > 0),
    primary key (bucket, minute)
);
create index request_limits_minute on cleo_runtime.request_limits(minute);
alter table cleo_runtime.request_limits enable row level security;
revoke all on cleo_runtime.request_limits from public, anon, authenticated;
