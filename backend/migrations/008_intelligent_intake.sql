-- =========================================
-- CORESTORE SUPPORT
-- Migration 008: Intelligent Intake (v0.7 step 2)
-- =========================================
--
-- 1. The assistant's understanding of a conversation
--    (intent and facts the customer stated) is kept
--    with the conversation.
--
-- 2. The assistant can PROPOSE a callback. A proposal
--    is stored here, lasts 15 minutes and can be used
--    once. Nothing is created until the customer
--    reviews and confirms it.
--
-- 3. A lead gets a qualification record: evidence,
--    a rule version, a score and a priority.
--
-- 4. Each consent choice is recorded as its own event.
--
-- 5. A request sent twice creates one record
--    (idempotency keys).
--
-- 6. Token use is recorded per chat message.
--
-- Leads and tickets from the public API are created
-- by the two functions at the end, in one transaction
-- each.


-- =========================================
-- BUSINESSES: SERVICE AREAS
-- =========================================
-- Places the business serves, for example
-- {"Austin", "Round Rock"}. Empty = not configured,
-- so service area is not assessed.

alter table public.businesses
    add column service_areas text[] not null default '{}'
        check (cardinality(service_areas) <= 50);

grant update (service_areas)
on public.businesses
to authenticated, service_role;


-- =========================================
-- LEADS: PHONE AND SOURCE
-- =========================================

alter table public.leads
    add column phone text
        check (char_length(phone) between 5 and 30),

    add column source text not null default 'web_form'
        check (source in ('web_form', 'assistant_callback')),

    -- Lets child rows reference (business_id, id), so
    -- they can never point at another business's lead.
    add constraint leads_business_id_id_key unique (business_id, id);

alter table public.support_tickets
    add constraint support_tickets_business_id_id_key
        unique (business_id, id);


-- =========================================
-- CONVERSATIONS: WHAT HAS BEEN UNDERSTOOD
-- =========================================
-- {"facts": {"timeline": {"value": "next month",
--                         "sequence_no": 3}, ...},
--  "contact_intent": {"intent": "callback",
--                     "sequence_no": 3}}
-- Every fact value is the customer's own words.
-- Deleted with the conversation.

alter table public.conversations
    add column intake jsonb not null default '{}'::jsonb
        check (jsonb_typeof(intake) = 'object');


-- =========================================
-- ACTION PROPOSALS
-- =========================================
-- A proposal is not a permission. It only carries
-- what the assistant understood, so the customer
-- does not have to retype it.

create table public.action_proposals (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null,

    conversation_id uuid not null,

    type text not null
        check (type in ('request_callback')),

    -- Snapshot of conversations.intake
    intake jsonb not null default '{}'::jsonb
        check (jsonb_typeof(intake) = 'object'),

    created_at timestamptz not null default now(),

    expires_at timestamptz not null
        default (now() + interval '15 minutes'),

    consumed_at timestamptz,

    foreign key (business_id, conversation_id)
        references public.conversations (business_id, id)
        on delete cascade
);

create index action_proposals_conversation_idx
on public.action_proposals (conversation_id);


-- =========================================
-- LEAD QUALIFICATIONS
-- =========================================
-- The score is calculated by fixed rules in the
-- backend (qualification.py), never by the AI model.
-- It is not a probability of purchase.

create table public.lead_qualifications (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null,

    lead_id uuid not null unique,

    intent text
        check (
            intent in (
                'information', 'pricing', 'purchase', 'appointment',
                'callback', 'support', 'complaint', 'other'
            )
        ),

    -- The customer's own words. Null = not stated.
    service_type text check (char_length(service_type) <= 200),

    timeline text check (char_length(timeline) <= 200),

    location text check (char_length(location) <= 200),

    budget text check (char_length(budget) <= 200),

    -- Per criterion: points, maximum, assessed, note
    evidence jsonb not null default '{}'::jsonb
        check (jsonb_typeof(evidence) = 'object'),

    rule_version text not null
        check (char_length(rule_version) between 1 and 40),

    -- Null when there is too little evidence to score
    score integer check (score between 0 and 100),

    priority text not null
        check (priority in ('high', 'medium', 'low', 'unassessed')),

    missing_fields text[] not null default '{}',

    -- A staff member may override the priority. The
    -- original evidence, score and priority are kept.
    override_priority text
        check (override_priority in ('high', 'medium', 'low', 'not_fit')),

    override_reason text
        check (char_length(override_reason) between 1 and 500),

    overridden_by uuid
        references auth.users(id) on delete set null,

    overridden_at timestamptz,

    created_at timestamptz not null default now(),

    foreign key (business_id, lead_id)
        references public.leads (business_id, id)
        on delete cascade,

    check ((override_priority is null) = (override_reason is null)),

    check ((score is null) = (priority = 'unassessed'))
);

