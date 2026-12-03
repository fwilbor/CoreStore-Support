-- =========================================
-- CORESTORE SUPPORT
-- Migration 009: Owner Alerts and Follow-up Tasks
-- (v0.7 step 3)
-- =========================================
--
-- 1. When a lead or support ticket is saved, a
--    follow-up task and an owner alert are saved in
--    the same transaction, by triggers. If the lead
--    is not saved, neither are they. This covers
--    every way a lead or ticket is created.
--
-- 2. A task gets a due time from the lead's priority
--    and the business's working hours.
--
-- 3. Alerts are sent by a separate worker
--    (worker.py). It claims alerts with a lease, so
--    a crashed worker's alerts are picked up again.
--    Retries are limited. An alert holds no customer
--    details.
--
-- Alert states:
--   queued    waiting to be sent (or to be retried)
--   sending   claimed by a worker
--   accepted  the email provider took it
--   delivered the provider reports it delivered
--   bounced   the provider reports it bounced
--   failed    gave up: needs review
--   unknown   may or may not have been sent: needs
--             review


-- =========================================
-- BUSINESSES: ALERT SETTINGS
-- =========================================

alter table public.businesses

    -- Who receives alerts. Empty = the owners'
    -- sign-in email addresses.
    add column notification_emails text[] not null default '{}'
        check (cardinality(notification_emails) <= 10),

    -- Working hours used for task due times, in the
    -- business's timezone. Keys are weekdays, 1 =
    -- Monday to 7 = Sunday:
    --   {"1": ["09:00", "17:00"], "6": ["10:00", "14:00"]}
    -- Empty = Monday to Friday, 09:00 to 17:00.
    add column follow_up_hours jsonb not null default '{}'::jsonb
        check (jsonb_typeof(follow_up_hours) = 'object');

-- Owners and administrators may change these (the
-- update policy is in migration 005).
grant update (notification_emails, follow_up_hours)
on public.businesses
to authenticated, service_role;


-- =========================================
-- TASKS
-- =========================================
-- One follow-up per lead or ticket.

create table public.tasks (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null,

    lead_id uuid,

    ticket_id uuid,

    type text not null
        check (type in ('lead_follow_up', 'ticket_follow_up')),

    status text not null default 'pending'
        check (status in ('pending', 'in_progress', 'done', 'cancelled')),

    due_at timestamptz not null,

    -- Set by the database when the status becomes
    -- done (see tasks_before_update below).
    completed_at timestamptz,

    completed_by uuid
        references auth.users(id) on delete set null,

    created_at timestamptz not null default now(),

    updated_at timestamptz not null default now(),

    check (num_nonnulls(lead_id, ticket_id) = 1),

    check ((status = 'done') = (completed_at is not null)),

    foreign key (business_id, lead_id)
        references public.leads (business_id, id)
        on delete cascade,

    foreign key (business_id, ticket_id)
        references public.support_tickets (business_id, id)
        on delete cascade
);

create unique index tasks_lead_key
on public.tasks (lead_id) where lead_id is not null;

create unique index tasks_ticket_key
on public.tasks (ticket_id) where ticket_id is not null;

create index tasks_business_due_idx
on public.tasks (business_id, due_at);


-- =========================================
-- NOTIFICATIONS
-- =========================================
-- One owner alert per new lead or ticket. This table
-- is both the queue and the delivery record. It
-- holds identifiers only, never customer details.

