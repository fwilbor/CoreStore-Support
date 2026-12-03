-- =========================================
-- CORESTORE SUPPORT
-- Migration 013: Team, Privacy Requests and
-- Audit Log (v0.7 step 7)
-- =========================================
--
-- 1. Audit log. Sensitive actions are written by
--    the database itself, so they cannot be skipped:
--    team changes, invitations, publishing knowledge,
--    deleting a customer's data, and changes to the
--    retention period, allowed websites and alert
--    recipients. Entries hold no customer details.
--
-- 2. Team. Owners invite people by email, change
--    roles and remove members. A business always
--    keeps at least one owner. An invitation becomes
--    a membership when the invited person signs in
--    with that (confirmed) email address.
--
-- 3. Privacy requests. A customer can ask a
--    business to delete their information. An owner
--    or administrator checks the request, then
--    approves or declines it. Approving deletes the
--    customer's leads, tickets and conversations and
--    with them any alert still waiting to be sent.


-- =========================================
-- AUDIT LOG
-- =========================================

create table public.audit_logs (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    -- Who did it. Empty for the backend's own key
    -- and for customers.
    actor_id uuid
        references auth.users(id) on delete set null,

    actor_type text not null
        check (actor_type in ('member', 'backend', 'customer')),

    -- For example member.removed
    action text not null
        check (char_length(action) between 1 and 60),

    object_type text
        check (char_length(object_type) <= 40),

    object_id uuid,

    -- Never customer details: roles, counts,
    -- references and before/after settings only.
    metadata jsonb not null default '{}'::jsonb
        check (jsonb_typeof(metadata) = 'object'),

    created_at timestamptz not null default clock_timestamp()
);

create index audit_logs_business_idx
on public.audit_logs (business_id, created_at desc);

alter table public.audit_logs
enable row level security;

revoke all on table public.audit_logs
from public, anon, authenticated;

-- Nobody edits or deletes entries through the API.
-- The clean-up below removes them after a year.
grant select on public.audit_logs to service_role;

grant select on public.audit_logs to authenticated;

create policy "Owners and admins read the audit log"
on public.audit_logs
for select
to authenticated
using (public.has_business_role(business_id, array['owner', 'admin']));


-- Used by the triggers and functions below only.
create function public.record_audit(
    target_business uuid,
    audit_action text,
    audit_object_type text,
    audit_object uuid,
    audit_metadata jsonb,
    audit_actor_type text default null
)
returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
    acting uuid := (select auth.uid());
begin

    -- Nothing to record against a business that is
    -- itself being deleted.
    if not exists (
        select 1 from public.businesses b where b.id = target_business
    ) then
        return;
    end if;

    insert into public.audit_logs (
        business_id, actor_id, actor_type,
        action, object_type, object_id, metadata
    )
    values (
        target_business,
        case when audit_actor_type = 'customer' then null else acting end,
        coalesce(
            audit_actor_type,
            case when acting is null then 'backend' else 'member' end
        ),
        audit_action, audit_object_type, audit_object,
        coalesce(audit_metadata, '{}'::jsonb)
    );

end;
$$;

revoke execute on function
    public.record_audit(uuid, text, text, uuid, jsonb, text)
from public, anon, authenticated, service_role;


-- =========================================
-- TEAM: ROLES AND REMOVAL
-- =========================================
-- Owners manage members. Nobody adds a member
-- directly: a membership comes from an accepted
-- invitation (below), or from the backend's key.

grant update (role), delete
on public.business_members
to authenticated;

create policy "Owners read their business's memberships"
on public.business_members
for select
to authenticated
using (public.has_business_role(business_id, array['owner']));

create policy "Owners change member roles"
on public.business_members
for update
to authenticated
using (public.has_business_role(business_id, array['owner']))
with check (public.has_business_role(business_id, array['owner']));

create policy "Owners remove members"
on public.business_members
for delete
to authenticated
using (public.has_business_role(business_id, array['owner']));


-- A business keeps at least one owner. Error code
-- CSOWN: this change would leave it with none.

