-- =========================================
-- CORESTORE SUPPORT
-- Migration 011: Owner Command Center (v0.7 step 5)
-- =========================================
--
-- 1. Lead outcomes: a lead ends as won (with an
--    optional value), lost (with a reason) or
--    "closed, outcome not recorded". The old status
--    "closed" becomes the last of these.
--
-- 2. Leads and tickets can be assigned to a member.
--
-- 3. Every lead has an activity history. Status
--    changes, assignments and reopenings are written
--    by the database, so they cannot be skipped.
--    Members add notes and contact attempts.
--
-- 4. Leads, tickets and tasks carry a version number
--    that goes up with every change. An edit names
--    the version it was based on, so two people
--    cannot silently overwrite each other.
--
-- 5. Lists are read a page at a time.
--
-- 6. Metrics for a date range, in the business's
--    timezone, with their denominators.


-- =========================================
-- BUSINESSES: CURRENCY
-- =========================================
-- The currency won amounts are entered in.

alter table public.businesses
    add column currency text not null default 'USD'
        check (currency ~ '^[A-Z]{3}$');

grant update (currency)
on public.businesses
to authenticated, service_role;


-- =========================================
-- LEADS: OUTCOME, ASSIGNEE, VERSION
-- =========================================

alter table public.leads drop constraint leads_status_check;

-- Nobody recorded how these ended. They are never
-- counted as won.
update public.leads set status = 'closed_unknown' where status = 'closed';

alter table public.leads

    add constraint leads_status_check check (
        status in (
            'new', 'contacted', 'qualified',
            'won', 'lost', 'closed_unknown'
        )
    ),

    add column assignee_id uuid
        references auth.users(id) on delete set null,

    add column updated_at timestamptz not null default now(),

    add column version integer not null default 1,

    -- Why it was lost, or a remark on a win
    add column outcome_reason text
        check (char_length(outcome_reason) between 1 and 500),

    -- Set by the database when the lead is closed
    add column closed_at timestamptz,

    -- Entered by staff, in the currency's smallest
    -- unit (cents). Null = not entered.
    add column won_value_minor bigint
        check (won_value_minor between 0 and 9999999999999),

    add column currency text check (currency ~ '^[A-Z]{3}$'),

    add constraint leads_value_only_when_won
        check (won_value_minor is null or status = 'won'),

    add constraint leads_value_has_currency
        check ((won_value_minor is null) = (currency is null)),

    add constraint leads_lost_has_reason
        check (status <> 'lost' or outcome_reason is not null);

create index leads_business_status_idx
on public.leads (business_id, status);


-- =========================================
-- TICKETS AND TASKS: ASSIGNEE, VERSION
-- =========================================

alter table public.support_tickets

    add column assignee_id uuid
        references auth.users(id) on delete set null,

    add column updated_at timestamptz not null default now(),

    add column version integer not null default 1,

    add column resolved_at timestamptz;

alter table public.tasks
    add column version integer not null default 1;


-- Members may change these columns, and nothing
-- else. Versions, timestamps and the currency are
-- set by the database.

grant update (assignee_id, outcome_reason, won_value_minor)
on public.leads
to authenticated;

grant update (assignee_id)
on public.support_tickets
to authenticated;


-- =========================================
-- LEAD ACTIVITIES
-- =========================================
-- The history of a lead. Rows are never changed.
-- Deleted with the lead.

create table public.lead_activities (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null,

    lead_id uuid not null,

    type text not null
        check (
            type in (
                'created', 'status_changed', 'reopened', 'assigned',
                'priority_overridden', 'note', 'contact_attempt'
            )
        ),

    -- Null = the customer or the system
    actor_id uuid
        references auth.users(id) on delete set null,

    note text check (char_length(note) between 1 and 1000),

    -- For example {"from": "new", "to": "contacted"}
    metadata jsonb not null default '{}'::jsonb
        check (jsonb_typeof(metadata) = 'object'),

    occurred_at timestamptz not null default now(),

    foreign key (business_id, lead_id)
        references public.leads (business_id, id)
        on delete cascade
);

