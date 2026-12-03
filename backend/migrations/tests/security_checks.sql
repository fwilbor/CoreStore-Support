-- =========================================
-- CORESTORE SUPPORT: database security tests
-- Run after supabase_stub.sql and all migrations.
-- Any failed check raises an error and stops.
-- =========================================

\set ON_ERROR_STOP on


-- =========================================
-- TEST HELPERS
-- =========================================

create schema test;

grant usage on schema test to anon, authenticated, service_role;

create function test.expect(condition boolean, message text)
returns void
language plpgsql
as $$
begin
    if condition is not true then
        raise exception 'FAILED: %', message;
    end if;
    raise notice 'ok: %', message;
end;
$$;

-- Rows changed by a statement, as the current role.
create function test.affected(statement text)
returns integer
language plpgsql
as $$
declare
    changed integer;
begin
    execute statement;
    get diagnostics changed = row_count;
    return changed;
end;
$$;

-- True if the database refuses the statement
-- (missing privilege or row-level security).
create function test.denied(statement text)
returns boolean
language plpgsql
as $$
begin
    execute statement;
    return false;
exception
    when insufficient_privilege then
        return true;
end;
$$;

-- Act as a signed-in user for this transaction.
create function test.sign_in(user_id uuid)
returns void
language plpgsql
as $$
begin
    perform set_config('request.jwt.claim.sub', user_id::text, true);
    set local role authenticated;
end;
$$;


-- =========================================
-- FIXTURES
-- =========================================
-- Business A is the development business from
-- migration 001. Business B is a second tenant.

insert into public.businesses (id, name, industry)
values ('22222222-2222-4222-8222-222222222222', 'Second Business', 'Retail');

insert into auth.users (id, email) values
    ('aaaaaaaa-0000-4000-8000-000000000001', 'owner-a@example.com'),
    ('aaaaaaaa-0000-4000-8000-000000000002', 'agent-a@example.com'),
    ('aaaaaaaa-0000-4000-8000-000000000003', 'admin-a@example.com'),
    ('bbbbbbbb-0000-4000-8000-000000000001', 'owner-b@example.com'),
    ('cccccccc-0000-4000-8000-000000000001', 'outsider@example.com');

insert into public.business_members (business_id, user_id, role) values
    ('11111111-1111-4111-8111-111111111111', 'aaaaaaaa-0000-4000-8000-000000000001', 'owner'),
    ('11111111-1111-4111-8111-111111111111', 'aaaaaaaa-0000-4000-8000-000000000002', 'agent'),
    ('11111111-1111-4111-8111-111111111111', 'aaaaaaaa-0000-4000-8000-000000000003', 'admin'),
    ('22222222-2222-4222-8222-222222222222', 'bbbbbbbb-0000-4000-8000-000000000001', 'owner');

insert into public.leads (business_id, name, email, interest, consent) values
    ('11111111-1111-4111-8111-111111111111', 'Lead A', 'a@example.com', 'Support', true),
    ('22222222-2222-4222-8222-222222222222', 'Lead B', 'b@example.com', 'Support', true);

insert into public.support_tickets (business_id, email, subject, description, consent) values
    ('11111111-1111-4111-8111-111111111111', 'a@example.com', 'Ticket A', 'Help', true),
    ('22222222-2222-4222-8222-222222222222', 'b@example.com', 'Ticket B', 'Help', true);

insert into public.knowledge_gaps (business_id, question, category) values
    ('11111111-1111-4111-8111-111111111111', 'Question A', 'other'),
    ('22222222-2222-4222-8222-222222222222', 'Question B', 'other');

insert into public.knowledge_documents (business_id, ref, category, title, content) values
    ('22222222-2222-4222-8222-222222222222', 'KB001', 'general', 'B document', 'Private to business B.');


-- =========================================
-- MIGRATION 005 SEED
-- =========================================

select test.expect(
    (select count(*) from public.knowledge_documents
     where business_id = '11111111-1111-4111-8111-111111111111') = 8,
    'development business has its 8 knowledge documents'
);

select test.expect(
    (select cardinality(products_and_services) from public.businesses
     where id = '11111111-1111-4111-8111-111111111111') = 5,
    'development business profile is filled in'
);


-- =========================================
-- NOT SIGNED IN (anon)
-- =========================================

begin;
set local role anon;

