-- =========================================
-- CORESTORE SUPPORT v0.7 step 8
-- Release gates: shared limits and AI spend caps
-- (FR-14, SEC-04, AT-21)
-- =========================================
-- Run after 013_team_and_privacy.sql.
--
-- Until now the rate limits were counted in the
-- memory of one backend process. Two processes
-- each counted separately, so the real limit was
-- doubled. This migration keeps the counters in
-- the database, where every process shares them.
--
-- It also adds a daily allowance of AI tokens per
-- business and for the whole deployment. A paid AI
-- request is only made after part of the allowance
-- has been reserved for it.
--
-- Everything here is used by the backend only.
-- Signed-in users and visitors have no access.


-- =========================================
-- RATE LIMIT COUNTERS
-- =========================================
-- One row per limit and subject (a visitor, a
-- session, a business). The key is a hash made by
-- the backend, so no network address is stored.

create table public.rate_limit_counters (
    key text primary key
        check (char_length(key) between 16 and 128),

    window_start timestamptz not null,

    events integer not null check (events >= 0),

    expires_at timestamptz not null
);

create index rate_limit_counters_expiry_idx
on public.rate_limit_counters (expires_at);

alter table public.rate_limit_counters enable row level security;

revoke all on table public.rate_limit_counters
from public, anon, authenticated;

grant select, insert, update, delete
on public.rate_limit_counters
to service_role;


-- Count one event against each limit in turn and
-- stop at the first that is full.
--
-- checks: [{"key": "...", "limit": 10, "window": 60}, ...]
-- count_events: false only looks, without counting.
--
-- Returns null when every limit allowed the event,
-- otherwise {"index": which check refused (from 0),
-- "wait": seconds until it allows another}.
--
-- A limit covers a fixed window that starts with
-- its first event. Each row is changed by one
-- statement, so two requests arriving together are
-- both counted.

