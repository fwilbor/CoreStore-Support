-- =========================================
-- CORESTORE SUPPORT
-- Migration 012: Knowledge Workflow (v0.7 step 6)
-- =========================================
--
-- 1. Drafts. Any member can write a draft: a new
--    document, or a change to an existing one. A
--    draft never reaches customers. Only an owner or
--    administrator can publish it. Publishing copies
--    the draft into the document in one step, and
--    the document's history (migration 005) keeps
--    the version it replaced.
--
-- 2. Knowledge gaps are grouped: the same question
--    asked again raises a count on the open gap
--    instead of adding a row. A gap is resolved by
--    naming the published document that answers it.
--
-- Rolling back to an earlier version needs nothing
-- new here: it is an ordinary edit by an owner or
-- administrator that copies a version from the
-- history, and it is recorded as a new version.


-- =========================================
-- KNOWLEDGE DRAFTS
-- =========================================

create table public.knowledge_drafts (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    -- The document this draft changes. Empty for a
    -- draft of a new document.
    document_id uuid
        references public.knowledge_documents(id) on delete cascade,

    -- The document's version when the draft was
    -- started. Set by the database.
    base_version integer,

    -- The knowledge gap this draft answers, if any.
    gap_id uuid
        references public.knowledge_gaps(id) on delete set null,

    category text not null
        check (
            category in (
                'general',
                'services',
                'pricing',
                'onboarding',
                'privacy',
                'support',
                'other'
            )
        ),

    title text not null
        check (char_length(title) between 1 and 150),

    keywords text[] not null default '{}'
        check (cardinality(keywords) <= 20),

    content text not null
        check (char_length(content) between 1 and 4000),

    author_id uuid
        references auth.users(id) on delete set null,

    updated_by uuid
        references auth.users(id) on delete set null,

    version integer not null default 1,

    created_at timestamptz not null default now(),

    updated_at timestamptz not null default now()
);

-- One draft per document at a time.
create unique index knowledge_drafts_document_idx
on public.knowledge_drafts (document_id)
where document_id is not null;

create index knowledge_drafts_business_idx
on public.knowledge_drafts (business_id, updated_at desc);


-- At most this many drafts per business.
create function public.knowledge_drafts_before_insert()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    document_version integer;
begin

    if (
        select count(*) from public.knowledge_drafts d
        where d.business_id = new.business_id
    ) >= 100 then

        raise exception 'This business has too many drafts.'
            using errcode = '23514';

    end if;

    new.base_version := null;

    if new.document_id is not null then

        -- The document belongs to the same business.
        select d.version into document_version
        from public.knowledge_documents d
        where d.id = new.document_id
          and d.business_id = new.business_id;

        if not found then

            raise exception 'The document is not in this business.'
                using errcode = '23503';

        end if;

        new.base_version := document_version;

    end if;

    if new.gap_id is not null and not exists (
        select 1 from public.knowledge_gaps g
        where g.id = new.gap_id
          and g.business_id = new.business_id
    ) then

        raise exception 'The knowledge gap is not in this business.'
            using errcode = '23503';

    end if;

    -- Signed-in members are recorded as themselves.
    -- The backend's own key may name the author.
    if auth.uid() is not null then
        new.author_id := auth.uid();
    end if;

    new.updated_by := new.author_id;

    new.version := 1;

    new.created_at := now();

    new.updated_at := now();

    return new;

end;
$$;

create function public.knowledge_drafts_before_update()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    -- A draft stays with its business, document
    -- and author.
    new.business_id := old.business_id;
    new.document_id := old.document_id;
    new.base_version := old.base_version;
    new.gap_id := old.gap_id;
    new.author_id := old.author_id;
    new.created_at := old.created_at;

    if (
        new.category, new.title, new.keywords, new.content
    ) is not distinct from (
        old.category, old.title, old.keywords, old.content
    ) then

        new.version := old.version;
        new.updated_by := old.updated_by;
        new.updated_at := old.updated_at;

        return new;

    end if;

    if auth.uid() is not null then
        new.updated_by := auth.uid();
    end if;

    new.version := old.version + 1;

    new.updated_at := now();

    return new;

end;
$$;

revoke execute on function
    public.knowledge_drafts_before_insert(),
    public.knowledge_drafts_before_update()
from public, anon, authenticated;

create trigger knowledge_drafts_before_insert
before insert on public.knowledge_drafts
for each row
execute function public.knowledge_drafts_before_insert();

create trigger knowledge_drafts_before_update
before update on public.knowledge_drafts
for each row
execute function public.knowledge_drafts_before_update();


-- Security

alter table public.knowledge_drafts
enable row level security;

revoke all on table public.knowledge_drafts
from public, anon, authenticated;

grant select, insert, update, delete
on public.knowledge_drafts
to service_role;