create function public.business_members_guard()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    if tg_op = 'UPDATE' then

        new.business_id := old.business_id;
        new.user_id := old.user_id;
        new.created_at := old.created_at;

        if new.role = old.role then
            return new;
        end if;

    end if;

    if old.role = 'owner' then

        -- One change at a time per business, so two
        -- owners cannot remove each other at once.
        perform 1
        from public.businesses b
        where b.id = old.business_id
        for update;

        -- The business itself is being deleted.
        if not found then
            return case tg_op when 'DELETE' then old else new end;
        end if;

        if not exists (
            select 1
            from public.business_members m
            where m.business_id = old.business_id
              and m.role = 'owner'
              and m.user_id <> old.user_id
        ) then

            raise exception 'A business needs at least one owner.'
                using errcode = 'CSOWN';

        end if;

    end if;

    return case tg_op when 'DELETE' then old else new end;

end;
$$;

create function public.business_members_after_change()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    if tg_op = 'INSERT' then

        perform public.record_audit(
            new.business_id, 'member.added', 'member', new.user_id,
            jsonb_build_object('role', new.role)
        );

        return new;

    end if;

    if tg_op = 'UPDATE' then

        if new.role <> old.role then

            perform public.record_audit(
                new.business_id, 'member.role_changed', 'member', new.user_id,
                jsonb_build_object('from', old.role, 'to', new.role)
            );

        end if;

        return new;

    end if;

    -- Removed: nothing stays assigned to them.
    update public.leads
    set assignee_id = null
    where business_id = old.business_id
      and assignee_id = old.user_id;

    update public.support_tickets
    set assignee_id = null
    where business_id = old.business_id
      and assignee_id = old.user_id;

    perform public.record_audit(
        old.business_id, 'member.removed', 'member', old.user_id,
        jsonb_build_object('role', old.role)
    );

    return old;

end;
$$;

revoke execute on function
    public.business_members_guard(),
    public.business_members_after_change()
from public, anon, authenticated;

create trigger business_members_guard
before update or delete on public.business_members
for each row
execute function public.business_members_guard();

create trigger business_members_after_change
after insert or update or delete on public.business_members
for each row
execute function public.business_members_after_change();


-- =========================================
-- TEAM: INVITATIONS
-- =========================================

create table public.business_invitations (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    -- Lower case. Set by the database.
    email text not null
        check (char_length(email) between 3 and 254),

    role text not null default 'agent'
        check (role in ('owner', 'admin', 'agent')),

    status text not null default 'pending'
        check (status in ('pending', 'accepted', 'revoked', 'expired')),

    invited_by uuid
        references auth.users(id) on delete set null,

    accepted_by uuid
        references auth.users(id) on delete set null,

    created_at timestamptz not null default now(),

    expires_at timestamptz not null
        default (now() + interval '7 days'),

    -- When it stopped being pending
    closed_at timestamptz
);

-- One open invitation per person per business.
create unique index business_invitations_pending_idx
on public.business_invitations (business_id, email)
where status = 'pending';

create index business_invitations_email_idx
on public.business_invitations (email)
where status = 'pending';


-- Error codes: CSMEM the person is already a
-- member, CSLIM too many invitations are waiting.

create function public.business_invitations_before_insert()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    new.email := lower(btrim(new.email));

    if new.email !~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$' then

        raise exception 'That is not an email address.'
            using errcode = '23514';

    end if;

    new.status := 'pending';
    new.invited_by := (select auth.uid());
    new.accepted_by := null;
    new.created_at := now();
    new.expires_at := now() + interval '7 days';
    new.closed_at := null;

    -- An invitation that ran out makes way for a new one.
    update public.business_invitations i
    set status = 'expired'
    where i.business_id = new.business_id
      and i.email = new.email
      and i.status = 'pending'
      and i.expires_at <= now();

    if exists (
        select 1
        from public.business_members m
        join auth.users u on u.id = m.user_id
        where m.business_id = new.business_id
          and lower(u.email) = new.email
    ) then

        raise exception 'That person is already a member.'
            using errcode = 'CSMEM';

    end if;

    if (
        select count(*)
        from public.business_invitations i
        where i.business_id = new.business_id
          and i.status = 'pending'
    ) >= 25 then

        raise exception 'Too many invitations are waiting.'
            using errcode = 'CSLIM';

    end if;

    return new;