create index lead_activities_lead_idx
on public.lead_activities (lead_id, occurred_at);

alter table public.lead_activities enable row level security;

revoke all on table public.lead_activities
from public, anon, authenticated;

grant select, insert on public.lead_activities to service_role;

grant select on public.lead_activities to authenticated;

grant insert (business_id, lead_id, type, note, actor_id)
on public.lead_activities
to authenticated;

create policy "Members read lead activities"
on public.lead_activities for select to authenticated
using (public.is_business_member(business_id));

-- Members add notes and contact attempts, in their
-- own name. Everything else is written by triggers.
create policy "Members add notes"
on public.lead_activities for insert to authenticated
with check (
    public.is_business_member(business_id)
    and actor_id = (select auth.uid())
    and type in ('note', 'contact_attempt')
    and note is not null
);


-- =========================================
-- LEADS: WHAT HAPPENS ON EVERY CHANGE
-- =========================================

create function public.leads_before_update()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    acting uuid := (select auth.uid());
    closed text[] := array['won', 'lost', 'closed_unknown'];
begin

    new.version := old.version + 1;

    new.updated_at := now();

    -- An assignee must belong to the business.
    if new.assignee_id is distinct from old.assignee_id then

        if new.assignee_id is not null and not exists (
            select 1
            from public.business_members m
            where m.business_id = new.business_id
              and m.user_id = new.assignee_id
        ) then

            raise exception using
                errcode = '23514',
                message = 'The assignee is not a member of this business.';

        end if;

        insert into public.lead_activities (
            business_id, lead_id, type, actor_id, metadata
        )
        values (
            new.business_id, new.id, 'assigned', acting,
            jsonb_build_object('to', new.assignee_id)
        );

    end if;

    if new.status is distinct from old.status then

        if old.status = any (closed) and not new.status = any (closed) then

            -- Reopening: owners and administrators
            -- only, with a reason. The reason is kept
            -- in the history, not on the lead.
            if acting is not null and not public.has_business_role(
                new.business_id, array['owner', 'admin']
            ) then

                raise exception using
                    errcode = '42501',
                    message = 'Only owners and administrators can reopen a closed lead.';

            end if;

            if new.outcome_reason is null
               or new.outcome_reason is not distinct from old.outcome_reason
            then

                raise exception using
                    errcode = '23514',
                    message = 'Reopening a lead needs a reason.';

            end if;

            insert into public.lead_activities (
                business_id, lead_id, type, actor_id, note, metadata
            )
            values (
                new.business_id, new.id, 'reopened', acting,
                new.outcome_reason,
                jsonb_build_object('from', old.status, 'to', new.status)
            );

            new.outcome_reason := null;

        else

            insert into public.lead_activities (
                business_id, lead_id, type, actor_id, note, metadata
            )
            values (
                new.business_id, new.id, 'status_changed', acting,
                case when new.status = any (closed)
                     then new.outcome_reason end,
                jsonb_build_object('from', old.status, 'to', new.status)
            );

        end if;

        new.closed_at := case
            when new.status = any (closed) then now()
        end;

    end if;

    -- An open lead has no outcome.
    if not new.status = any (closed) then
        new.outcome_reason := null;
    end if;

    if new.status <> 'won' then

        new.won_value_minor := null;

        new.currency := null;

    elsif new.won_value_minor is null then

        new.currency := null;

    else

        -- Amounts are in the business's currency.
        new.currency := coalesce(
            old.currency,
            (select b.currency from public.businesses b
             where b.id = new.business_id)
        );

    end if;

    return new;

end;
$$;

create trigger leads_before_update
before update on public.leads
for each row execute function public.leads_before_update();


create function public.record_lead_created()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    insert into public.lead_activities (
        business_id, lead_id, type, metadata, occurred_at
    )
    values (
        new.business_id, new.id, 'created',
        jsonb_build_object('source', new.source),
        new.created_at
    );

    return new;