create index lead_qualifications_business_idx
on public.lead_qualifications (business_id);


-- =========================================
-- CONSENT EVENTS
-- =========================================
-- One row per choice the customer was offered.
-- Deleted with the lead or ticket it belongs to.

create table public.consent_events (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    lead_id uuid,

    ticket_id uuid,

    purpose text not null
        check (purpose in ('contact', 'transcript', 'marketing')),

    channel text not null default 'web'
        check (channel in ('web')),

    granted boolean not null,

    -- Which wording the customer saw
    notice_version text not null
        check (char_length(notice_version) between 1 and 40),

    occurred_at timestamptz not null default now(),

    revoked_at timestamptz,

    check (num_nonnulls(lead_id, ticket_id) = 1),

    foreign key (business_id, lead_id)
        references public.leads (business_id, id)
        on delete cascade,

    foreign key (business_id, ticket_id)
        references public.support_tickets (business_id, id)
        on delete cascade
);

create index consent_events_lead_idx
on public.consent_events (lead_id) where lead_id is not null;

create index consent_events_ticket_idx
on public.consent_events (ticket_id) where ticket_id is not null;


-- =========================================
-- IDEMPOTENCY KEYS
-- =========================================
-- Remembers the result of a create request for 24
-- hours. The same key and body again returns the
-- same receipt; the same key with a different body
-- is refused. Only hashes are stored.

create table public.idempotency_keys (
    business_id uuid not null
        references public.businesses(id) on delete cascade,

    scope text not null
        check (scope in ('public_lead', 'public_ticket')),

    key_hash text not null
        check (char_length(key_hash) = 64),

    request_hash text not null
        check (char_length(request_hash) = 64),

    response jsonb not null,

    created_at timestamptz not null default now(),

    expires_at timestamptz not null
        default (now() + interval '24 hours'),

    primary key (business_id, scope, key_hash)
);

create index idempotency_keys_expires_idx
on public.idempotency_keys (expires_at);


-- =========================================
-- USAGE EVENTS
-- =========================================
-- Token use per chat message, so cost per business
-- can be measured. Holds no customer text.

create table public.usage_events (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    conversation_id uuid
        references public.conversations(id) on delete set null,

    event_type text not null default 'chat'
        check (event_type in ('chat')),

    model text not null
        check (char_length(model) between 1 and 100),

    tokens_in integer not null check (tokens_in >= 0),

    tokens_out integer not null check (tokens_out >= 0),

    occurred_at timestamptz not null default now()
);

create index usage_events_business_time_idx
on public.usage_events (business_id, occurred_at desc);


-- =========================================
-- SECURITY
-- =========================================

alter table public.action_proposals enable row level security;

alter table public.lead_qualifications enable row level security;

alter table public.consent_events enable row level security;

alter table public.idempotency_keys enable row level security;

alter table public.usage_events enable row level security;

revoke all on table
    public.action_proposals,
    public.lead_qualifications,
    public.consent_events,
    public.idempotency_keys,
    public.usage_events
from public, anon, authenticated;


-- Backend only: proposals, idempotency keys, usage.

grant select, insert, update, delete
on public.action_proposals, public.idempotency_keys
to service_role;

grant select, insert
on public.usage_events
to service_role;

grant select, insert, update
on public.lead_qualifications
to service_role;

grant select, insert
on public.consent_events
to service_role;


-- Members read qualifications and consent events of
-- their business. Members may set the override
-- columns, and nothing else, in their own name.

grant select on public.lead_qualifications to authenticated;

grant update (
    override_priority, override_reason,
    overridden_by, overridden_at
)
on public.lead_qualifications
to authenticated;

create policy "Members read lead qualifications"
on public.lead_qualifications
for select
to authenticated
using (public.is_business_member(business_id));

