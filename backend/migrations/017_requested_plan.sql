-- =========================================
-- CORESTORE SUPPORT v0.7
-- Migration 017: the plan chosen at sign-up
-- =========================================
--
-- Run after 016_self_service_signup.sql.
--
-- A visitor who presses a plan's button on the
-- front page arrives at /signup?plan=<id>, and the
-- sign-up form lets them confirm or change it. The
-- choice is kept with the business so it is not
-- lost: the owner sees it in the dashboard's setup
-- guide, and the operator in the sign-ups query
-- (docs/runbooks.md, section 9).
--
-- It is a stated preference, not a subscription:
-- v0.7 has no billing, and the pilot plan is agreed
-- with each business by hand.


-- =========================================
-- THE COLUMN
-- =========================================
-- A short identifier such as 'starter' or
-- 'assisted'. The names and prices live in the
-- front page's content, not here.

alter table public.businesses
    add column requested_plan text
        check (
            requested_plan is null
            or requested_plan ~ '^[a-z][a-z0-9-]{0,39}$'
        );


-- =========================================
-- SIGN UP, NOW WITH A PLAN
-- =========================================
-- The same function as migration 016 with one more
-- optional argument. The old signature is dropped
-- first, so a call that leaves the defaults out is
-- never ambiguous between the two.
--
-- A repeated sign-up (same address, invitation still
-- pending) returns the same business as before, and
-- a plan given this time replaces the one recorded
-- before: the latest choice wins.

drop function public.sign_up_business(text, text, text, text);

create function public.sign_up_business(
    new_name text,
    new_industry text,
    owner_email text,
    site_origin text default null,
    plan text default null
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
    clean_plan text := nullif(btrim(lower(plan)), '');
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

    if clean_plan is not null
       and clean_plan !~ '^[a-z][a-z0-9-]{0,39}$' then

        raise exception 'That is not a plan.'
            using errcode = '23514';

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

        if clean_plan is not null then

            update public.businesses b
            set requested_plan = clean_plan,
                updated_at = now()
            where b.id = waiting.id;

        end if;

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
        requested_plan,
        notification_emails,
        allowed_origins
    )
    values (
        clean_name,
        clean_industry,
        candidate,
        'signup',
        clean_plan,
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
    public.sign_up_business(text, text, text, text, text)
from public, anon, authenticated;

grant execute on function
    public.sign_up_business(text, text, text, text, text)
to service_role;
