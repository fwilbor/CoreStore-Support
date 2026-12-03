-- =========================================
-- CORESTORE SUPPORT
-- Migration 004: Accounts and Tenant Isolation
-- (IMP-012, IMP-013)
-- =========================================
--
-- Replaces the shared administrator token with
-- Supabase Auth user accounts. Each user is linked
-- to one or more businesses through
-- business_members.
--
-- Administrator API requests query the database
-- AS THE SIGNED-IN USER (role "authenticated"), so
-- the row-level security policies below enforce
-- tenant isolation in the database itself, not
-- only in application code.
--
-- Public customer submissions (leads, tickets,
-- knowledge gaps) still use the service role.


-- =========================================
-- BUSINESS MEMBERSHIP
-- =========================================

create table public.business_members (
    business_id uuid not null
        references public.businesses(id) on delete cascade,

    user_id uuid not null
        references auth.users(id) on delete cascade,

    role text not null default 'agent'
        check (role in ('owner', 'admin', 'agent')),

    created_at timestamptz not null default now(),

    primary key (business_id, user_id)
);

create index business_members_user_idx
on public.business_members (user_id);

alter table public.business_members
enable row level security;

revoke all on table public.business_members
from public, anon, authenticated;

-- Memberships are managed by the service role
-- (Supabase dashboard / SQL) for now.
grant select, insert, update, delete
on public.business_members
to service_role;

grant select on public.business_members
to authenticated;

create policy "Users read their own memberships"
on public.business_members
for select
to authenticated
using (user_id = (select auth.uid()));


-- =========================================
-- MEMBERSHIP CHECK
-- =========================================
-- security definer avoids re-applying RLS on
-- business_members inside other tables' policies.

create function public.is_business_member(target_business uuid)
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
    );
$$;

revoke execute on function public.is_business_member(uuid)
from public, anon;

grant execute on function public.is_business_member(uuid)
to authenticated;


-- =========================================
-- MEMBER ACCESS TO BUSINESS RECORDS
-- =========================================
-- Members may read their business's records and
-- change ONLY the status column.

grant select on public.businesses to authenticated;

create policy "Members read their business"
on public.businesses
for select
to authenticated
using (public.is_business_member(id));


grant select on public.leads, public.support_tickets, public.knowledge_gaps
to authenticated;

grant update (status)
on public.leads, public.support_tickets, public.knowledge_gaps
to authenticated;


create policy "Members read leads"
on public.leads for select to authenticated
using (public.is_business_member(business_id));

create policy "Members update leads"
on public.leads for update to authenticated
using (public.is_business_member(business_id))
with check (public.is_business_member(business_id));


create policy "Members read tickets"
on public.support_tickets for select to authenticated
using (public.is_business_member(business_id));

create policy "Members update tickets"
on public.support_tickets for update to authenticated
using (public.is_business_member(business_id))
with check (public.is_business_member(business_id));


create policy "Members read knowledge gaps"
on public.knowledge_gaps for select to authenticated
using (public.is_business_member(business_id));

create policy "Members update knowledge gaps"
on public.knowledge_gaps for update to authenticated
using (public.is_business_member(business_id))
with check (public.is_business_member(business_id));


-- =========================================
-- FIRST OWNER (run separately, once)
-- =========================================
-- 1. Supabase dashboard → Authentication → Users →
--    Add user (email + password).
-- 2. Link that user to the business:
--
-- insert into public.business_members (business_id, user_id, role)
-- select '11111111-1111-4111-8111-111111111111', id, 'owner'
-- from auth.users
-- where email = 'owner@example.com';
