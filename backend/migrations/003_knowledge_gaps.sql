-- =========================================
-- CORESTORE SUPPORT
-- Migration 003: Knowledge Gaps (IMP-017)
-- =========================================

-- Customer questions the assistant could not answer
-- from the business profile or knowledge base.
-- Email addresses and long numbers are redacted by
-- the API before insert. Retention rules are tracked
-- under IMP-014.

create table public.knowledge_gaps (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id),

    question text not null
        check (char_length(question) between 1 and 2000),

    category text not null
        check (char_length(category) <= 40),

    status text not null default 'open'
        check (
            status in (
                'open',
                'resolved',
                'dismissed'
            )
        ),

    created_at timestamptz not null default now()
);


create index knowledge_gaps_business_created_idx
on public.knowledge_gaps (business_id, created_at desc);


-- =========================================
-- SECURITY (same model as migration 001)
-- =========================================

alter table public.knowledge_gaps
enable row level security;

revoke all on table public.knowledge_gaps
from public, anon, authenticated;

grant select, insert, update
on public.knowledge_gaps
to service_role;
