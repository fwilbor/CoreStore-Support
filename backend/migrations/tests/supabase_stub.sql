-- =========================================
-- CORESTORE SUPPORT: database security tests
-- Minimal stand-in for a Supabase project
-- =========================================
--
-- Recreates the parts of Supabase that the
-- migrations depend on, so they can run on a
-- plain local Postgres:
--
--   * the anon, authenticated and service_role roles;
--   * Supabase's default grants on new objects
--     (which is why the migrations revoke);
--   * auth.users and auth.uid().

create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;

grant usage on schema public to anon, authenticated, service_role;

alter default privileges in schema public
grant all on tables to anon, authenticated, service_role;

alter default privileges in schema public
grant all on functions to anon, authenticated, service_role;

alter default privileges in schema public
grant all on sequences to anon, authenticated, service_role;


create schema auth;

grant usage on schema auth to anon, authenticated, service_role;

create table auth.users (
    id uuid primary key default gen_random_uuid(),
    email text unique,
    -- Supabase sets this when the address is confirmed.
    email_confirmed_at timestamptz default now()
);

-- Supabase reads the user from the request's JWT.
-- The tests set this value directly.
create function auth.uid()
returns uuid
language sql
stable
as $$
    select nullif(
        current_setting('request.jwt.claim.sub', true),
        ''
    )::uuid;
$$;

grant execute on function auth.uid() to anon, authenticated, service_role;