grant select, delete
on public.knowledge_drafts
to authenticated;

grant insert (
    business_id, document_id, gap_id,
    category, title, keywords, content
)
on public.knowledge_drafts
to authenticated;

grant update (category, title, keywords, content)
on public.knowledge_drafts
to authenticated;

create policy "Members read knowledge drafts"
on public.knowledge_drafts
for select
to authenticated
using (public.is_business_member(business_id));

create policy "Members write knowledge drafts"
on public.knowledge_drafts
for insert
to authenticated
with check (public.is_business_member(business_id));

create policy "Members edit knowledge drafts"
on public.knowledge_drafts
for update
to authenticated
using (public.is_business_member(business_id))
with check (public.is_business_member(business_id));

-- A draft is discarded by its author, or by an
-- owner or administrator.
create policy "Authors, owners and admins discard knowledge drafts"
on public.knowledge_drafts
for delete
to authenticated
using (
    (
        author_id = auth.uid()
        and public.is_business_member(business_id)
    )
    or public.has_business_role(business_id, array['owner', 'admin'])
);


-- =========================================
-- KNOWLEDGE GAPS: GROUPING AND LINKS
-- =========================================

alter table public.knowledge_gaps
    -- The question with case, punctuation and
    -- spacing removed, hashed. Two gaps with the
    -- same key are the same question.
    add column question_key text,

    add column occurrence_count integer not null default 1
        check (occurrence_count >= 1),

    add column last_seen_at timestamptz,

    -- The published document that answers a
    -- resolved gap, and its version at that time.
    add column linked_document_id uuid
        references public.knowledge_documents(id) on delete set null,

    add column linked_document_version integer,

    add column resolved_by uuid
        references auth.users(id) on delete set null,

    add column resolved_at timestamptz;


create function public.knowledge_question_key(question text)
returns text
language sql
immutable
set search_path = ''
as $$
    select md5(
        coalesce(
            nullif(
                btrim(
                    regexp_replace(
                        regexp_replace(
                            lower(question),
                            '[^[:alnum:][:space:]]', '', 'g'
                        ),
                        '\s+', ' ', 'g'
                    )
                ),
                ''
            ),
            lower(btrim(question))
        )
    );
$$;

revoke execute on function public.knowledge_question_key(text)
from public, anon, authenticated;


-- Existing gaps: give each a key, then fold open
-- gaps that ask the same question into the earliest
-- one. Its count and "last asked" date keep what
-- the folded rows recorded.

update public.knowledge_gaps
set question_key = public.knowledge_question_key(question),
    last_seen_at = created_at;

with ranked as (
    select
        id,
        row_number() over (
            partition by business_id, question_key
            order by created_at, id
        ) as position,
        count(*) over (
            partition by business_id, question_key
        ) as total,
        max(created_at) over (
            partition by business_id, question_key
        ) as latest
    from public.knowledge_gaps
    where status = 'open'
)
update public.knowledge_gaps g
set occurrence_count = ranked.total,
    last_seen_at = ranked.latest
from ranked
where ranked.id = g.id
  and ranked.position = 1
  and ranked.total > 1;

with ranked as (
    select
        id,
        row_number() over (
            partition by business_id, question_key
            order by created_at, id
        ) as position
    from public.knowledge_gaps
    where status = 'open'
)
delete from public.knowledge_gaps g
using ranked
where ranked.id = g.id
  and ranked.position > 1;

alter table public.knowledge_gaps
    alter column question_key set not null,
    alter column last_seen_at set not null;

-- One open gap per question.
create unique index knowledge_gaps_open_question_idx
on public.knowledge_gaps (business_id, question_key)
where status = 'open';

create index knowledge_gaps_business_seen_idx
on public.knowledge_gaps (business_id, last_seen_at desc);


create function public.knowledge_gaps_before_insert()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    if new.question_key is null then
        new.question_key := public.knowledge_question_key(new.question);
    end if;

    if new.last_seen_at is null then
        new.last_seen_at := new.created_at;
    end if;

    return new;

end;
$$;

create function public.knowledge_gaps_before_update()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    document_version integer;
begin

    new.business_id := old.business_id;
    new.question := old.question;
    new.question_key := old.question_key;
    new.created_at := old.created_at;

    if new.status = 'resolved' and old.status <> 'resolved' then

        -- Resolved means answered: by a published
        -- document of the same business.
        select d.version into document_version
        from public.knowledge_documents d
        where d.id = new.linked_document_id
          and d.business_id = new.business_id
          and d.status = 'published';

        if not found then

            raise exception
                'A resolved gap names the published document that answers it.'
                using errcode = '23514';

        end if;

        new.linked_document_version := document_version;

        new.resolved_at := now();

        new.resolved_by := auth.uid();

    elsif new.status = 'resolved' then

        -- The link is changed by reopening the gap.
        new.linked_document_id := old.linked_document_id;
        new.linked_document_version := old.linked_document_version;
        new.resolved_at := old.resolved_at;
        new.resolved_by := old.resolved_by;

    else

        new.linked_document_id := null;
        new.linked_document_version := null;
        new.resolved_at := null;
        new.resolved_by := null;

    end if;

    return new;