end;
$$;

create trigger leads_record_created
after insert on public.leads
for each row execute function public.record_lead_created();


create function public.record_priority_override()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    insert into public.lead_activities (
        business_id, lead_id, type, actor_id, note, metadata
    )
    values (
        new.business_id, new.lead_id, 'priority_overridden',
        (select auth.uid()), new.override_reason,
        jsonb_build_object('priority', new.override_priority)
    );

    return new;

end;
$$;

create trigger lead_qualifications_record_override
after update of override_priority on public.lead_qualifications
for each row
when (old.override_priority is distinct from new.override_priority)
execute function public.record_priority_override();


-- =========================================
-- TICKETS AND TASKS: VERSION ON EVERY CHANGE
-- =========================================

create function public.support_tickets_before_update()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    new.version := old.version + 1;

    new.updated_at := now();

    if new.assignee_id is distinct from old.assignee_id
       and new.assignee_id is not null
       and not exists (
           select 1
           from public.business_members m
           where m.business_id = new.business_id
             and m.user_id = new.assignee_id
       )
    then

        raise exception using
            errcode = '23514',
            message = 'The assignee is not a member of this business.';

    end if;

    if new.status is distinct from old.status then

        new.resolved_at := case
            when new.status = 'resolved' then now()
        end;

    end if;

    return new;

end;
$$;

create trigger support_tickets_before_update
before update on public.support_tickets
for each row execute function public.support_tickets_before_update();


-- Replaces the function from migration 009: the
-- version now goes up as well.

create or replace function public.tasks_before_update()
returns trigger
language plpgsql
set search_path = ''
as $$
begin

    new.version := old.version + 1;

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


-- =========================================
-- CONVERSATION COUNTS
-- =========================================
-- Conversations are deleted after 24 hours, so what
-- the metrics need is kept here: when a conversation
-- started, when the visitor first wrote, and when a
-- lead came out of it. No text and no identity.

create table public.conversation_stats (
    conversation_id uuid primary key,

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    started_at timestamptz not null default now(),

    engaged_at timestamptz,

    lead_at timestamptz
);

create index conversation_stats_business_idx
on public.conversation_stats (business_id, started_at);

alter table public.conversation_stats enable row level security;

revoke all on table public.conversation_stats
from public, anon, authenticated;

grant select on public.conversation_stats to service_role;


create function public.count_conversation()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    if tg_table_name = 'conversations' then

        insert into public.conversation_stats (
            conversation_id, business_id, started_at
        )
        values (new.id, new.business_id, now())
        on conflict do nothing;

    elsif tg_table_name = 'conversation_messages' then

        update public.conversation_stats s
        set engaged_at = now()
        where s.conversation_id = new.conversation_id
          and s.engaged_at is null;

    else

        update public.conversation_stats s
        set lead_at = now()
        where s.conversation_id = new.conversation_id
          and s.lead_at is null;

    end if;

    return new;

end;
$$;

create trigger conversations_count
after insert on public.conversations
for each row execute function public.count_conversation();

create trigger conversation_messages_count
after insert on public.conversation_messages
for each row
when (new.role = 'customer')
execute function public.count_conversation();

create trigger leads_count_conversation
after insert on public.leads
for each row
when (new.conversation_id is not null)
execute function public.count_conversation();


-- =========================================
-- PAGED LISTS
-- =========================================
-- Newest first. Pass the created_at and id of the
-- last row to get the next page. One row more than
-- page_size is returned when there is a next page.
-- Run with the caller's own rights, so row-level
-- security applies.

create function public.list_leads_page(
    target_business uuid,
    page_size integer,
    before_created timestamptz,
    before_id uuid,
    only_status text
)
returns setof public.leads
language sql
stable
security invoker
set search_path = ''
as $$
    select l.*
    from public.leads l
    where l.business_id = target_business
      and (only_status is null or l.status = only_status)
      and (
          before_created is null
          or (l.created_at, l.id) < (before_created, before_id)
      )
    order by l.created_at desc, l.id desc
    limit least(greatest(coalesce(page_size, 25), 1), 100) + 1;