end;
$$;


-- Runs with the caller's own rights, so that it can
-- tell a signed-in user from the database's own
-- functions. A signed-in owner may only revoke.

create function public.business_invitations_before_update()
returns trigger
language plpgsql
set search_path = ''
as $$
begin

    new.business_id := old.business_id;
    new.email := old.email;
    new.role := old.role;
    new.invited_by := old.invited_by;
    new.created_at := old.created_at;

    if new.status = old.status then
        return new;
    end if;

    if old.status <> 'pending' then

        raise exception 'This invitation is closed.'
            using errcode = '23514';

    end if;

    if current_user = 'authenticated' and new.status <> 'revoked' then

        raise exception 'An invitation can only be revoked.'
            using errcode = '42501';

    end if;

    new.closed_at := now();

    return new;

end;
$$;

create function public.business_invitations_after_change()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    if tg_op = 'INSERT' then

        perform public.record_audit(
            new.business_id, 'invitation.created', 'invitation', new.id,
            jsonb_build_object('role', new.role)
        );

    elsif new.status <> old.status then

        perform public.record_audit(
            new.business_id, 'invitation.' || new.status, 'invitation', new.id,
            jsonb_build_object('role', new.role)
        );

    end if;

    return new;

end;
$$;

revoke execute on function
    public.business_invitations_before_insert(),
    public.business_invitations_before_update(),
    public.business_invitations_after_change()
from public, anon, authenticated;

create trigger business_invitations_before_insert
before insert on public.business_invitations
for each row
execute function public.business_invitations_before_insert();

create trigger business_invitations_before_update
before update on public.business_invitations
for each row
execute function public.business_invitations_before_update();

create trigger business_invitations_after_change
after insert or update on public.business_invitations
for each row
execute function public.business_invitations_after_change();


alter table public.business_invitations
enable row level security;

revoke all on table public.business_invitations
from public, anon, authenticated;

grant select, insert, update
on public.business_invitations
to service_role;

grant select on public.business_invitations to authenticated;

grant insert (business_id, email, role)
on public.business_invitations
to authenticated;

grant update (status)
on public.business_invitations
to authenticated;

create policy "Owners read invitations"
on public.business_invitations
for select
to authenticated
using (public.has_business_role(business_id, array['owner']));

create policy "Owners invite"
on public.business_invitations
for insert
to authenticated
with check (public.has_business_role(business_id, array['owner']));

create policy "Owners revoke invitations"
on public.business_invitations
for update
to authenticated
using (public.has_business_role(business_id, array['owner']))
with check (public.has_business_role(business_id, array['owner']));


-- Turn the signed-in user's open invitations into
-- memberships. Only for an email address the user
-- has confirmed with Supabase Auth. Returns how
-- many businesses were joined.

create function public.accept_business_invitations()
returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
    acting uuid := (select auth.uid());
    acting_email text;
    invitation record;
    joined integer := 0;
begin

    if acting is null then
        return 0;
    end if;

    select lower(u.email) into acting_email
    from auth.users u
    where u.id = acting
      and u.email_confirmed_at is not null;

    if acting_email is null then
        return 0;
    end if;

    for invitation in
        select i.id, i.business_id, i.role
        from public.business_invitations i
        where i.email = acting_email
          and i.status = 'pending'
          and i.expires_at > now()
        for update
    loop

        insert into public.business_members (business_id, user_id, role)
        values (invitation.business_id, acting, invitation.role)
        on conflict (business_id, user_id) do nothing;

        update public.business_invitations i
        set status = 'accepted',
            accepted_by = acting
        where i.id = invitation.id;

        joined := joined + 1;

    end loop;

    return joined;

end;
$$;

revoke execute on function public.accept_business_invitations()
from public, anon;

