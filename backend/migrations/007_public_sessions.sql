-- =========================================
-- CORESTORE SUPPORT
-- Migration 007: Public Sessions and
-- Server-Side Conversations (v0.7 step 1)
-- =========================================
--
-- 1. Each business gets a public address (slug),
--    an active flag, a timezone and a list of
--    websites allowed to embed its assistant.
--
-- 2. Conversations are stored on the server. The
--    assistant's context comes from this copy, not
--    from history supplied by the browser.
--
-- Conversations are short-lived (24 hours) and are
-- written only by the backend, through the two
-- functions below. No browser role can read them.


-- =========================================
-- BUSINESS PUBLIC ADDRESS AND SETTINGS
-- =========================================

alter table public.businesses
    add column slug text,

    add column active boolean not null default true,

    -- IANA name, for example America/Chicago
    add column timezone text not null default 'UTC'
        check (char_length(timezone) between 1 and 64),

    -- Websites allowed to embed the assistant.
    -- Empty = not restricted yet.
    add column allowed_origins text[] not null default '{}'
        check (cardinality(allowed_origins) <= 20);


-- Existing businesses: a slug from the name,
-- made unique with part of the ID when needed.

do $$
declare
    business record;
    candidate text;
begin

    for business in
        select id, name from public.businesses order by created_at, id
    loop

        candidate := btrim(
            regexp_replace(lower(business.name), '[^a-z0-9]+', '-', 'g'),
            '-'
        );

        candidate := left(candidate, 50);

        candidate := btrim(candidate, '-');

        if char_length(candidate) < 3
           or candidate = 'default'
           or exists (
               select 1 from public.businesses
               where slug = candidate
           )
        then
            candidate := btrim(
                left(candidate, 40) || '-' || left(business.id::text, 8),
                '-'
            );
        end if;

        update public.businesses
        set slug = candidate
        where id = business.id;

    end loop;

end;
$$;


alter table public.businesses
    alter column slug set not null,

    -- Businesses created without a slug get a
    -- random one, to be replaced with a readable one.
    alter column slug set default (
        'business-' || left(replace(gen_random_uuid()::text, '-', ''), 12)
    ),

    add constraint businesses_slug_format check (
        slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'
        and char_length(slug) between 3 and 60
        -- "default" is the address of the deployment's
        -- default business.
        and slug <> 'default'
    ),

    add constraint businesses_slug_unique unique (slug);


-- Owners and administrators may change these
-- settings (the update policy is in migration 005).
-- The slug is changed by the platform operator only,
-- because installed websites depend on it.

grant update (timezone, allowed_origins)
on public.businesses
to authenticated;

grant update (slug, active, timezone, allowed_origins)
on public.businesses
to service_role;


-- =========================================
-- CONVERSATIONS
-- =========================================

create table public.conversations (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    state text not null default 'active'
        check (state in ('active', 'closed')),

    channel text not null default 'web'
        check (channel in ('web')),

    started_at timestamptz not null default now(),

    last_activity_at timestamptz not null default now(),

    -- Absolute end of the session. The row is
    -- deleted by the daily clean-up after this.
    expires_at timestamptz not null
        default (now() + interval '24 hours'),

    -- Lets messages reference (business_id, id), so a
    -- message can never point at another business's
    -- conversation.
    unique (business_id, id)
);

create index conversations_expires_idx
on public.conversations (expires_at);


create table public.conversation_messages (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null,

    conversation_id uuid not null,

    sequence_no integer not null
        check (sequence_no >= 1),

    role text not null
        check (role in ('customer', 'assistant')),

    content text not null
        check (char_length(content) between 1 and 8000),

    -- Customer messages: the ID the browser gave this
    -- message, so a repeated send is recognised.
    client_message_id uuid,

    -- Assistant messages: the customer message this
    -- answers, and the full structured answer.
    reply_to_sequence integer,

    response jsonb,

    created_at timestamptz not null default now(),

    foreign key (business_id, conversation_id)
        references public.conversations (business_id, id)
        on delete cascade,

    unique (conversation_id, sequence_no),

    unique (conversation_id, client_message_id),

    unique (conversation_id, reply_to_sequence)
);


-- A lead or ticket may point at the conversation
-- it came from. The link is cleared when the
-- conversation is deleted.

alter table public.leads
    add column conversation_id uuid
        references public.conversations(id) on delete set null;

alter table public.support_tickets
    add column conversation_id uuid
        references public.conversations(id) on delete set null;

create index leads_conversation_idx
on public.leads (conversation_id)
where conversation_id is not null;

create index tickets_conversation_idx
on public.support_tickets (conversation_id)
where conversation_id is not null;


-- =========================================
-- SECURITY
-- =========================================
-- Backend (service role) only. Signed-in members
-- cannot read customer conversations.

alter table public.conversations
enable row level security;

alter table public.conversation_messages
enable row level security;

revoke all on table
    public.conversations,
    public.conversation_messages
from public, anon, authenticated;

grant select, insert, update, delete
on public.conversations, public.conversation_messages
to service_role;


-- =========================================
-- START A CHAT TURN
-- =========================================
-- Checks the session, stores the customer's
-- message and returns the earlier messages, in one
-- locked step, so messages keep a strict order.
--
-- Returns {"status": ...}:
--   new        stored; "sequence_no" and "history"
--   duplicate  this message was already sent;
--              "response" is its answer, or null
--              while the answer is being written
--   expired    the session has ended
--   full       the conversation reached its limit
--   not_found  no such conversation in this business

create function public.begin_chat_turn(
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
            jsonb_build_object('role', recent.role, 'text', recent.content)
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
        'history', history
    );

end;
$$;


-- =========================================
-- FINISH A CHAT TURN
-- =========================================
-- Stores the assistant's answer to one customer
-- message. Returns false if there was nothing to
-- answer or it was already answered.

create function public.complete_chat_turn(
    target_conversation uuid,
    target_business uuid,
    answered_sequence integer,
    message_content text,
    full_response jsonb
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
    set last_activity_at = now()
    where id = target_conversation;

    return true;

end;
$$;


-- =========================================
-- DELETE EXPIRED CONVERSATIONS
-- =========================================
-- Called by the backend's daily clean-up. Messages
-- are deleted with their conversation.

create function public.purge_expired_conversations()
returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
    deleted integer;
begin

    delete from public.conversations
    where expires_at <= now();

    get diagnostics deleted = row_count;

    return deleted;

end;
$$;


revoke execute on function
    public.begin_chat_turn(uuid, uuid, uuid, text, integer, integer, integer),
    public.complete_chat_turn(uuid, uuid, integer, text, jsonb),
    public.purge_expired_conversations()
from public, anon, authenticated;

grant execute on function
    public.begin_chat_turn(uuid, uuid, uuid, text, integer, integer, integer),
    public.complete_chat_turn(uuid, uuid, integer, text, jsonb),
    public.purge_expired_conversations()
to service_role;