create table public.notifications (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    event_type text not null
        check (event_type in ('lead_created', 'ticket_created')),

    lead_id uuid,

    ticket_id uuid,

    -- The same event can never be queued twice.
    dedupe_key text not null
        check (char_length(dedupe_key) between 1 and 100),

    channel text not null default 'email'
        check (channel in ('email')),

    state text not null default 'queued'
        check (
            state in (
                'queued', 'sending', 'accepted', 'delivered',
                'bounced', 'failed', 'unknown'
            )
        ),

    attempts integer not null default 0 check (attempts >= 0),

    max_attempts integer not null default 5
        check (max_attempts between 1 and 10),

    next_attempt_at timestamptz not null default now(),

    -- Held by the worker that is sending this alert.
    lease_token uuid,

    lease_expires_at timestamptz,

    first_attempt_at timestamptz,

    provider_message_id text
        check (char_length(provider_message_id) <= 200),

    -- A short code, never the provider's full message.
    error_code text check (char_length(error_code) <= 100),

    recipient_count integer check (recipient_count >= 0),

    -- A person asking to send it again
    manual_retries integer not null default 0,

    retried_by uuid
        references auth.users(id) on delete set null,

    retried_at timestamptz,

    created_at timestamptz not null default now(),

    accepted_at timestamptz,

    delivered_at timestamptz,

    updated_at timestamptz not null default now(),

    check (num_nonnulls(lead_id, ticket_id) = 1),

    unique (business_id, dedupe_key),

    foreign key (business_id, lead_id)
        references public.leads (business_id, id)
        on delete cascade,

    foreign key (business_id, ticket_id)
        references public.support_tickets (business_id, id)
        on delete cascade
);

create index notifications_queue_idx
on public.notifications (next_attempt_at)
where state in ('queued', 'sending');

create index notifications_business_created_idx
on public.notifications (business_id, created_at desc);

create index notifications_provider_message_idx
on public.notifications (provider_message_id)
where provider_message_id is not null;


-- =========================================
-- SECURITY
-- =========================================

alter table public.tasks enable row level security;

alter table public.notifications enable row level security;

revoke all on table public.tasks, public.notifications
from public, anon, authenticated;

grant select, insert, update on public.tasks to service_role;

grant select, insert, update on public.notifications to service_role;


-- Members read their business's tasks and may change
-- a task's status, and nothing else.

grant select on public.tasks to authenticated;

grant update (status) on public.tasks to authenticated;

create policy "Members read tasks"
on public.tasks for select to authenticated
using (public.is_business_member(business_id));

create policy "Members update tasks"
on public.tasks for update to authenticated
using (public.is_business_member(business_id))
with check (public.is_business_member(business_id));


-- Members read delivery records. Only the worker
-- changes them; a retry goes through
-- retry_notification below.

grant select on public.notifications to authenticated;

create policy "Members read notifications"
on public.notifications for select to authenticated
using (public.is_business_member(business_id));


-- =========================================
-- TASK DUE TIME
-- =========================================
-- "work_minutes" of working time after "starting",
-- counted inside the business's working hours and
-- timezone. For example 60 working minutes from
-- Friday 16:30 is Monday 09:30.
--
-- Never fails: if the hours cannot be read, the
-- minutes are simply added to the starting time.

create function public.follow_up_due_at(
    target_business uuid,
    starting timestamptz,
    work_minutes integer
)
returns timestamptz
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
    zone text;
    hours jsonb;
    local_time timestamp;
    day_hours jsonb;
    opens timestamp;
    closes timestamp;
    begins timestamp;
    available integer;
    remaining integer := greatest(coalesce(work_minutes, 0), 0);
begin

    select b.timezone, b.follow_up_hours into zone, hours
    from public.businesses b
    where b.id = target_business;

    if not found then
        return starting + make_interval(mins => remaining);
    end if;

    if hours = '{}'::jsonb then

        hours := '{
            "1": ["09:00", "17:00"], "2": ["09:00", "17:00"],
            "3": ["09:00", "17:00"], "4": ["09:00", "17:00"],
            "5": ["09:00", "17:00"]
        }'::jsonb;

    end if;

    local_time := starting at time zone zone;

    for day in 1..14 loop

        day_hours := hours -> (extract(isodow from local_time)::integer)::text;

        if jsonb_typeof(day_hours) = 'array'
           and jsonb_array_length(day_hours) = 2
        then

            opens := local_time::date + (day_hours->>0)::time;

            closes := local_time::date + (day_hours->>1)::time;

            begins := greatest(local_time, opens);

            if begins < closes then

                available := floor(
                    extract(epoch from (closes - begins)) / 60
                );

                if remaining <= available then

                    return (begins + make_interval(mins => remaining))
                        at time zone zone;

                end if;

                remaining := remaining - available;

            end if;

        end if;

        local_time := (local_time::date + 1)::timestamp;

    end loop;

    -- No working hours in the next two weeks.
    return starting + make_interval(mins => greatest(coalesce(work_minutes, 0), 0));