grant execute on function public.accept_business_invitations()
to authenticated;


-- =========================================
-- PRIVACY REQUESTS
-- =========================================

create table public.privacy_requests (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    request_type text not null default 'delete'
        check (request_type in ('delete')),

    -- Removed once the request has been handled.
    email text
        check (email is null or char_length(email) between 3 and 254),

    status text not null default 'pending'
        check (status in ('pending', 'completed', 'declined')),

    -- How many records were deleted. No details.
    outcome jsonb,

    handled_by uuid
        references auth.users(id) on delete set null,

    handled_at timestamptz,

    created_at timestamptz not null default now(),

    check (status <> 'pending' or email is not null)
);

-- The same request twice is one request.
create unique index privacy_requests_pending_idx
on public.privacy_requests (business_id, email)
where status = 'pending';

create index privacy_requests_business_idx
on public.privacy_requests (business_id, created_at desc);


-- Record a customer's request. Called by the
-- backend with its own key. Says nothing about
-- whether the business holds anything.

create function public.record_privacy_request(
    target_business uuid,
    request_email text
)
returns void
language plpgsql
set search_path = ''
as $$
begin

    -- A flood of requests cannot fill the table.
    if (
        select count(*)
        from public.privacy_requests r
        where r.business_id = target_business
          and r.status = 'pending'
    ) >= 200 then
        return;
    end if;

    insert into public.privacy_requests (business_id, email)
    values (target_business, lower(btrim(request_email)))
    on conflict (business_id, email) where status = 'pending'
    do nothing;

end;
$$;

revoke execute on function public.record_privacy_request(uuid, text)
from public, anon, authenticated;

grant execute on function public.record_privacy_request(uuid, text)
to service_role;


-- Runs with the caller's own rights (see
-- business_invitations_before_update). A signed-in
-- owner or administrator may only decline directly:
-- completing goes through complete_privacy_request,
-- which deletes the data first.

create function public.privacy_requests_before_update()
returns trigger
language plpgsql
set search_path = ''
as $$
begin

    new.business_id := old.business_id;
    new.request_type := old.request_type;
    new.created_at := old.created_at;

    if new.status = old.status then
        return old;
    end if;

    if old.status <> 'pending' then

        raise exception 'This request has been handled.'
            using errcode = '23514';

    end if;

    if current_user = 'authenticated' and new.status <> 'declined' then

        raise exception 'Approve a request with complete_privacy_request.'
            using errcode = '42501';

    end if;

    new.handled_at := now();

    new.handled_by := (select auth.uid());

    -- The address is no longer needed.
    new.email := null;

    return new;

end;
$$;

create function public.privacy_requests_after_change()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    if tg_op = 'INSERT' then

        perform public.record_audit(
            new.business_id, 'privacy.request_received',
            'privacy_request', new.id, '{}'::jsonb, 'customer'
        );

    elsif new.status <> old.status then

        perform public.record_audit(
            new.business_id, 'privacy.request_' || new.status,
            'privacy_request', new.id,
            coalesce(new.outcome, '{}'::jsonb)
        );

    end if;

    return new;

end;
$$;

revoke execute on function
    public.privacy_requests_before_update(),
    public.privacy_requests_after_change()
from public, anon, authenticated;

create trigger privacy_requests_before_update
before update on public.privacy_requests
for each row
execute function public.privacy_requests_before_update();

create trigger privacy_requests_after_change
after insert or update on public.privacy_requests
for each row
execute function public.privacy_requests_after_change();


alter table public.privacy_requests
enable row level security;

revoke all on table public.privacy_requests
from public, anon, authenticated;

grant select, insert, update
on public.privacy_requests
to service_role;

grant select on public.privacy_requests to authenticated;

grant update (status)
on public.privacy_requests
to authenticated;

create policy "Owners and admins read privacy requests"
on public.privacy_requests
for select
to authenticated
using (public.has_business_role(business_id, array['owner', 'admin']));

create policy "Owners and admins decline privacy requests"
on public.privacy_requests
for update
to authenticated
using (public.has_business_role(business_id, array['owner', 'admin']))
with check (public.has_business_role(business_id, array['owner', 'admin']));