select test.expect(test.denied('select 1 from public.leads'), 'anon cannot read leads');
select test.expect(test.denied('select 1 from public.support_tickets'), 'anon cannot read tickets');
select test.expect(test.denied('select 1 from public.knowledge_gaps'), 'anon cannot read knowledge gaps');
select test.expect(test.denied('select 1 from public.businesses'), 'anon cannot read businesses');
select test.expect(test.denied('select 1 from public.business_members'), 'anon cannot read memberships');
select test.expect(test.denied('select 1 from public.knowledge_documents'), 'anon cannot read knowledge documents');
select test.expect(test.denied('select 1 from public.knowledge_document_versions'), 'anon cannot read knowledge history');
select test.expect(
    test.denied($$select public.is_business_member('11111111-1111-4111-8111-111111111111')$$),
    'anon cannot call is_business_member'
);
select test.expect(
    test.denied($$select public.has_business_role('11111111-1111-4111-8111-111111111111', array['owner'])$$),
    'anon cannot call has_business_role'
);

rollback;


-- =========================================
-- SIGNED IN WITHOUT A BUSINESS
-- =========================================

begin;
select test.sign_in('cccccccc-0000-4000-8000-000000000001');

select test.expect((select count(*) from public.leads) = 0, 'outsider sees no leads');
select test.expect((select count(*) from public.support_tickets) = 0, 'outsider sees no tickets');
select test.expect((select count(*) from public.knowledge_gaps) = 0, 'outsider sees no knowledge gaps');
select test.expect((select count(*) from public.businesses) = 0, 'outsider sees no businesses');
select test.expect((select count(*) from public.business_members) = 0, 'outsider sees no memberships');
select test.expect((select count(*) from public.knowledge_documents) = 0, 'outsider sees no knowledge documents');
select test.expect(
    test.denied($$insert into public.business_members (business_id, user_id, role)
                  values ('11111111-1111-4111-8111-111111111111', 'cccccccc-0000-4000-8000-000000000001', 'owner')$$),
    'outsider cannot add themselves to a business'
);
select test.expect(
    test.denied($$insert into public.knowledge_documents (business_id, ref, category, title, content)
                  values ('11111111-1111-4111-8111-111111111111', 'X1', 'general', 'x', 'x')$$),
    'outsider cannot add knowledge documents'
);

rollback;


-- =========================================
-- AGENT OF BUSINESS A (read, change status)
-- =========================================

begin;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    (select array_agg(name) from public.leads) = array['Lead A'],
    'agent sees only their business''s leads'
);
select test.expect(
    (select array_agg(subject) from public.support_tickets) = array['Ticket A'],
    'agent sees only their business''s tickets'
);
select test.expect(
    (select array_agg(question) from public.knowledge_gaps) = array['Question A'],
    'agent sees only their business''s knowledge gaps'
);
select test.expect(
    (select array_agg(name) from public.businesses) = array['CoreStore AI'],
    'agent sees only their own business'
);
select test.expect(
    (select count(*) from public.business_members) = 1,
    'agent sees only their own membership'
);
select test.expect(
    (select count(*) from public.knowledge_documents) = 8,
    'agent reads their business''s knowledge documents'
);

select test.expect(
    test.affected($$update public.leads set status = 'contacted' where name = 'Lead A'$$) = 1,
    'agent can change a lead''s status'
);
select test.expect(
    test.affected($$update public.leads set status = 'contacted' where name = 'Lead B'$$) = 0,
    'agent cannot change another business''s lead'
);
select test.expect(
    test.denied($$update public.leads set email = 'changed@example.com'$$),
    'agent cannot change a lead''s other columns'
);
select test.expect(
    test.denied($$update public.leads set business_id = '22222222-2222-4222-8222-222222222222'$$),
    'agent cannot move a lead to another business'
);
select test.expect(
    test.denied($$update public.support_tickets set description = 'changed'$$),
    'agent cannot change a ticket''s other columns'
);
select test.expect(test.affected('delete from public.leads') = 0, 'agent cannot delete leads');
select test.expect(test.affected('delete from public.support_tickets') = 0, 'agent cannot delete tickets');
select test.expect(
    (select public.erase_customer_records('11111111-1111-4111-8111-111111111111', 'a@example.com'))
        = '{"leads": 0, "support_tickets": 0}'::jsonb,
    'agent cannot erase a customer''s records'
);
select test.expect(
    test.affected('update public.businesses set retention_days = 30') = 0,
    'agent cannot change the retention period'
);
select test.expect(
    test.denied('select public.purge_expired_records()'),
    'agent cannot run the clean-up'
);
select test.expect(
    test.denied($$insert into public.leads (business_id, name, email, interest, consent)
                  values ('11111111-1111-4111-8111-111111111111', 'x', 'x@example.com', 'x', true)$$),
    'agent cannot insert leads directly'
);
select test.expect(
    test.denied($$update public.business_members set role = 'owner'$$),
    'agent cannot promote themselves'
);