create policy "Members override lead priority"
on public.lead_qualifications
for update
to authenticated
using (public.is_business_member(business_id))
with check (
    public.is_business_member(business_id)
    and (
        overridden_by = (select auth.uid())
        or (overridden_by is null and override_priority is null)
    )
);

grant select on public.consent_events to authenticated;

create policy "Members read consent events"
on public.consent_events
for select
to authenticated
using (public.is_business_member(business_id));


-- =========================================
-- CHAT TURNS: RETURN AND STORE THE INTAKE
-- =========================================
-- Replaces the functions from migration 007.
-- begin_chat_turn now also returns each earlier
-- message's sequence number and the conversation's
-- intake. complete_chat_turn stores the new intake.

create or replace function public.begin_chat_turn(
    target_conversation uuid,
    target_business uuid,
    client_message uuid,
    message_content text,
    idle_seconds integer,
    history_limit integer,
    max_messages integer
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    conversation public.conversations%rowtype;
    earlier record;
    last_sequence integer;
    history jsonb;
begin

    select * into conversation
    from public.conversations
    where id = target_conversation
      and business_id = target_business
    for update;

    if not found then
        return jsonb_build_object('status', 'not_found');
    end if;

    if conversation.state <> 'active'
       or conversation.expires_at <= now()
       or conversation.last_activity_at
            < now() - make_interval(secs => idle_seconds)
    then
        return jsonb_build_object('status', 'expired');
    end if;

    select m.sequence_no into earlier
    from public.conversation_messages m
    where m.conversation_id = target_conversation
      and m.client_message_id = client_message;

    if found then

        return jsonb_build_object(
            'status', 'duplicate',
            'response', (
                select r.response
                from public.conversation_messages r
                where r.conversation_id = target_conversation
                  and r.reply_to_sequence = earlier.sequence_no
            )
        );

    end if;

    select coalesce(max(m.sequence_no), 0) into last_sequence
    from public.conversation_messages m
    where m.conversation_id = target_conversation;

    if last_sequence >= max_messages then
        return jsonb_build_object('status', 'full');
    end if;

    select coalesce(
        jsonb_agg(
            jsonb_build_object(
                'role', recent.role,
                'text', recent.content,
                'sequence_no', recent.sequence_no
            )
            order by recent.sequence_no
        ),
        '[]'::jsonb
    )
    into history
    from (
        select m.sequence_no, m.role, m.content
        from public.conversation_messages m
        where m.conversation_id = target_conversation
        order by m.sequence_no desc
        limit greatest(history_limit, 0)
    ) recent;

    insert into public.conversation_messages (
        business_id, conversation_id, sequence_no,
        role, content, client_message_id
    )
    values (
        target_business, target_conversation, last_sequence + 1,
        'customer', message_content, client_message
    );

    update public.conversations
    set last_activity_at = now()
    where id = target_conversation;

    return jsonb_build_object(
        'status', 'new',
        'sequence_no', last_sequence + 1,
        'history', history,
        'intake', conversation.intake
    );

end;
$$;


drop function public.complete_chat_turn(uuid, uuid, integer, text, jsonb);

create function public.complete_chat_turn(
    target_conversation uuid,
    target_business uuid,
    answered_sequence integer,
    message_content text,
    full_response jsonb,
    new_intake jsonb
)
returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
    last_sequence integer;
begin

    perform 1
    from public.conversations
    where id = target_conversation
      and business_id = target_business
    for update;

    if not found then
        return false;
    end if;

    if not exists (
        select 1
        from public.conversation_messages m
        where m.conversation_id = target_conversation
          and m.sequence_no = answered_sequence
          and m.role = 'customer'
    ) or exists (
        select 1
        from public.conversation_messages m
        where m.conversation_id = target_conversation
          and m.reply_to_sequence = answered_sequence
    ) then
        return false;
    end if;

    select max(m.sequence_no) into last_sequence
    from public.conversation_messages m
    where m.conversation_id = target_conversation;

    insert into public.conversation_messages (
        business_id, conversation_id, sequence_no,
        role, content, reply_to_sequence, response
    )
    values (
        target_business, target_conversation, last_sequence + 1,
        'assistant', left(message_content, 8000),
        answered_sequence, full_response
    );

    update public.conversations
    set last_activity_at = now(),
        intake = coalesce(new_intake, intake)
    where id = target_conversation;

    return true;

end;
$$;


-- =========================================
-- CREATE A LEAD FROM THE PUBLIC API
-- =========================================
-- One transaction: session check, duplicate check,
-- proposal use, lead, qualification, consent events.
-- The conversation row is locked first, so two
-- identical requests cannot both create a lead.
--
-- Returns {"status": ...}:
--   created           "receipt" is the new lead
--   replayed          same key and body as before;
--                     "receipt" is the original
--   conflict          same key, different body
--   proposal_invalid  proposal expired, used, or not
--                     from this conversation
--   expired           the session has ended
--   not_found         no such conversation here

create function public.create_public_lead(
    target_conversation uuid,
    target_business uuid,
    idle_seconds integer,
    request_key_hash text,
    request_body_hash text,
    target_proposal uuid,
    lead jsonb,
    qualification jsonb,
    marketing_consent boolean,
    consent_notice_version text
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    conversation public.conversations%rowtype;
    earlier public.idempotency_keys%rowtype;
    created public.leads%rowtype;
    receipt jsonb;
begin

    select * into conversation
    from public.conversations
    where id = target_conversation
      and business_id = target_business
    for update;

    if not found then
        return jsonb_build_object('status', 'not_found');
    end if;

    select * into earlier
    from public.idempotency_keys k
    where k.business_id = target_business
      and k.scope = 'public_lead'
      and k.key_hash = request_key_hash
      and k.expires_at > now();

    if found then

        if earlier.request_hash <> request_body_hash then
            return jsonb_build_object('status', 'conflict');
        end if;

        return jsonb_build_object(
            'status', 'replayed',
            'receipt', earlier.response
        );

    end if;

    if conversation.state <> 'active'
       or conversation.expires_at <= now()
       or conversation.last_activity_at
            < now() - make_interval(secs => idle_seconds)
    then
        return jsonb_build_object('status', 'expired');
    end if;

    if target_proposal is not null then

        update public.action_proposals p
        set consumed_at = now()
        where p.id = target_proposal
          and p.conversation_id = target_conversation
          and p.business_id = target_business
          and p.type = 'request_callback'
          and p.consumed_at is null
          and p.expires_at > now();

        if not found then
            return jsonb_build_object('status', 'proposal_invalid');
        end if;

    end if;

    insert into public.leads (
        business_id, name, email, phone, interest,
        consent, conversation_id, source
    )
    values (
        target_business,
        lead->>'name',
        lead->>'email',
        lead->>'phone',
        lead->>'interest',
        true,
        target_conversation,
        case
            when target_proposal is null then 'web_form'
            else 'assistant_callback'
        end
    )
    returning * into created;

    insert into public.lead_qualifications (
        business_id, lead_id, intent,
        service_type, timeline, location, budget,
        evidence, rule_version, score, priority, missing_fields
    )
    values (
        target_business,
        created.id,
        qualification->>'intent',
        qualification->>'service_type',
        qualification->>'timeline',
        qualification->>'location',
        qualification->>'budget',
        coalesce(qualification->'evidence', '{}'::jsonb),
        qualification->>'rule_version',
        (qualification->>'score')::integer,
        qualification->>'priority',
        array(
            select jsonb_array_elements_text(
                coalesce(qualification->'missing_fields', '[]'::jsonb)
            )
        )
    );

    insert into public.consent_events (
        business_id, lead_id, purpose, granted, notice_version
    )
    values
        (target_business, created.id, 'contact', true,
         consent_notice_version),
        (target_business, created.id, 'marketing',
         coalesce(marketing_consent, false), consent_notice_version);

    receipt := jsonb_build_object(
        'id', created.id,
        'status', created.status
    );

    delete from public.idempotency_keys k
    where k.business_id = target_business
      and k.scope = 'public_lead'
      and k.key_hash = request_key_hash;

    insert into public.idempotency_keys (
        business_id, scope, key_hash, request_hash, response
    )
    values (
        target_business, 'public_lead',
        request_key_hash, request_body_hash, receipt
    );

    return jsonb_build_object('status', 'created', 'receipt', receipt);

end;
$$;


-- =========================================
-- CREATE A TICKET FROM THE PUBLIC API
-- =========================================
-- Same pattern as create_public_lead. The transcript
-- is copied from the server's conversation, and only
-- when the customer chose to share it.
--
-- Returns created, replayed, conflict, expired or
-- not_found.

create function public.create_public_ticket(
    target_conversation uuid,
    target_business uuid,
    idle_seconds integer,
    request_key_hash text,
    request_body_hash text,
    ticket jsonb,
    attach_transcript boolean,
    transcript_limit integer,
    consent_notice_version text
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
    conversation public.conversations%rowtype;
    earlier public.idempotency_keys%rowtype;
    created public.support_tickets%rowtype;
    shared jsonb := '[]'::jsonb;
    receipt jsonb;
begin

    select * into conversation
    from public.conversations
    where id = target_conversation
      and business_id = target_business
    for update;

    if not found then
        return jsonb_build_object('status', 'not_found');
    end if;

    select * into earlier
    from public.idempotency_keys k
    where k.business_id = target_business
      and k.scope = 'public_ticket'
      and k.key_hash = request_key_hash
      and k.expires_at > now();

    if found then

        if earlier.request_hash <> request_body_hash then
            return jsonb_build_object('status', 'conflict');
        end if;

        return jsonb_build_object(
            'status', 'replayed',
            'receipt', earlier.response
        );

    end if;

    if conversation.state <> 'active'
       or conversation.expires_at <= now()
       or conversation.last_activity_at
            < now() - make_interval(secs => idle_seconds)
    then
        return jsonb_build_object('status', 'expired');
    end if;

    if coalesce(attach_transcript, false) then

        select coalesce(
            jsonb_agg(
                jsonb_build_object(
                    'role', recent.role,
                    'text', left(recent.content, 2000)
                )
                order by recent.sequence_no
            ),
            '[]'::jsonb
        )
        into shared
        from (
            select m.sequence_no, m.role, m.content
            from public.conversation_messages m
            where m.conversation_id = target_conversation
            order by m.sequence_no desc
            limit greatest(transcript_limit, 0)
        ) recent;

    end if;

    insert into public.support_tickets (
        business_id, email, subject, description,
        consent, conversation_id, transcript
    )
    values (
        target_business,
        ticket->>'email',
        ticket->>'subject',
        ticket->>'description',
        true,
        target_conversation,
        shared
    )
    returning * into created;

    insert into public.consent_events (
        business_id, ticket_id, purpose, granted, notice_version
    )
    values
        (target_business, created.id, 'contact', true,
         consent_notice_version),
        (target_business, created.id, 'transcript',
         coalesce(attach_transcript, false), consent_notice_version);

    receipt := jsonb_build_object(
        'id', created.id,
        'status', created.status
    );

    delete from public.idempotency_keys k
    where k.business_id = target_business
      and k.scope = 'public_ticket'
      and k.key_hash = request_key_hash;

    insert into public.idempotency_keys (
        business_id, scope, key_hash, request_hash, response
    )
    values (
        target_business, 'public_ticket',
        request_key_hash, request_body_hash, receipt
    );

    return jsonb_build_object('status', 'created', 'receipt', receipt);

end;
$$;


-- =========================================
-- DELETE EXPIRED IDEMPOTENCY KEYS
-- =========================================
-- Called by the backend's daily clean-up.

create function public.purge_expired_idempotency_keys()
returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
    deleted integer;
begin

    delete from public.idempotency_keys
    where expires_at <= now();

    get diagnostics deleted = row_count;

    return deleted;

end;
$$;


revoke execute on function
    public.begin_chat_turn(uuid, uuid, uuid, text, integer, integer, integer),
    public.complete_chat_turn(uuid, uuid, integer, text, jsonb, jsonb),
    public.create_public_lead(
        uuid, uuid, integer, text, text, uuid, jsonb, jsonb, boolean, text
    ),
    public.create_public_ticket(
        uuid, uuid, integer, text, text, jsonb, boolean, integer, text
    ),
    public.purge_expired_idempotency_keys()
from public, anon, authenticated;

grant execute on function
    public.begin_chat_turn(uuid, uuid, uuid, text, integer, integer, integer),
    public.complete_chat_turn(uuid, uuid, integer, text, jsonb, jsonb),
    public.create_public_lead(
        uuid, uuid, integer, text, text, uuid, jsonb, jsonb, boolean, text
    ),
    public.create_public_ticket(
        uuid, uuid, integer, text, text, jsonb, boolean, integer, text
    ),
    public.purge_expired_idempotency_keys()
to service_role;
