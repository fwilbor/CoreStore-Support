-- =========================================
-- CORESTORE SUPPORT
-- Migration 005: Database-Managed Business
-- Profiles and Knowledge (v0.7 foundation)
-- =========================================
--
-- Moves each business's profile and knowledge
-- base out of JSON files and into the database,
-- so that:
--
--   * one deployment can serve several businesses;
--   * owners and administrators can edit their own
--     profile and knowledge without a redeploy;
--   * every knowledge change is versioned.
--
-- Roles start to matter here:
--
--   owner, admin  read and edit
--   agent         read only
--
-- The customer assistant reads PUBLISHED documents
-- through the service role. Administrators read and
-- write as the signed-in user, so the row-level
-- security policies below apply.


-- =========================================
-- BUSINESS PROFILE
-- =========================================

alter table public.businesses
    add column description text not null default ''
        check (char_length(description) <= 1000),

    add column products_and_services text[] not null default '{}'
        check (cardinality(products_and_services) <= 20),

    add column business_hours text not null default 'Not specified'
        check (char_length(business_hours) <= 200),

    add column contact_email text
        check (char_length(contact_email) <= 254),

    add column website text
        check (char_length(website) <= 200),

    add column pricing_policy text not null
        default 'Pricing must be confirmed by a business representative.'
        check (char_length(pricing_policy) <= 500),

    add column tone text not null
        default 'Professional, friendly, knowledgeable and concise'
        check (char_length(tone) <= 200),

    add column escalation_policy text not null
        default 'Refer questions requiring confirmation to a human business representative.'
        check (char_length(escalation_policy) <= 500),

    add column updated_at timestamptz not null default now();


-- =========================================
-- ROLE CHECK
-- =========================================
-- Like is_business_member (migration 004), but
-- also requires one of the given roles.

create function public.has_business_role(
    target_business uuid,
    allowed_roles text[]
)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
    select exists (
        select 1
        from public.business_members m
        where m.business_id = target_business
          and m.user_id = (select auth.uid())
          and m.role = any (allowed_roles)
    );
$$;

revoke execute on function public.has_business_role(uuid, text[])
from public, anon;

grant execute on function public.has_business_role(uuid, text[])
to authenticated;


-- Owners and administrators may edit their
-- business profile (these columns only).

grant update (
    name,
    industry,
    description,
    products_and_services,
    business_hours,
    contact_email,
    website,
    pricing_policy,
    tone,
    escalation_policy,
    updated_at
)
on public.businesses
to authenticated, service_role;

create policy "Owners and admins update their business"
on public.businesses
for update
to authenticated
using (public.has_business_role(id, array['owner', 'admin']))
with check (public.has_business_role(id, array['owner', 'admin']));


-- =========================================
-- KNOWLEDGE DOCUMENTS
-- =========================================

create table public.knowledge_documents (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    -- Short reference shown to customers as a
    -- source, for example KB001.
    ref text not null
        check (char_length(ref) between 1 and 20),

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

    -- Only published documents reach customers.
    status text not null default 'published'
        check (status in ('draft', 'published', 'archived')),

    version integer not null default 1,

    updated_by uuid
        references auth.users(id) on delete set null,

    created_at timestamptz not null default now(),

    updated_at timestamptz not null default now(),

    unique (business_id, ref)
);

create index knowledge_documents_business_status_idx
on public.knowledge_documents (business_id, status);


-- =========================================
-- KNOWLEDGE DOCUMENT HISTORY
-- =========================================
-- Every change keeps the previous version.

create table public.knowledge_document_versions (
    document_id uuid not null
        references public.knowledge_documents(id) on delete cascade,

    version integer not null,

    business_id uuid not null
        references public.businesses(id) on delete cascade,

    category text not null,

    title text not null,

    keywords text[] not null,

    content text not null,

    status text not null,

    updated_by uuid,

    -- When this version was current
    valid_from timestamptz not null,

    valid_to timestamptz not null default now(),

    primary key (document_id, version)
);


create function public.record_knowledge_document_version()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin

    -- A document never moves to another business.
    new.business_id := old.business_id;
    new.ref := old.ref;
    new.created_at := old.created_at;

    if (
        new.category, new.title, new.keywords,
        new.content, new.status
    ) is not distinct from (
        old.category, old.title, old.keywords,
        old.content, old.status
    ) then

        new.version := old.version;
        new.updated_at := old.updated_at;

        return new;

    end if;

    insert into public.knowledge_document_versions (
        document_id, version, business_id, category,
        title, keywords, content, status,
        updated_by, valid_from
    )
    values (
        old.id, old.version, old.business_id, old.category,
        old.title, old.keywords, old.content, old.status,
        old.updated_by, old.updated_at
    );

    new.version := old.version + 1;
    new.updated_at := now();

    return new;

end;
$$;

revoke execute on function public.record_knowledge_document_version()
from public, anon, authenticated;

create trigger knowledge_documents_versioning
before update on public.knowledge_documents
for each row
execute function public.record_knowledge_document_version();


