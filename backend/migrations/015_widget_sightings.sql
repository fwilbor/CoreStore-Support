-- =========================================
-- CORESTORE SUPPORT v0.7
-- Is the widget installed? (FR-17 onboarding)
-- =========================================
-- Run after 014_release_gates.sql.
--
-- When a page of one of a business's listed
-- websites loads the widget, the backend notes the
-- website and the time. The dashboard shows this,
-- so an owner can see that the install worked.
--
-- Only websites in the business's allowed list are
-- noted, so nobody can fill the table with other
-- addresses. A page could still claim to be one of
-- the listed websites: this is a convenience for
-- the owner, not a security check.
--
-- Holds no visitor information: a website address
-- and two times.


create table public.widget_sightings (
    business_id uuid not null
        references public.businesses(id) on delete cascade,

    origin text not null
        check (char_length(origin) between 8 and 200),

    first_seen_at timestamptz not null default now(),

    last_seen_at timestamptz not null default now(),

    primary key (business_id, origin)
);

alter table public.widget_sightings enable row level security;

revoke all on table public.widget_sightings
from public, anon, authenticated;

grant select on public.widget_sightings to authenticated;

grant select, insert, update, delete
on public.widget_sightings
to service_role;

create policy "Members see where their widget was seen"
on public.widget_sightings
for select
to authenticated
using (public.is_business_member(business_id));


-- Note that the widget loaded on a website. Does
-- nothing for a website the business has not
-- listed. A sighting is updated at most every 10
-- minutes, so busy websites cause few writes.
-- Returns true when a row was written.

create function public.record_widget_sighting(
    target_business uuid,
    seen_origin text
)
returns boolean
language plpgsql
security invoker
set search_path = ''
as $$
declare
    written integer;
begin

    insert into public.widget_sightings as s (business_id, origin)
    select b.id, seen_origin
    from public.businesses b
    where b.id = target_business
      and seen_origin = any (b.allowed_origins)
    on conflict (business_id, origin) do update
        set last_seen_at = now()
        where s.last_seen_at < now() - interval '10 minutes';

    get diagnostics written = row_count;

    return written > 0;

end;
$$;

revoke all on function public.record_widget_sighting(uuid, text)
from public, anon, authenticated;

grant execute on function public.record_widget_sighting(uuid, text)
to service_role;