exception
    when others then
        return starting + make_interval(mins => greatest(coalesce(work_minutes, 0), 0));

end;
$$;


-- Working minutes allowed before a follow-up is due.

create function public.follow_up_minutes(priority text)
returns integer
language sql
immutable
set search_path = ''
as $$
    select case priority
        when 'high' then 60
        when 'medium' then 240
        when 'low' then 480
        else 240
    end;
$$;


-- =========================================
-- TRIGGERS: TASK AND ALERT WITH EVERY LEAD AND TICKET
-- =========================================

create function public.enqueue_lead_follow_up()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    -- The due time is tightened when the lead's
    -- qualification is saved (see below).
    insert into public.tasks (business_id, lead_id, type, due_at)
    values (
        new.business_id, new.id, 'lead_follow_up',
        public.follow_up_due_at(
            new.business_id, new.created_at,
            public.follow_up_minutes('unassessed')
        )
    );

    insert into public.notifications (
        business_id, event_type, lead_id, dedupe_key
    )
    values (
        new.business_id, 'lead_created', new.id,
        'lead_created:' || new.id
    );

    return new;

end;
$$;

create trigger leads_enqueue_follow_up
after insert on public.leads
for each row execute function public.enqueue_lead_follow_up();


create function public.enqueue_ticket_follow_up()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    insert into public.tasks (business_id, ticket_id, type, due_at)
    values (
        new.business_id, new.id, 'ticket_follow_up',
        public.follow_up_due_at(
            new.business_id, new.created_at,
            public.follow_up_minutes('medium')
        )
    );

    insert into public.notifications (
        business_id, event_type, ticket_id, dedupe_key
    )
    values (
        new.business_id, 'ticket_created', new.id,
        'ticket_created:' || new.id
    );

    return new;

end;
$$;

create trigger support_tickets_enqueue_follow_up
after insert on public.support_tickets
for each row execute function public.enqueue_ticket_follow_up();


-- A lead's priority sets how soon its follow-up is due.

create function public.set_follow_up_due_from_priority()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    update public.tasks t
    set due_at = public.follow_up_due_at(
            new.business_id, t.created_at,
            public.follow_up_minutes(new.priority)
        )
    where t.lead_id = new.lead_id
      and t.status = 'pending';

    return new;

end;
$$;

create trigger lead_qualifications_set_follow_up_due
after insert on public.lead_qualifications
for each row execute function public.set_follow_up_due_from_priority();


-- Keeps completed_at, completed_by and updated_at
-- correct whoever changes the status.

create function public.tasks_before_update()
returns trigger
language plpgsql
set search_path = ''
as $$
begin

    new.updated_at := now();

    if new.status = 'done' and old.status <> 'done' then

        new.completed_at := now();

        new.completed_by := (select auth.uid());

    elsif new.status <> 'done' then

        new.completed_at := null;

        new.completed_by := null;

    end if;

    return new;

end;
$$;

create trigger tasks_before_update
before update on public.tasks
for each row execute function public.tasks_before_update();


-- Working a lead or ticket completes its follow-up:
-- a lead that is no longer "new", a ticket that is
-- no longer "open".

create function public.complete_follow_up_on_status()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    if tg_table_name = 'leads' then

        update public.tasks t
        set status = 'done'
        where t.lead_id = new.id
          and t.status in ('pending', 'in_progress');

    else

        update public.tasks t
        set status = 'done'
        where t.ticket_id = new.id
          and t.status in ('pending', 'in_progress');

    end if;

    return new;

end;
$$;

create trigger leads_complete_follow_up
after update of status on public.leads
for each row
when (old.status = 'new' and new.status <> 'new')
execute function public.complete_follow_up_on_status();