end;
$$;

revoke execute on function
    public.knowledge_gaps_before_insert(),
    public.knowledge_gaps_before_update()
from public, anon, authenticated;

create trigger knowledge_gaps_before_insert
before insert on public.knowledge_gaps
for each row
execute function public.knowledge_gaps_before_insert();

create trigger knowledge_gaps_before_update
before update on public.knowledge_gaps
for each row
execute function public.knowledge_gaps_before_update();

grant update (linked_document_id)
on public.knowledge_gaps
to authenticated;


-- Record an unanswered question. The same question
-- asked again raises the count on the open gap.
-- Called by the backend with its own key.

create function public.record_knowledge_gap(
    target_business uuid,
    gap_question text,
    gap_category text,
    gap_key text
)
returns uuid
language sql
set search_path = ''
as $$
    insert into public.knowledge_gaps as g (
        business_id, question, category, question_key
    )
    values (
        target_business, gap_question, gap_category, gap_key
    )
    on conflict (business_id, question_key) where status = 'open'
    do update set
        occurrence_count = g.occurrence_count + 1,
        last_seen_at = now()
    returning g.id;
$$;

revoke execute on function
    public.record_knowledge_gap(uuid, text, text, text)
from public, anon, authenticated;

grant execute on function
    public.record_knowledge_gap(uuid, text, text, text)
to service_role;


-- =========================================
-- PUBLISH A DRAFT
-- =========================================
-- Runs with the caller's own rights, so the rules
-- of migration 005 decide who may publish: owners
-- and administrators. For anyone else the document
-- cannot be written and nothing changes.
--
-- Error codes: CS404 the draft is gone, CS409 the
-- draft or the document changed since the caller
-- read it, 42501 the caller may not publish.

create function public.publish_knowledge_draft(
    target_business uuid,
    target_draft uuid,
    expected_draft_version integer,
    expected_document_version integer
)
returns setof public.knowledge_documents
language plpgsql
set search_path = ''
as $$
declare
    draft public.knowledge_drafts;
    document public.knowledge_documents;
begin

    select * into draft
    from public.knowledge_drafts d
    where d.id = target_draft
      and d.business_id = target_business;

    if not found then

        raise exception 'Draft not found.'
            using errcode = 'CS404';

    end if;

    if expected_draft_version is not null
       and draft.version <> expected_draft_version then

        raise exception 'The draft changed.'
            using errcode = 'CS409';

    end if;

    if draft.document_id is null then

        insert into public.knowledge_documents (
            business_id, ref, category, title,
            keywords, content, status, updated_by
        )
        values (
            draft.business_id,
            'KB-' || upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 6)),
            draft.category, draft.title,
            draft.keywords, draft.content, 'published', auth.uid()
        )
        returning * into document;

    else

        select * into document
        from public.knowledge_documents d
        where d.id = draft.document_id;

        if found
           and expected_document_version is not null
           and document.version <> expected_document_version then

            raise exception 'The document changed.'
                using errcode = 'CS409';

        end if;

        update public.knowledge_documents d
        set category = draft.category,
            title = draft.title,
            keywords = draft.keywords,
            content = draft.content,
            status = 'published',
            updated_by = auth.uid()
        where d.id = draft.document_id
          and d.business_id = draft.business_id
          and (
              expected_document_version is null
              or d.version = expected_document_version
          )
        returning * into document;

        if not found then

            raise exception 'Only owners and administrators can publish.'
                using errcode = '42501';

        end if;

    end if;

    -- The gap this draft was written for is now
    -- answered by the document.
    if draft.gap_id is not null then

        update public.knowledge_gaps g
        set status = 'resolved',
            linked_document_id = document.id
        where g.id = draft.gap_id
          and g.business_id = draft.business_id
          and g.status = 'open';

    end if;

    delete from public.knowledge_drafts d
    where d.id = draft.id;

    return next document;

end;
$$;

revoke execute on function
    public.publish_knowledge_draft(uuid, uuid, integer, integer)
from public, anon;

grant execute on function
    public.publish_knowledge_draft(uuid, uuid, integer, integer)
to authenticated, service_role;


-- =========================================
-- RETENTION: GAPS AGE FROM WHEN LAST ASKED
-- =========================================
-- As migration 006, except that a knowledge gap is
-- kept while customers are still asking it.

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

    return jsonb_build_object(
        'leads', deleted_leads,
        'support_tickets', deleted_tickets,
        'knowledge_gaps', deleted_gaps
    );

end;
$$;