-- =========================================
-- ERASE ONE CUSTOMER'S DATA
-- =========================================
-- Replaces the function from migration 006. As
-- before: owners and administrators only, the exact
-- email (ignoring case), this business only.
--
-- New: the customer's conversations go too, with
-- the messages and callback proposals in them.
-- Alerts about the deleted records that were still
-- waiting to be sent are deleted with them, and
-- counted. A waiting deletion request from the same
-- address is marked completed.
--
-- Anyone else is refused, where before they were
-- told that nothing was deleted.

create or replace function public.erase_customer_records(
    target_business uuid,
    target_email text
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    wanted text := lower(btrim(target_email));
    lead_ids uuid[];
    ticket_ids uuid[];
    conversation_ids uuid[];
    more_conversation_ids uuid[];
    cancelled integer;
    deleted_leads integer;
    deleted_tickets integer;
    deleted_conversations integer;
    result jsonb;
begin

    -- A signed-in user needs the role. Without a
    -- user this is the backend's own key: no other
    -- role may call this function.
    if (select auth.uid()) is not null
       and not public.has_business_role(
           target_business, array['owner', 'admin']
       ) then

        raise exception 'Only owners and administrators can delete customer data.'
            using errcode = '42501';

    end if;

    select
        coalesce(array_agg(l.id), '{}'),
        coalesce(
            array_agg(l.conversation_id)
                filter (where l.conversation_id is not null),
            '{}'
        )
    into lead_ids, conversation_ids
    from public.leads l
    where l.business_id = target_business
      and lower(l.email) = wanted;

    select
        coalesce(array_agg(t.id), '{}'),
        coalesce(
            array_agg(t.conversation_id)
                filter (where t.conversation_id is not null),
            '{}'
        )
    into ticket_ids, more_conversation_ids
    from public.support_tickets t
    where t.business_id = target_business
      and lower(t.email) = wanted;

    conversation_ids := conversation_ids || more_conversation_ids;

    select count(*) into cancelled
    from public.notifications n
    where n.business_id = target_business
      and (n.lead_id = any (lead_ids) or n.ticket_id = any (ticket_ids))
      and n.state in ('queued', 'sending');

    delete from public.leads l
    where l.business_id = target_business
      and l.id = any (lead_ids);

    get diagnostics deleted_leads = row_count;

    delete from public.support_tickets t
    where t.business_id = target_business
      and t.id = any (ticket_ids);

    get diagnostics deleted_tickets = row_count;

    delete from public.conversations c
    where c.business_id = target_business
      and c.id = any (conversation_ids);

    get diagnostics deleted_conversations = row_count;

    result := jsonb_build_object(
        'leads', deleted_leads,
        'support_tickets', deleted_tickets,
        'conversations', deleted_conversations,
        'alerts_cancelled', cancelled
    );

    update public.privacy_requests r
    set status = 'completed',
        outcome = result
    where r.business_id = target_business
      and r.email = wanted
      and r.status = 'pending';

    perform public.record_audit(
        target_business, 'privacy.customer_erased', null, null, result
    );

    return result;

end;
$$;


-- Approve a deletion request: delete the customer's
-- data and mark the request completed, in one step.
-- Error code CS404: no such waiting request.

create function public.complete_privacy_request(
    target_business uuid,
    target_request uuid
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    request_email text;
begin

    if (select auth.uid()) is not null
       and not public.has_business_role(
           target_business, array['owner', 'admin']
       ) then

        raise exception 'Only owners and administrators can approve a request.'
            using errcode = '42501';

    end if;

    select r.email into request_email
    from public.privacy_requests r
    where r.id = target_request
      and r.business_id = target_business
      and r.status = 'pending'
    for update;

    if not found then

        raise exception 'Request not found.'
            using errcode = 'CS404';

    end if;

    return public.erase_customer_records(target_business, request_email);

end;
$$;

revoke execute on function public.complete_privacy_request(uuid, uuid)
from public, anon;

grant execute on function public.complete_privacy_request(uuid, uuid)
to authenticated, service_role;


-- =========================================
-- AUDIT: KNOWLEDGE AND SETTINGS
-- =========================================

create function public.audit_knowledge_documents()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    if tg_op = 'INSERT' then

        if new.status = 'published' then

            perform public.record_audit(
                new.business_id, 'knowledge.published',
                'knowledge_document', new.id,
                jsonb_build_object('ref', new.ref, 'version', new.version)
            );

        end if;

    elsif new.version <> old.version then

        if new.status = 'published' then

            perform public.record_audit(
                new.business_id, 'knowledge.published',
                'knowledge_document', new.id,
                jsonb_build_object(
                    'ref', new.ref,
                    'version', new.version,
                    'previous_status', old.status
                )
            );

        elsif old.status = 'published' then

            perform public.record_audit(
                new.business_id, 'knowledge.unpublished',
                'knowledge_document', new.id,
                jsonb_build_object(
                    'ref', new.ref,
                    'version', new.version,
                    'status', new.status
                )
            );

        end if;

    end if;

    return new;

end;
$$;

create function public.audit_business_settings()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    if new.retention_days is distinct from old.retention_days then

        perform public.record_audit(
            new.id, 'privacy.retention_changed', 'business', new.id,
            jsonb_build_object(
                'from', old.retention_days, 'to', new.retention_days
            )
        );

    end if;

    if new.allowed_origins is distinct from old.allowed_origins then

        perform public.record_audit(
            new.id, 'settings.allowed_websites_changed', 'business', new.id,
            jsonb_build_object(
                'from', cardinality(old.allowed_origins),
                'to', cardinality(new.allowed_origins)
            )
        );

    end if;

    if new.notification_emails is distinct from old.notification_emails then

        perform public.record_audit(
            new.id, 'alerts.recipients_changed', 'business', new.id,
            jsonb_build_object(
                'from', cardinality(old.notification_emails),
                'to', cardinality(new.notification_emails)
            )
        );

    end if;

    return new;

end;
$$;

revoke execute on function
    public.audit_knowledge_documents(),
    public.audit_business_settings()
from public, anon, authenticated;

create trigger audit_knowledge_documents
after insert or update on public.knowledge_documents
for each row
execute function public.audit_knowledge_documents();

create trigger audit_business_settings
after update on public.businesses
for each row
execute function public.audit_business_settings();


-- =========================================
-- RETENTION
-- =========================================
-- As migration 012, and also: audit entries are
-- kept for a year, and handled privacy requests for
-- the business's retention period. A request still
-- waiting is never cleaned up.

create or replace function public.purge_expired_records()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    deleted_leads integer;
    deleted_tickets integer;
    deleted_gaps integer;
    deleted_requests integer;
    deleted_audit integer;
begin

    delete from public.leads r
    using public.businesses b
    where b.id = r.business_id
      and r.created_at < now() - make_interval(days => b.retention_days);

    get diagnostics deleted_leads = row_count;

    delete from public.support_tickets r
    using public.businesses b
    where b.id = r.business_id
      and r.created_at < now() - make_interval(days => b.retention_days);

    get diagnostics deleted_tickets = row_count;

    delete from public.knowledge_gaps r
    using public.businesses b
    where b.id = r.business_id
      and r.last_seen_at < now() - make_interval(days => b.retention_days);

    get diagnostics deleted_gaps = row_count;

    delete from public.privacy_requests r
    using public.businesses b
    where b.id = r.business_id
      and r.status <> 'pending'
      and r.handled_at < now() - make_interval(days => b.retention_days);

    get diagnostics deleted_requests = row_count;

    delete from public.audit_logs a
    where a.created_at < now() - interval '365 days';

    get diagnostics deleted_audit = row_count;

    return jsonb_build_object(
        'leads', deleted_leads,
        'support_tickets', deleted_tickets,
        'knowledge_gaps', deleted_gaps,
        'privacy_requests', deleted_requests,
        'audit_logs', deleted_audit
    );

end;
$$;