create trigger support_tickets_complete_follow_up
after update of status on public.support_tickets
for each row
when (old.status = 'open' and new.status <> 'open')
execute function public.complete_follow_up_on_status();


-- =========================================
-- WORKER: CLAIM ALERTS TO SEND
-- =========================================
-- Hands out up to batch_size alerts, each with a
-- lease. Two workers never get the same alert.
--
-- An alert whose worker stopped mid-send (its lease
-- ran out) is handed out again, with the same send
-- key, so the email provider can refuse a second
-- copy. It becomes "unknown" instead when it has
-- used all its attempts, or when its first attempt
-- was too long ago for the provider to still
-- recognise the key.

create function public.claim_notifications(
    batch_size integer,
    lease_seconds integer
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    claimed jsonb;
begin

    update public.notifications n
    set state = 'unknown',
        error_code = 'worker_stopped_mid_send',
        lease_token = null,
        lease_expires_at = null,
        updated_at = now()
    where n.state = 'sending'
      and n.lease_expires_at <= now()
      and (
          n.attempts >= n.max_attempts
          or n.first_attempt_at < now() - interval '23 hours'
      );

    with picked as (
        select n.id
        from public.notifications n
        where (n.state = 'queued' and n.next_attempt_at <= now())
           or (n.state = 'sending' and n.lease_expires_at <= now())
        order by n.next_attempt_at
        limit least(greatest(coalesce(batch_size, 1), 1), 50)
        for update skip locked
    ),
    leased as (
        update public.notifications n
        set state = 'sending',
            attempts = n.attempts + 1,
            lease_token = gen_random_uuid(),
            lease_expires_at = now() + make_interval(
                secs => greatest(coalesce(lease_seconds, 120), 30)
            ),
            first_attempt_at = coalesce(n.first_attempt_at, now()),
            updated_at = now()
        from picked
        where n.id = picked.id
        returning n.*
    )
    select coalesce(
        jsonb_agg(
            jsonb_build_object(
                'id', l.id,
                'lease_token', l.lease_token,
                'send_key', l.id || '/' || l.manual_retries,
                'attempt', l.attempts,
                'max_attempts', l.max_attempts,
                'event_type', l.event_type,
                'business_id', b.id,
                'business_name', b.name,
                'timezone', b.timezone,
                'created_at', l.created_at,
                'recipients', case
                    when cardinality(b.notification_emails) > 0
                        then to_jsonb(b.notification_emails)
                    else (
                        select coalesce(
                            jsonb_agg(u.email order by u.email),
                            '[]'::jsonb
                        )
                        from public.business_members m
                        join auth.users u on u.id = m.user_id
                        where m.business_id = b.id
                          and m.role = 'owner'
                          and u.email is not null
                    )
                end,
                'priority', (
                    select coalesce(q.override_priority, q.priority)
                    from public.lead_qualifications q
                    where q.lead_id = l.lead_id
                ),
                'due_at', (
                    select t.due_at
                    from public.tasks t
                    where (t.lead_id = l.lead_id)
                       or (t.ticket_id = l.ticket_id)
                )
            )
        ),
        '[]'::jsonb
    )
    into claimed
    from leased l
    join public.businesses b on b.id = l.business_id;

    return claimed;

end;
$$;


-- =========================================
-- WORKER: RECORD THE RESULT OF A SEND
-- =========================================
-- Only the worker holding the lease can record a
-- result. Outcomes:
--   accepted         the provider took the email
--   retry            not sent; try again later
--   retry_ambiguous  may have been sent (timed out);
--                    try again with the same key
--   failed           will never work as it is
--
-- Returns the alert's new state, or "lease_lost".
-- After max_attempts, "retry" becomes "failed" and
-- "retry_ambiguous" becomes "unknown".

create function public.complete_notification(
    target uuid,
    lease uuid,
    outcome text,
    provider_id text,
    error text,
    retry_seconds integer,
    recipients integer
)
returns text
language plpgsql
security definer
set search_path = ''
as $$
declare
    current public.notifications%rowtype;
    new_state text;
begin

    select * into current
    from public.notifications n
    where n.id = target
      and n.lease_token = lease
      and n.state = 'sending'
    for update;

    if not found then
        return 'lease_lost';
    end if;

    new_state := case
        when outcome = 'accepted' then 'accepted'
        when outcome = 'retry' then
            case when current.attempts >= current.max_attempts
                 then 'failed' else 'queued' end
        when outcome = 'retry_ambiguous' then
            case when current.attempts >= current.max_attempts
                 then 'unknown' else 'queued' end
        else 'failed'
    end;

    update public.notifications n
    set state = new_state,
        lease_token = null,
        lease_expires_at = null,
        provider_message_id = case
            when new_state = 'accepted' then left(provider_id, 200)
            else n.provider_message_id
        end,
        accepted_at = case
            when new_state = 'accepted' then now()
            else n.accepted_at
        end,
        recipient_count = coalesce(recipients, n.recipient_count),
        error_code = case
            when new_state = 'accepted' then null
            else left(coalesce(error, 'unknown_error'), 100)
        end,
        next_attempt_at = case
            when new_state = 'queued' then now() + make_interval(
                secs => greatest(coalesce(retry_seconds, 60), 1)
            )
            else n.next_attempt_at
        end,
        updated_at = now()
    where n.id = target;

    return new_state;

end;
$$;


-- =========================================
-- PROVIDER DELIVERY REPORTS
-- =========================================
-- Called when the email provider reports what
-- happened to an accepted email. Safe to repeat.
-- Returns true if an alert changed.

create function public.record_delivery_report(
    provider_id text,
    report text
)
returns boolean
language plpgsql
security definer
set search_path = ''
as $$
begin

    if report = 'delivered' then

        update public.notifications n
        set state = 'delivered',
            delivered_at = now(),
            updated_at = now()
        where n.provider_message_id = provider_id
          and n.state in ('accepted', 'unknown');

    elsif report = 'bounced' then

        update public.notifications n
        set state = 'bounced',
            error_code = 'bounced',
            updated_at = now()
        where n.provider_message_id = provider_id
          and n.state in ('accepted', 'delivered', 'unknown');

    else
        return false;
    end if;

    return found;

end;
$$;


-- =========================================
-- SEND AN ALERT AGAIN
-- =========================================
-- For owners and administrators, on an alert that
-- failed, bounced or is unknown. Records who asked.
-- An "unknown" alert may already have been sent, so
-- sending it again can produce a second email.

create function public.retry_notification(target uuid)
returns boolean
language plpgsql
security definer
set search_path = ''
as $$
begin

    update public.notifications n
    set state = 'queued',
        attempts = 0,
        manual_retries = n.manual_retries + 1,
        first_attempt_at = null,
        next_attempt_at = now(),
        error_code = null,
        retried_by = (select auth.uid()),
        retried_at = now(),
        updated_at = now()
    where n.id = target
      and n.state in ('failed', 'bounced', 'unknown')
      and public.has_business_role(
          n.business_id, array['owner', 'admin']
      );

    return found;

end;
$$;


revoke execute on function
    public.follow_up_due_at(uuid, timestamptz, integer),
    public.follow_up_minutes(text),
    public.enqueue_lead_follow_up(),
    public.enqueue_ticket_follow_up(),
    public.set_follow_up_due_from_priority(),
    public.tasks_before_update(),
    public.complete_follow_up_on_status(),
    public.claim_notifications(integer, integer),
    public.complete_notification(
        uuid, uuid, text, text, text, integer, integer
    ),
    public.record_delivery_report(text, text),
    public.retry_notification(uuid)
from public, anon, authenticated;

grant execute on function
    public.follow_up_due_at(uuid, timestamptz, integer),
    public.follow_up_minutes(text),
    public.claim_notifications(integer, integer),
    public.complete_notification(
        uuid, uuid, text, text, text, integer, integer
    ),
    public.record_delivery_report(text, text)
to service_role;

grant execute on function public.retry_notification(uuid)
to authenticated;