create function public.hit_rate_limits(
    checks jsonb,
    count_events boolean default true
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    item jsonb;
    position integer := 0;
    limit_key text;
    max_events integer;
    window_length interval;
    counted integer;
    ends_at timestamptz;
    moment timestamptz;
begin

    if jsonb_typeof(checks) is distinct from 'array'
        or jsonb_array_length(checks) > 10
    then
        raise exception 'Invalid rate limit checks.'
            using errcode = '22023';
    end if;

    for item in select * from jsonb_array_elements(checks) loop

        limit_key := item ->> 'key';

        max_events := (item ->> 'limit')::integer;

        window_length :=
            make_interval(secs => (item ->> 'window')::integer);

        if limit_key is null
            or max_events is null or max_events < 1
            or window_length is null
            or window_length < interval '1 second'
            or window_length > interval '7 days'
        then
            raise exception 'Invalid rate limit check.'
                using errcode = '22023';
        end if;

        moment := clock_timestamp();

        if count_events then

            insert into public.rate_limit_counters as c (
                key, window_start, events, expires_at
            )
            values (limit_key, moment, 1, moment + window_length)
            on conflict (key) do update set
                window_start = case
                    when c.expires_at <= moment then moment
                    else c.window_start
                end,
                -- Refused events are not counted
                -- beyond one over the limit.
                events = case
                    when c.expires_at <= moment then 1
                    else least(c.events + 1, max_events + 1)
                end,
                expires_at = case
                    when c.expires_at <= moment
                        then moment + window_length
                    else c.expires_at
                end
            returning c.events, c.expires_at
            into counted, ends_at;

            if counted > max_events then

                return jsonb_build_object(
                    'index', position,
                    'wait', greatest(1, ceil(
                        extract(epoch from ends_at - moment)
                    )::integer)
                );

            end if;

        else

            select c.events, c.expires_at
            into counted, ends_at
            from public.rate_limit_counters c
            where c.key = limit_key and c.expires_at > moment;

            if found and counted >= max_events then

                return jsonb_build_object(
                    'index', position,
                    'wait', greatest(1, ceil(
                        extract(epoch from ends_at - moment)
                    )::integer)
                );

            end if;

        end if;

        position := position + 1;

    end loop;

    return null;

end;
$$;

revoke all on function public.hit_rate_limits(jsonb, boolean)
from public, anon, authenticated;

grant execute on function public.hit_rate_limits(jsonb, boolean)
to service_role;


-- =========================================
-- AI SPEND CAP
-- =========================================
-- A business's own daily allowance of AI tokens.
-- Empty means the deployment's default applies
-- (CORESTORE_DAILY_TOKEN_CAP_PER_BUSINESS).
-- Set by the operator, not from the dashboard.

alter table public.businesses
add column daily_ai_token_cap integer
    check (daily_ai_token_cap is null or daily_ai_token_cap > 0);


-- What each business has used each day (UTC).
-- Holds counts only: no customer text.

create table public.ai_usage_daily (
    business_id uuid not null
        references public.businesses(id) on delete cascade,

    day date not null,

    -- AI requests allowed, and refused by the cap.
    requests integer not null default 0 check (requests >= 0),

    refused integer not null default 0 check (refused >= 0),

    -- Set aside for requests still being answered.
    reserved_tokens bigint not null default 0
        check (reserved_tokens >= 0),

    -- Used by requests that have finished.
    used_tokens bigint not null default 0
        check (used_tokens >= 0),

    warned_at timestamptz,

    capped_at timestamptz,

    primary key (business_id, day)
);

create index ai_usage_daily_day_idx
on public.ai_usage_daily (day);

alter table public.ai_usage_daily enable row level security;

revoke all on table public.ai_usage_daily
from public, anon, authenticated;

grant select, insert, update, delete
on public.ai_usage_daily
to service_role;


-- Set aside tokens for one AI request, if today's
-- allowances have room.
--
-- business_cap: the default daily allowance for a
--   business (its own setting wins when it has one).
-- deployment_cap: the daily allowance for every
--   business together. Null means no such limit.
-- reserve_tokens: the most one request may use.
--
-- Returns {"allowed", "reason", "used", "cap"}.
-- reason is "business" or "deployment" when
-- refused. Reservations are made one at a time, so
-- requests arriving together cannot each take the
-- last of the allowance.
--
-- The first time a business passes 80% of its
-- allowance, and the first time it is refused, is
-- written to its activity log.

create function public.reserve_ai_request(
    target_business uuid,
    business_cap integer,
    deployment_cap bigint,
    reserve_tokens integer
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    today date := (now() at time zone 'utc')::date;
    own_cap bigint;
    usage public.ai_usage_daily;
    committed bigint;
    everyone bigint;
    refusal text;
begin

    if business_cap is null or business_cap < 1
        or reserve_tokens is null or reserve_tokens < 1
        or (deployment_cap is not null and deployment_cap < 1)
    then
        raise exception 'Invalid allowance.' using errcode = '22023';
    end if;

    select coalesce(b.daily_ai_token_cap, business_cap)
    into own_cap
    from public.businesses b
    where b.id = target_business;

    if not found then
        raise exception 'Business not found.' using errcode = 'CS404';
    end if;

    -- One reservation at a time for the day.
    perform pg_advisory_xact_lock(
        hashtextextended('corestore.ai_usage.' || today::text, 0)
    );

    insert into public.ai_usage_daily (business_id, day)
    values (target_business, today)
    on conflict (business_id, day) do nothing;

    select * into usage
    from public.ai_usage_daily u
    where u.business_id = target_business and u.day = today
    for update;

    committed := usage.used_tokens + usage.reserved_tokens;

    if committed + reserve_tokens > own_cap then

        refusal := 'business';

    elsif deployment_cap is not null then

        select coalesce(sum(u.used_tokens + u.reserved_tokens), 0)
        into everyone
        from public.ai_usage_daily u
        where u.day = today;

        if everyone + reserve_tokens > deployment_cap then
            refusal := 'deployment';
        end if;

    end if;

    if refusal is not null then

        update public.ai_usage_daily u
        set refused = u.refused + 1,
            capped_at = coalesce(u.capped_at, now())
        where u.business_id = target_business and u.day = today;

        if usage.capped_at is null then

            perform public.record_audit(
                target_business, 'usage.cap_reached', 'business',
                target_business,
                jsonb_build_object('scope', refusal),
                'backend'
            );

        end if;

        return jsonb_build_object(
            'allowed', false,
            'reason', refusal,
            'used', committed,
            'cap', own_cap
        );

    end if;

    update public.ai_usage_daily u
    set requests = u.requests + 1,
        reserved_tokens = u.reserved_tokens + reserve_tokens,
        warned_at = case
            when u.warned_at is null
                and (committed + reserve_tokens) * 5 >= own_cap * 4
                then now()
            else u.warned_at
        end
    where u.business_id = target_business and u.day = today;

    if usage.warned_at is null
        and (committed + reserve_tokens) * 5 >= own_cap * 4
    then

        perform public.record_audit(
            target_business, 'usage.cap_warning', 'business',
            target_business,
            jsonb_build_object('percent', 80),
            'backend'
        );

    end if;

    return jsonb_build_object(
        'allowed', true,
        'reason', null,
        'used', committed + reserve_tokens,
        'cap', own_cap
    );

end;
$$;

revoke all on function public.reserve_ai_request(
    uuid, integer, bigint, integer
) from public, anon, authenticated;

grant execute on function public.reserve_ai_request(
    uuid, integer, bigint, integer
) to service_role;


-- Replace a reservation with what the request
-- really used. used_tokens null means it is not
-- known: the whole reservation then counts as used.
-- reserved_on is the day the reservation was made.

create function public.settle_ai_request(
    target_business uuid,
    reserved_on date,
    reserve_tokens integer,
    actual_tokens integer
)
returns void
language plpgsql
security invoker
set search_path = ''
as $$
begin

    if reserve_tokens is null or reserve_tokens < 1
        or (actual_tokens is not null and actual_tokens < 0)
    then
        raise exception 'Invalid settlement.' using errcode = '22023';
    end if;

    update public.ai_usage_daily u
    set reserved_tokens = greatest(0, u.reserved_tokens - reserve_tokens),
        used_tokens = u.used_tokens
            + coalesce(actual_tokens, reserve_tokens)
    where u.business_id = target_business and u.day = reserved_on;

end;
$$;

revoke all on function public.settle_ai_request(
    uuid, date, integer, integer
) from public, anon, authenticated;

grant execute on function public.settle_ai_request(
    uuid, date, integer, integer
) to service_role;


-- =========================================
-- CLEAN-UP
-- =========================================
-- Run once a day by the backend, with the other
-- clean-ups. Finished rate limit windows are
-- removed after a day, daily usage after 400 days.
-- A reservation left behind by a request that
-- never finished is counted as used the next day.

create function public.purge_operational_records()
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    counters integer;
    usage_days integer;
begin

    delete from public.rate_limit_counters c
    where c.expires_at < now() - interval '1 day';

    get diagnostics counters = row_count;

    delete from public.ai_usage_daily u
    where u.day < (now() at time zone 'utc')::date - 400;

    get diagnostics usage_days = row_count;

    update public.ai_usage_daily u
    set used_tokens = u.used_tokens + u.reserved_tokens,
        reserved_tokens = 0
    where u.reserved_tokens > 0
      and u.day < (now() at time zone 'utc')::date;

    return jsonb_build_object(
        'rate_limit_counters', counters,
        'ai_usage_days', usage_days
    );

end;
$$;

revoke all on function public.purge_operational_records()
from public, anon, authenticated;

grant execute on function public.purge_operational_records()
to service_role;