-- Role-based permissions (migration 005)
select test.expect(
    test.denied($$insert into public.knowledge_documents (business_id, ref, category, title, content)
                  values ('11111111-1111-4111-8111-111111111111', 'X1', 'general', 'x', 'x')$$),
    'agent cannot add knowledge documents'
);
select test.expect(
    test.affected($$update public.knowledge_documents set content = 'changed'$$) = 0,
    'agent cannot edit knowledge documents'
);
select test.expect(
    test.affected($$update public.businesses set description = 'changed'$$) = 0,
    'agent cannot edit the business profile'
);

rollback;


-- =========================================
-- OWNER OF BUSINESS A (read and edit)
-- =========================================

begin;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');

select test.expect(
    (select count(*) from public.knowledge_documents
     where business_id = '22222222-2222-4222-8222-222222222222') = 0,
    'owner cannot read another business''s knowledge'
);
select test.expect(
    test.affected($$insert into public.knowledge_documents (business_id, ref, category, title, content)
                    values ('11111111-1111-4111-8111-111111111111', 'KB-NEW', 'general', 'Opening hours', 'Open 9 to 5.')$$) = 1,
    'owner can add a knowledge document'
);
select test.expect(
    test.denied($$insert into public.knowledge_documents (business_id, ref, category, title, content)
                  values ('22222222-2222-4222-8222-222222222222', 'KB-NEW', 'general', 'x', 'x')$$),
    'owner cannot add knowledge to another business'
);
select test.expect(
    test.affected($$update public.knowledge_documents set content = 'changed'
                    where business_id = '22222222-2222-4222-8222-222222222222'$$) = 0,
    'owner cannot edit another business''s knowledge'
);

-- Versioning
select test.expect(
    test.affected($$update public.knowledge_documents set content = 'Open 8 to 6.' where ref = 'KB-NEW'$$) = 1,
    'owner can edit a knowledge document'
);
select test.expect(
    (select version from public.knowledge_documents where ref = 'KB-NEW') = 2,
    'editing increases the version'
);
select test.expect(
    (select v.content from public.knowledge_document_versions v
     join public.knowledge_documents d on d.id = v.document_id
     where d.ref = 'KB-NEW' and v.version = 1) = 'Open 9 to 5.',
    'the previous version is kept in history'
);
select test.affected($$update public.knowledge_documents set content = 'Open 8 to 6.' where ref = 'KB-NEW'$$);
select test.expect(
    (select version from public.knowledge_documents where ref = 'KB-NEW') = 2,
    'saving without changes keeps the version'
);
select test.expect(
    test.affected($$update public.knowledge_documents set status = 'archived' where ref = 'KB-NEW'$$) = 1,
    'owner can archive a knowledge document'
);
select test.expect(
    (select version from public.knowledge_documents where ref = 'KB-NEW') = 3,
    'archiving is recorded as a new version'
);

select test.expect(
    test.denied($$update public.knowledge_documents
                  set business_id = '22222222-2222-4222-8222-222222222222'$$),
    'owner cannot move a document to another business'
);
select test.expect(
    test.denied('update public.knowledge_documents set version = 99'),
    'owner cannot set the version directly'
);
select test.expect(test.denied('delete from public.knowledge_documents'), 'documents cannot be deleted');
select test.expect(
    test.denied($$update public.knowledge_document_versions set content = 'rewritten'$$),
    'history cannot be rewritten'
);
-- Business profile
select test.expect(
    test.affected($$update public.businesses set description = 'Updated by the owner.'$$) = 1,
    'owner can edit only their own business profile'
);
select test.expect(
    test.denied($$update public.businesses set id = gen_random_uuid()$$),
    'owner cannot change the business ID'
);
select test.expect(
    test.denied($$update public.business_members set role = 'agent'$$),
    'owner cannot change memberships directly'
);

-- Privacy (migration 006)
select test.expect(
    test.affected('update public.businesses set retention_days = 90') = 1,
    'owner can change their own retention period'
);
select test.expect(
    test.denied('select public.purge_expired_records()'),
    'owner cannot run the clean-up directly'
);
select test.expect(
    (select public.erase_customer_records('22222222-2222-4222-8222-222222222222', 'b@example.com'))
        = '{"leads": 0, "support_tickets": 0}'::jsonb,
    'owner cannot erase another business''s customer'
);
select test.expect(
    (select public.erase_customer_records('11111111-1111-4111-8111-111111111111', '  A@Example.com '))
        = '{"leads": 1, "support_tickets": 1}'::jsonb,
    'owner can erase a customer''s records, ignoring case and spaces'
);
select test.expect(
    (select count(*) from public.leads) = 0
    and (select count(*) from public.support_tickets) = 0,
    'the erased customer''s records are gone'
);

