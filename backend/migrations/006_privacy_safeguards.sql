-- =========================================
-- CORESTORE SUPPORT
-- Migration 006: Privacy Safeguards (IMP-014)
-- =========================================
--
-- 1. Retention: each business chooses how long
--    customer records are kept. Older leads,
--    support tickets (with their chat transcripts)
--    and knowledge gaps are deleted automatically.
--
-- 2. Erasure: owners and administrators can delete
--    everything held about one customer, by email
--    address, to answer a deletion request.
--
-- Deleting is limited to owners and administrators
-- of the business, and to the backend's scheduled
-- clean-up.


-- =========================================
-- RETENTION PERIOD
-- =========================================

alter table public.businesses
    add column retention_days integer not null default 365
        check (retention_days between 30 and 1095);

grant update (retention_days)
on public.businesses
to authenticated, service_role;


-- =========================================
-- DELETION BY OWNERS AND ADMINISTRATORS
-- =========================================

grant delete
on public.leads, public.support_tickets, public.knowledge_gaps
to authenticated;

create policy "Owners and admins delete leads"
on public.leads for delete to authenticated
using (public.has_business_role(business_id, array['owner', 'admin']));

create policy "Owners and admins delete tickets"
on public.support_tickets for delete to authenticated
using (public.has_business_role(business_id, array['owner', 'admin']));

create policy "Owners and admins delete knowledge gaps"
on public.knowledge_gaps for delete to authenticated
using (public.has_business_role(business_id, array['owner', 'admin']));


-- =========================================
-- ERASE ONE CUSTOMER'S RECORDS
-- =========================================
-- Runs with the caller's own rights, so the
-- policies above decide what may be deleted.
-- The email is matched exactly, ignoring case.
-- Knowledge gaps hold no contact details (they
-- are redacted before storage).

create function public.erase_customer_records(
    target_business uuid,
    target_email text
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    deleted_leads integer;
    deleted_tickets integer;
begin

    delete from public.leads
    where business_id = target_business
      and lower(email) = lower(btrim(target_email));

    get diagnostics deleted_leads = row_count;

    delete from public.support_tickets
    where business_id = target_business
      and lower(email) = lower(btrim(target_email));

    get diagnostics deleted_tickets = row_count;

    return jsonb_build_object(
        'leads', deleted_leads,
        'support_tickets', deleted_tickets
    );

end;
$$;

revoke execute on function public.erase_customer_records(uuid, text)
from public, anon;

grant execute on function public.erase_customer_records(uuid, text)
to authenticated, service_role;


-- =========================================
-- SCHEDULED CLEAN-UP
-- =========================================
-- Deletes records older than each business's
-- retention period. Called once a day by the
-- backend (retention.py), with the service role.

create function public.purge_expired_records()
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
      and r.created_at < now() - make_interval(days => b.retention_days);

    get diagnostics deleted_gaps = row_count;

    return jsonb_build_object(
        'leads', deleted_leads,
        'support_tickets', deleted_tickets,
        'knowledge_gaps', deleted_gaps
    );

end;
$$;

revoke execute on function public.purge_expired_records()
from public, anon, authenticated;

grant execute on function public.purge_expired_records()
to service_role;
