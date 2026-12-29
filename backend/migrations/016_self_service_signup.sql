-- =========================================
-- CORESTORE SUPPORT v0.7
-- Self-service sign-up
-- =========================================
-- Run after 015_widget_sightings.sql.
--
-- A business owner creates their own business from
-- the sign-up page instead of being set up with
-- SQL. The backend calls sign_up_business, which
-- creates the business and an owner invitation for
-- the given email address, then asks Supabase Auth
-- to email that address. When the person follows
-- the link and signs in, the existing invitation
-- flow (migration 013) makes them the owner.
--
-- Nothing here grants anyone access: until the
-- email address is confirmed and the invitation is
-- accepted, the new business has no members.
--
-- Businesses that are signed up and never claimed
-- are removed by purge_abandoned_signups, which the
-- backend's daily clean-up calls.


-- =========================================
-- WHERE A BUSINESS CAME FROM
-- =========================================

alter table public.businesses
    add column created_via text not null default 'manual'
        check (created_via in ('manual', 'signup'));


-- =========================================
-- SIGN UP
-- =========================================
-- Creates the business and its owner invitation in
-- one transaction. Returns the business and whether
-- it was created now.
--
-- Signing up again with the same email address
-- before the first invitation is accepted or
-- expires returns the same business, so a retry
-- (the email did not arrive) never makes a second
-- business. The backend sends the email again.
--
-- site_origin is the business's website as an
-- origin (https://www.example.com), already
-- cleaned by the backend, or null.

create function public.sign_up_business(
    new_name text,
    new_industry text,
    owner_email text,
    site_origin text default null
)
returns table (
    new_business_id uuid,
    new_slug text,
    created boolean
)
language plpgsql
security invoker
set search_path = ''
as $$
declare
    clean_email text := lower(btrim(owner_email));
    clean_name text := btrim(regexp_replace(new_name, '\s+', ' ', 'g'));
    clean_industry text := btrim(new_industry);
    base text;
    candidate text;
    attempt integer := 0;
    waiting record;
    websites text[] := '{}';
begin

    if clean_email !~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$' then

        raise exception 'That is not an email address.'
            using errcode = '23514';

    end if;

    if char_length(clean_name) not between 2 and 120 then

        raise exception 'The business name must be 2 to 120 characters.'
            using errcode = '23514';

    end if;

    if char_length(clean_industry) not between 2 and 60 then

        raise exception 'The industry must be 2 to 60 characters.'
            using errcode = '23514';

    end if;

    if site_origin is not null then

        if site_origin !~ '^https?://[a-z0-9.-]+(:[0-9]+)?$' then

            raise exception 'The website must be an address such as https://www.example.com.'
                using errcode = '23514';

        end if;

        websites := array[site_origin];

    end if;

    -- The same person again, before their first
    -- invitation was accepted or ran out.
    select b.id, b.slug
    into waiting
    from public.business_invitations i
    join public.businesses b on b.id = i.business_id
    where i.email = clean_email
      and i.status = 'pending'
      and i.expires_at > now()
      and i.invited_by is null
      and i.role = 'owner'
      and b.created_via = 'signup'
      and not exists (
          select 1
          from public.business_members m
          where m.business_id = b.id
      )
    order by i.created_at desc
    limit 1;

    if found then

        new_business_id := waiting.id;
        new_slug := waiting.slug;
        created := false;

        return next;
        return;

    end if;

    -- A readable public address from the name,
    -- made unique with a number when needed.
    base := btrim(
        regexp_replace(lower(clean_name), '[^a-z0-9]+', '-', 'g'),
        '-'
    );

    base := btrim(left(base, 48), '-');

    if char_length(base) < 3 or base = 'default' then
        base := 'business';
    end if;

    candidate := base;

    loop

        exit when not exists (
            select 1 from public.businesses b where b.slug = candidate
        );

        attempt := attempt + 1;

        if attempt > 20 then
            candidate := base || '-'
                || left(replace(gen_random_uuid()::text, '-', ''), 6);
        else
            candidate := base || '-' || (attempt + 1);
        end if;

    end loop;

    insert into public.businesses (
        name,
        industry,
        slug,
        created_via,
        notification_emails,
        allowed_origins
    )
    values (
        clean_name,
        clean_industry,
        candidate,
        'signup',
        array[clean_email],
        websites
    )
    returning id into new_business_id;

    -- The insert trigger (migration 013) checks the
    -- address and leaves invited_by empty, because
    -- nobody is signed in: that marks a sign-up.
    insert into public.business_invitations (business_id, email, role)
    values (new_business_id, clean_email, 'owner');

    new_slug := candidate;
    created := true;

    return next;

end;
$$;

revoke execute on function
    public.sign_up_business(text, text, text, text)
from public, anon, authenticated;

grant execute on function
    public.sign_up_business(text, text, text, text)
to service_role;


-- =========================================
-- CLEAN-UP OF UNCLAIMED SIGN-UPS
-- =========================================
-- A business created by sign-up more than 7 days
-- ago that still has no members and no open
-- invitation was never claimed. It is deleted,
-- unless something still refers to it (a lead, a
-- support ticket, a knowledge gap): then it is
-- kept for an owner or administrator to look at.
-- Returns how many were deleted.

create function public.purge_abandoned_signups()
returns integer
language plpgsql
security invoker
set search_path = ''
as $$
declare
    abandoned record;
    removed integer := 0;
begin

    for abandoned in
        select b.id
        from public.businesses b
        where b.created_via = 'signup'
          and b.created_at < now() - interval '7 days'
          and not exists (
              select 1
              from public.business_members m
              where m.business_id = b.id
          )
          and not exists (
              select 1
              from public.business_invitations i
              where i.business_id = b.id
                and i.status = 'pending'
                and i.expires_at > now()
          )
    loop

        begin

            delete from public.businesses b
            where b.id = abandoned.id;

            removed := removed + 1;

        exception

            when foreign_key_violation then
                -- Something still refers to it: kept.
                null;

        end;

    end loop;

    return removed;

end;
$$;

revoke execute on function public.purge_abandoned_signups()
from public, anon, authenticated;

grant execute on function public.purge_abandoned_signups()
to service_role;

-- Supabase gives the backend's role these by
-- default; stated so that they are not revoked by
-- mistake.
grant insert, delete on public.businesses to service_role;