-- =========================================
-- SECURITY
-- =========================================

alter table public.knowledge_documents
enable row level security;

alter table public.knowledge_document_versions
enable row level security;

revoke all on table
    public.knowledge_documents,
    public.knowledge_document_versions
from public, anon, authenticated;


-- Service role: the customer assistant reads
-- published documents; the development token
-- (which acts as owner) reads and edits.

grant select, insert, update
on public.knowledge_documents
to service_role;

grant select
on public.knowledge_document_versions
to service_role;


-- Members read; owners and admins write. Documents
-- are archived, never deleted, so no delete grant.

grant select on public.knowledge_documents to authenticated;

grant insert (
    business_id, ref, category, title,
    keywords, content, status, updated_by
)
on public.knowledge_documents
to authenticated;

grant update (
    category, title, keywords,
    content, status, updated_by
)
on public.knowledge_documents
to authenticated;

grant select on public.knowledge_document_versions to authenticated;


create policy "Members read knowledge documents"
on public.knowledge_documents
for select
to authenticated
using (public.is_business_member(business_id));

create policy "Owners and admins add knowledge documents"
on public.knowledge_documents
for insert
to authenticated
with check (
    public.has_business_role(business_id, array['owner', 'admin'])
);

create policy "Owners and admins edit knowledge documents"
on public.knowledge_documents
for update
to authenticated
using (
    public.has_business_role(business_id, array['owner', 'admin'])
)
with check (
    public.has_business_role(business_id, array['owner', 'admin'])
);

create policy "Members read knowledge history"
on public.knowledge_document_versions
for select
to authenticated
using (public.is_business_member(business_id));


-- =========================================
-- DEVELOPMENT BUSINESS: PROFILE AND KNOWLEDGE
-- =========================================
-- Copies backend/business_config.json and
-- backend/knowledge_base.json into the database
-- for the development business from migration 001.
-- Does nothing if that business does not exist.

update public.businesses
set
    description = 'An AI business solutions company focused on helping small businesses improve productivity, customer engagement and operational efficiency.',
    products_and_services = array[
        'AI customer support',
        'AI voice assistants',
        'Lead management and customer engagement',
        'AI marketing and content creation',
        'Intelligent business automation'
    ],
    business_hours = 'Not specified',
    website = 'https://corestoreai.com',
    pricing_policy = 'Pricing must be confirmed by a business representative.',
    tone = 'Professional, friendly, knowledgeable and concise',
    escalation_policy = 'Refer questions requiring confirmation to a human business representative.'
where id = '11111111-1111-4111-8111-111111111111';


insert into public.knowledge_documents (
    business_id, ref, category, title, keywords, content
)
select b.id, seed.ref, seed.category, seed.title, seed.keywords, seed.content
from public.businesses b
cross join (
    values
    (
        'KB001', 'services', 'CoreStore Support',
        array['support', 'chatbot', 'customer', 'service', 'assistant', 'chat'],
        'CoreStore Support is an AI customer service solution currently in development. It is designed to answer business-specific questions and identify inquiries requiring human assistance.'
    ),
    (
        'KB002', 'services', 'CoreStore Voice',
        array['voice', 'phone', 'call', 'receptionist'],
        'CoreStore Voice is a planned solution designed to help businesses manage telephone inquiries using artificial intelligence. Commercial availability has not been established.'
    ),
    (
        'KB003', 'services', 'CoreStore Connect',
        array['lead', 'leads', 'sales', 'follow-up', 'prospect', 'crm'],
        'CoreStore Connect is a planned customer engagement solution focused on lead management and customer follow-up.'
    ),
    (
        'KB004', 'services', 'CoreStore Content',
        array['marketing', 'content', 'social', 'advertising'],
        'CoreStore Content is a planned AI marketing solution focused on helping businesses create and manage marketing content.'
    ),
    (
        'KB005', 'services', 'CoreStore Agent',
        array['agent', 'automation', 'workflow', 'productivity'],
        'CoreStore Agent is a planned business automation solution designed to assist with repetitive workflows.'
    ),
    (
        'KB006', 'pricing', 'Pricing Policy',
        array['price', 'pricing', 'cost', 'quote', 'subscription', 'fee'],
        'Commercial pricing has not been finalized. All pricing inquiries must be referred to a business representative.'
    ),
    (
        'KB007', 'onboarding', 'Business Discovery',
        array['onboarding', 'implementation', 'consultation', 'setup', 'discovery', 'start'],
        'The proposed CoreStore AI onboarding process begins by identifying business challenges, evaluating workflows, selecting appropriate AI solutions and establishing measurable objectives.'
    ),
    (
        'KB008', 'privacy', 'Responsible AI',
        array['privacy', 'security', 'password', 'data', 'confidential'],
        'CoreStore Support should not request passwords, payment card information or confidential personal information. Production data privacy policies are still under development.'
    )
) as seed (ref, category, title, keywords, content)
where b.id = '11111111-1111-4111-8111-111111111111';