$$;

create function public.list_tickets_page(
    target_business uuid,
    page_size integer,
    before_created timestamptz,
    before_id uuid,
    only_status text
)
returns setof public.support_tickets
language sql
stable
security invoker
set search_path = ''
as $$
    select t.*
    from public.support_tickets t
    where t.business_id = target_business
      and (only_status is null or t.status = only_status)
      and (
          before_created is null
          or (t.created_at, t.id) < (before_created, before_id)
      )
    order by t.created_at desc, t.id desc
    limit least(greatest(coalesce(page_size, 25), 1), 100) + 1;
$$;


-- =========================================
-- MEMBERS OF A BUSINESS
-- =========================================
-- For choosing an assignee. Members see the other
-- members of their own business.

create function public.business_member_list(target_business uuid)
returns table (user_id uuid, email text, role text)
language sql
stable
security definer
set search_path = ''
as $$
    select m.user_id, u.email::text, m.role
    from public.business_members m
    join auth.users u on u.id = m.user_id
    where m.business_id = target_business
    order by u.email;
$$;

create function public.list_business_members(target_business uuid)
returns table (user_id uuid, email text, role text)
language plpgsql
stable
security definer
set search_path = ''
as $$
begin

    if not public.is_business_member(target_business) then
        return;
    end if;

    return query
    select * from public.business_member_list(target_business);

end;
$$;


-- =========================================
-- METRICS
-- =========================================
-- For the days from_date to to_date inclusive, in
-- the business's timezone.
--
-- Leads, tickets and alerts are counted by when they
-- were created. A lead's status, outcome and first
-- response are as they stand now. Open and overdue
-- tasks are as of now, whatever the dates.
--
-- Every rate is given as two numbers, so the reader
-- can see what it is out of.

create function public.business_metrics_data(
    target_business uuid,
    from_date date,
    to_date date
)
returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
    zone text;
    range_start timestamptz;
    range_end timestamptz;
