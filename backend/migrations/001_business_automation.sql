
-- =========================================
-- CORESTORE SUPPORT
-- Migration 001: Business Automation
-- =========================================

create table public.businesses (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    industry text not null,
    created_at timestamptz not null default now()
);


-- =========================================
-- CUSTOMER LEADS
-- =========================================

create table public.leads (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id),

    name text not null
        check (char_length(name) between 1 and 120),

    email text not null
        check (char_length(email) <= 254),

    interest text not null
        check (char_length(interest) between 1 and 500),

    consent boolean not null
        check (consent = true),

    status text not null default 'new'
        check (
            status in (
                'new',
                'contacted',
                'qualified',
                'closed'
            )
        ),

    created_at timestamptz not null default now()
);


-- =========================================
-- SUPPORT TICKETS
-- =========================================

create table public.support_tickets (
    id uuid primary key default gen_random_uuid(),

    business_id uuid not null
        references public.businesses(id),

    email text not null
        check (char_length(email) <= 254),

    subject text not null
        check (char_length(subject) between 1 and 150),

    description text not null
        check (
            char_length(description)
            between 1 and 2000
        ),

    consent boolean not null
        check (consent = true),

    status text not null default 'open'
        check (
            status in (
                'open',
                'in_progress',
                'resolved'
            )
        ),

    created_at timestamptz not null default now()
);


-- =========================================
-- INDEXES
-- =========================================

create index leads_business_created_idx
on public.leads (business_id, created_at desc);

create index tickets_business_created_idx
on public.support_tickets (
    business_id,
    created_at desc
);


-- =========================================
-- SECURITY
-- =========================================

alter table public.businesses
enable row level security;

alter table public.leads
enable row level security;

alter table public.support_tickets
enable row level security;


-- No direct browser database access.

revoke all on table
    public.businesses,
    public.leads,
    public.support_tickets
from public, anon, authenticated;


grant select on public.businesses
to service_role;

grant select, insert, update
on public.leads, public.support_tickets
to service_role;


-- =========================================
-- DEVELOPMENT BUSINESS
-- =========================================

insert into public.businesses (
    id,
    name,
    industry
)
values (
    '11111111-1111-4111-8111-111111111111',
    'CoreStore AI',
    'Artificial Intelligence and Technology'
);