rollback;

-- An underscore in an email must not act as a wildcard.
begin;
insert into public.leads (business_id, name, email, interest, consent) values
    ('11111111-1111-4111-8111-111111111111', 'Similar', 'aXb@example.com', 'x', true),
    ('11111111-1111-4111-8111-111111111111', 'Target', 'a_b@example.com', 'x', true);
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
select test.expect(
    (select public.erase_customer_records('11111111-1111-4111-8111-111111111111', 'a_b@example.com'))
        = '{"leads": 1, "support_tickets": 0}'::jsonb,
    'erasing matches the exact email only'
);
select test.expect(
    (select count(*) from public.leads where name = 'Similar') = 1,
    'a similar email address is left alone'
);
rollback;


-- =========================================
-- ADMIN OF BUSINESS A (same editing rights)
-- =========================================

begin;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000003');

select test.expect(
    test.affected($$update public.knowledge_documents set content = 'Edited by admin.' where ref = 'KB001'$$) = 1,
    'admin can edit a knowledge document'
);
select test.expect(
    test.affected($$update public.businesses set tone = 'Warm'$$) = 1,
    'admin can edit the business profile'
);

select test.expect(
    test.affected($$delete from public.leads where name = 'Lead A'$$) = 1,
    'admin can delete a lead'
);
select test.expect(
    test.affected($$delete from public.leads where name = 'Lead B'$$) = 0,
    'admin cannot delete another business''s lead'
);

rollback;


-- =========================================
-- OWNER OF BUSINESS B (the other tenant)
-- =========================================

begin;
select test.sign_in('bbbbbbbb-0000-4000-8000-000000000001');

select test.expect(
    (select array_agg(name) from public.leads) = array['Lead B'],
    'second business sees only its own leads'
);
select test.expect(
    (select array_agg(title) from public.knowledge_documents) = array['B document'],
    'second business sees only its own knowledge'
);
select test.expect(
    (select description from public.businesses) = '',
    'second business''s profile was not changed by business A'
);

rollback;


-- =========================================
-- SERVICE ROLE (the backend's secret key)
-- =========================================

begin;
set local role service_role;

select test.expect(
    (select count(*) from public.knowledge_documents where status = 'published') = 9,
    'backend reads published knowledge for every business'
);
select test.expect(
    test.affected($$insert into public.leads (business_id, name, email, interest, consent)
                    values ('11111111-1111-4111-8111-111111111111', 'New', 'n@example.com', 'x', true)$$) = 1,
    'backend can record a customer lead'
);
select test.expect(
    test.affected($$update public.businesses set tone = 'Formal'
                    where id = '11111111-1111-4111-8111-111111111111'$$) = 1,
    'development token (service role) can edit the business profile'
);

rollback;

-- =========================================
-- RETENTION CLEAN-UP (migration 006)
-- =========================================
-- Business A keeps records 30 days, business B
-- the default 365. Records are 100 days old.

begin;

update public.businesses set retention_days = 30
where id = '11111111-1111-4111-8111-111111111111';

insert into public.leads (business_id, name, email, interest, consent, created_at) values
    ('11111111-1111-4111-8111-111111111111', 'Old A', 'old@example.com', 'x', true, now() - interval '100 days'),
    ('22222222-2222-4222-8222-222222222222', 'Old B', 'old@example.com', 'x', true, now() - interval '100 days');

insert into public.support_tickets (business_id, email, subject, description, consent, created_at) values
    ('11111111-1111-4111-8111-111111111111', 'old@example.com', 'Old ticket', 'x', true, now() - interval '100 days');

insert into public.knowledge_gaps (business_id, question, category, created_at) values
    ('11111111-1111-4111-8111-111111111111', 'Old question', 'other', now() - interval '100 days');

set local role service_role;

select test.expect(
    (select public.purge_expired_records())
        = '{"leads": 1, "support_tickets": 1, "knowledge_gaps": 1}'::jsonb,
    'clean-up deletes records older than the business''s retention period'
);
select test.expect(
    (select array_agg(name order by name) from public.leads)
        = array['Lead A', 'Lead B', 'Old B'],
    'clean-up keeps recent records and other businesses'' records'
);

rollback;

-- The retention period has limits.
do $$
begin
    update public.businesses set retention_days = 5;
    raise exception 'FAILED: retention period below 30 days was accepted';
exception
    when check_violation then
        raise notice 'ok: retention period cannot be shorter than 30 days';
end;
$$;

\echo ALL DATABASE SECURITY CHECKS PASSED