begin

    select b.timezone into zone
    from public.businesses b
    where b.id = target_business;

    if not found then
        return null;
    end if;

    range_start := from_date::timestamp at time zone zone;

    range_end := (to_date + 1)::timestamp at time zone zone;

    return jsonb_build_object(

        'from', from_date,
        'to', to_date,
        'timezone', zone,
        'generated_at', now(),

        'conversations', (
            select jsonb_build_object(
                'started', count(*),
                'engaged', count(s.engaged_at),
                'with_lead', count(s.lead_at)
            )
            from public.conversation_stats s
            where s.business_id = target_business
              and s.started_at >= range_start
              and s.started_at < range_end
        ),

        'leads', (
            select jsonb_build_object(
                'created', count(*),
                'from_assistant', count(*) filter (
                    where l.source = 'assistant_callback'
                ),
                'open', count(*) filter (
                    where l.status in ('new', 'contacted', 'qualified')
                ),
                'won', count(*) filter (where l.status = 'won'),
                'lost', count(*) filter (where l.status = 'lost'),
                'closed_unknown', count(*) filter (
                    where l.status = 'closed_unknown'
                ),
                -- Counted separately: by the rules, and
                -- by a person.
                'qualified_by_rules', count(*) filter (
                    where q.priority in ('high', 'medium')
                ),
                'qualified_by_staff', count(*) filter (
                    where l.status in ('qualified', 'won')
                ),
                'won_without_value', count(*) filter (
                    where l.status = 'won' and l.won_value_minor is null
                )
            )
            from public.leads l
            left join public.lead_qualifications q on q.lead_id = l.id
            where l.business_id = target_business
              and l.created_at >= range_start
              and l.created_at < range_end
        ),

        -- One entry per currency. Entered by staff.
        'won_value', (
            select coalesce(
                jsonb_agg(
                    jsonb_build_object(
                        'currency', totals.currency,
                        'total_minor', totals.total_minor,
                        'leads', totals.leads
                    )
                    order by totals.currency
                ),
                '[]'::jsonb
            )
            from (
                select l.currency,
                       sum(l.won_value_minor) as total_minor,
                       count(*) as leads
                from public.leads l
                where l.business_id = target_business
                  and l.created_at >= range_start
                  and l.created_at < range_end
                  and l.status = 'won'
                  and l.won_value_minor is not null
                group by l.currency
            ) totals
        ),

        -- First response: the first time staff logged
        -- a contact attempt or moved the lead off "new".
        'first_response', (
            select jsonb_build_object(
                'responded', count(r.first_at),
                'not_yet', count(*) - count(r.first_at),
                'median_seconds', round(
                    (percentile_cont(0.5) within group (
                        order by extract(epoch from (r.first_at - l.created_at))
                    ) filter (where r.first_at is not null))::numeric
                )
            )
            from public.leads l
            left join lateral (
                select min(a.occurred_at) as first_at
                from public.lead_activities a
                where a.lead_id = l.id
                  and (
                      a.type = 'contact_attempt'
                      or (
                          a.type = 'status_changed'
                          and a.metadata->>'from' = 'new'
                      )
                  )
            ) r on true
            where l.business_id = target_business
              and l.created_at >= range_start
              and l.created_at < range_end
        ),

        'tickets', (
            select jsonb_build_object(
                'created', count(*),
                'resolved', count(*) filter (where t.status = 'resolved'),
                'open', count(*) filter (where t.status <> 'resolved')
            )
            from public.support_tickets t
            where t.business_id = target_business
              and t.created_at >= range_start
              and t.created_at < range_end
        ),

        'alerts', (
            select jsonb_build_object(
                'created', count(*),
                'delivered', count(*) filter (where n.state = 'delivered'),
                'sent_unconfirmed', count(*) filter (
                    where n.state = 'accepted'
                ),
                'waiting', count(*) filter (
                    where n.state in ('queued', 'sending')
                ),
                'needs_review', count(*) filter (
                    where n.state in ('failed', 'bounced', 'unknown')
                )
            )
            from public.notifications n
            where n.business_id = target_business
              and n.created_at >= range_start
              and n.created_at < range_end
        ),

        -- As of now, whatever the dates.
        'tasks_now', (
            select jsonb_build_object(
                'open', count(*),
                'overdue', count(*) filter (where k.due_at < now())
            )
            from public.tasks k
            where k.business_id = target_business
              and k.status in ('pending', 'in_progress')
        )

    );

end;
$$;

create function public.business_metrics(
    target_business uuid,
    from_date date,
    to_date date
)
returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin

    if not public.is_business_member(target_business) then

        raise exception using
            errcode = '42501',
            message = 'Not a member of this business.';

    end if;

    return public.business_metrics_data(
        target_business, from_date, to_date
    );

end;
$$;


revoke execute on function
    public.leads_before_update(),
    public.record_lead_created(),
    public.record_priority_override(),
    public.support_tickets_before_update(),
    public.count_conversation(),
    public.list_leads_page(uuid, integer, timestamptz, uuid, text),
    public.list_tickets_page(uuid, integer, timestamptz, uuid, text),
    public.business_member_list(uuid),
    public.list_business_members(uuid),
    public.business_metrics_data(uuid, date, date),
    public.business_metrics(uuid, date, date)
from public, anon, authenticated;

grant execute on function
    public.list_leads_page(uuid, integer, timestamptz, uuid, text),
    public.list_tickets_page(uuid, integer, timestamptz, uuid, text)
to authenticated, service_role;

grant execute on function
    public.list_business_members(uuid),
    public.business_metrics(uuid, date, date)
to authenticated;

-- The backend's own key, for the development token.
grant execute on function
    public.business_member_list(uuid),
    public.business_metrics_data(uuid, date, date)
to service_role;
