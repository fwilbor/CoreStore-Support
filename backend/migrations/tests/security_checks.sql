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
-- PUBLIC ADDRESSES (migration 007)
-- =========================================

select test.expect(
    (select slug from public.businesses
     where id = '11111111-1111-4111-8111-111111111111') = 'corestore-ai',
    'existing business gets a slug from its name'
);
select test.expect(
    (select slug from public.businesses
     where id = '22222222-2222-4222-8222-222222222222') ~ '^business-[0-9a-f]{12}$',
    'a business created without a slug gets a random one'
);

do $$
begin
    update public.businesses set slug = 'corestore-ai'
    where id = '22222222-2222-4222-8222-222222222222';
    raise exception 'FAILED: two businesses shared a slug';
exception
    when unique_violation then
        raise notice 'ok: a slug belongs to one business only';
end;
$$;

do $$
declare
    bad text;
begin
    foreach bad in array array['default', 'Has Spaces', 'ab', '-lead', 'a--b', '../x']
    loop
        begin
            update public.businesses set slug = bad
            where id = '22222222-2222-4222-8222-222222222222';
            raise exception 'FAILED: slug "%" was accepted', bad;
        exception
            when check_violation then null;
        end;
    end loop;
    raise notice 'ok: malformed and reserved slugs are rejected';
end;
$$;

begin;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
select test.expect(
    test.denied($$update public.businesses set slug = 'renamed'$$),
    'owner cannot change the slug'
);
select test.expect(
    test.denied('update public.businesses set active = false'),
    'owner cannot deactivate a business directly'
);
select test.expect(
    test.affected($$update public.businesses set timezone = 'America/Chicago',
                    allowed_origins = array['https://example.com']$$) = 1,
    'owner can set timezone and allowed websites'
);
rollback;


-- =========================================
-- CONVERSATIONS (migration 007)
-- =========================================

insert into public.conversations (id, business_id) values
    ('c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111'),
    ('c0000000-0000-4000-8000-00000000000b', '22222222-2222-4222-8222-222222222222');

-- Nobody but the backend can read or write them.
begin;
set local role anon;
select test.expect(test.denied('select 1 from public.conversations'), 'anon cannot read conversations');
select test.expect(test.denied('select 1 from public.conversation_messages'), 'anon cannot read conversation messages');
select test.expect(
    test.denied($$select public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        gen_random_uuid(), 'hi', 1800, 10, 200)$$),
    'anon cannot write to a conversation'
);
rollback;

begin;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
select test.expect(test.denied('select 1 from public.conversations'), 'owner cannot read customer conversations');
select test.expect(test.denied('select 1 from public.conversation_messages'), 'owner cannot read conversation messages');
select test.expect(
    test.denied($$select public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        gen_random_uuid(), 'hi', 1800, 10, 200)$$),
    'owner cannot write to a conversation'
);
select test.expect(
    test.denied('select public.purge_expired_conversations()'),
    'owner cannot delete conversations'
);
rollback;

-- The backend's chat turn.
begin;
set local role service_role;

select test.expect(
    public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        'd0000000-0000-4000-8000-000000000001', 'Do you sell bread?', 1800, 10, 200
    ) = '{"status": "new", "sequence_no": 1, "history": [], "intake": {}}'::jsonb,
    'first message is stored with an empty history and intake'
);
select test.expect(
    public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        'd0000000-0000-4000-8000-000000000001', 'Do you sell bread?', 1800, 10, 200
    ) = '{"status": "duplicate", "response": null}'::jsonb,
    'a repeated message is recognised while its answer is pending'
);
select test.expect(
    public.complete_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        1, 'Yes, fresh daily.', '{"answer": "Yes, fresh daily."}'::jsonb,
        '{"contact_intent": {"intent": "callback", "sequence_no": 1}}'::jsonb
    ),
    'the answer is stored'
);
select test.expect(
    not public.complete_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        1, 'A second answer.', '{}'::jsonb, '{"facts": {}}'::jsonb
    ),
    'a message is answered only once'
);
select test.expect(
    (select intake from public.conversations
     where id = 'c0000000-0000-4000-8000-00000000000a')
        = '{"contact_intent": {"intent": "callback", "sequence_no": 1}}'::jsonb,
    'a refused second answer does not change what was understood'
);
select test.expect(
    public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        'd0000000-0000-4000-8000-000000000001', 'Do you sell bread?', 1800, 10, 200
    ) = '{"status": "duplicate", "response": {"answer": "Yes, fresh daily."}}'::jsonb,
    'a repeated message gets the original answer back'
);
select test.expect(
    public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        'd0000000-0000-4000-8000-000000000002', 'How much is it?', 1800, 10, 200
    ) = '{"status": "new", "sequence_no": 3, "history": [
            {"role": "customer", "text": "Do you sell bread?", "sequence_no": 1},
            {"role": "assistant", "text": "Yes, fresh daily.", "sequence_no": 2}
         ], "intake": {"contact_intent": {"intent": "callback", "sequence_no": 1}}}'::jsonb,
    'a follow-up gets the earlier messages in order, and what was understood'
);
select test.expect(
    public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        'd0000000-0000-4000-8000-000000000003', 'And cakes?', 1800, 1, 200
    ) -> 'history' = '[{"role": "customer", "text": "How much is it?", "sequence_no": 3}]'::jsonb,
    'history is limited to the most recent messages'
);

-- Tenant boundary and limits
select test.expect(
    public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '22222222-2222-4222-8222-222222222222',
        gen_random_uuid(), 'hi', 1800, 10, 200
    ) = '{"status": "not_found"}'::jsonb,
    'a conversation cannot be used through another business'
);
select test.expect(
    not public.complete_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '22222222-2222-4222-8222-222222222222',
        3, 'x', '{}'::jsonb, '{}'::jsonb
    ),
    'an answer cannot be stored through another business'
);
select test.expect(
    public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        gen_random_uuid(), 'One more', 1800, 10, 4
    ) = '{"status": "full"}'::jsonb,
    'a conversation stops at its message limit'
);
select test.expect(
    (select count(*) from public.conversation_messages
     where conversation_id = 'c0000000-0000-4000-8000-00000000000b') = 0,
    'another business''s conversation is untouched'
);

-- Idle and absolute expiry
update public.conversations
set last_activity_at = now() - interval '31 minutes'
where id = 'c0000000-0000-4000-8000-00000000000a';

select test.expect(
    public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        gen_random_uuid(), 'Still there?', 1800, 10, 200
    ) = '{"status": "expired"}'::jsonb,
    'an idle session expires'
);

update public.conversations
set last_activity_at = now(), expires_at = now() - interval '1 minute'
where id = 'c0000000-0000-4000-8000-00000000000a';

select test.expect(
    public.begin_chat_turn(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        gen_random_uuid(), 'Still there?', 1800, 10, 200
    ) = '{"status": "expired"}'::jsonb,
    'a session ends at its absolute limit'
);

-- A lead keeps existing when its conversation is deleted.
insert into public.leads (business_id, name, email, interest, consent, conversation_id)
values ('11111111-1111-4111-8111-111111111111', 'From chat', 'chat@example.com', 'x', true,
        'c0000000-0000-4000-8000-00000000000a');

select test.expect(
    public.purge_expired_conversations() = 1,
    'clean-up deletes only expired conversations'
);
select test.expect(
    (select count(*) from public.conversation_messages) = 0,
    'messages are deleted with their conversation'
);
select test.expect(
    (select conversation_id is null from public.leads where name = 'From chat'),
    'a lead survives, with its conversation link cleared'
);
select test.expect(
    (select count(*) from public.conversations) = 1,
    'unexpired conversations are kept'
);

rollback;

-- A message cannot point at another business's conversation.
do $$
begin
    insert into public.conversation_messages
        (business_id, conversation_id, sequence_no, role, content)
    values
        ('22222222-2222-4222-8222-222222222222',
         'c0000000-0000-4000-8000-00000000000a', 1, 'customer', 'x');
    raise exception 'FAILED: cross-business message was accepted';
exception
    when foreign_key_violation then
        raise notice 'ok: a message cannot point at another business''s conversation';
end;
$$;


-- =========================================
-- INTELLIGENT INTAKE (migration 008)
-- =========================================

-- Browser roles cannot reach the backend-only tables
-- or create records through the functions.
begin;
set local role anon;

select test.expect(test.denied('select 1 from public.action_proposals'), 'anon cannot read proposals');
select test.expect(test.denied('select 1 from public.lead_qualifications'), 'anon cannot read lead qualifications');
select test.expect(test.denied('select 1 from public.consent_events'), 'anon cannot read consent events');
select test.expect(test.denied('select 1 from public.idempotency_keys'), 'anon cannot read idempotency keys');
select test.expect(test.denied('select 1 from public.usage_events'), 'anon cannot read usage');
select test.expect(
    test.denied($$select public.create_public_lead(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        1800, repeat('a', 64), repeat('b', 64), null,
        '{"name": "x", "email": "x@example.com", "interest": "x"}'::jsonb,
        '{"rule_version": "v", "priority": "unassessed"}'::jsonb, false, 'v1')$$),
    'anon cannot create a lead through the function'
);
select test.expect(
    test.denied($$select public.create_public_ticket(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        1800, repeat('a', 64), repeat('b', 64),
        '{"email": "x@example.com", "subject": "x", "description": "x"}'::jsonb,
        true, 20, 'v1')$$),
    'anon cannot create a ticket through the function'
);

rollback;

begin;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');

select test.expect(test.denied('select 1 from public.action_proposals'), 'owner cannot read proposals');
select test.expect(test.denied('select 1 from public.idempotency_keys'), 'owner cannot read idempotency keys');
select test.expect(test.denied('select 1 from public.usage_events'), 'owner cannot read usage');
select test.expect(
    test.denied($$insert into public.consent_events (business_id, lead_id, purpose, granted, notice_version)
                  select business_id, id, 'marketing', true, 'v1' from public.leads$$),
    'owner cannot write consent events'
);
select test.expect(
    test.denied($$insert into public.lead_qualifications (business_id, lead_id, rule_version, priority)
                  select business_id, id, 'v', 'unassessed' from public.leads$$),
    'owner cannot create a qualification'
);
select test.expect(
    test.denied($$select public.create_public_lead(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        1800, repeat('a', 64), repeat('b', 64), null,
        '{"name": "x", "email": "x@example.com", "interest": "x"}'::jsonb,
        '{"rule_version": "v", "priority": "unassessed"}'::jsonb, false, 'v1')$$),
    'owner cannot create a lead through the function'
);
select test.expect(
    test.denied('select public.purge_expired_idempotency_keys()'),
    'owner cannot run the idempotency clean-up'
);
select test.expect(
    test.affected($$update public.businesses set service_areas = array['Austin']$$) = 1,
    'owner can set their own service areas'
);

rollback;


-- The backend's lead flow: propose, confirm, create.
begin;
set local role service_role;

select public.begin_chat_turn(
    'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
    'd0000000-0000-4000-8000-000000000011', 'I want a kitchen renovation next month.', 1800, 10, 200
);
select public.complete_chat_turn(
    'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
    1, 'I can pass that on.', '{"answer": "I can pass that on."}'::jsonb, '{}'::jsonb
);

insert into public.action_proposals (id, business_id, conversation_id, type, expires_at) values
    ('e0000000-0000-4000-8000-000000000001', '11111111-1111-4111-8111-111111111111',
     'c0000000-0000-4000-8000-00000000000a', 'request_callback', now() + interval '15 minutes'),
    -- Already expired
    ('e0000000-0000-4000-8000-000000000002', '11111111-1111-4111-8111-111111111111',
     'c0000000-0000-4000-8000-00000000000a', 'request_callback', now() - interval '1 minute'),
    -- Another business's conversation
    ('e0000000-0000-4000-8000-000000000003', '22222222-2222-4222-8222-222222222222',
     'c0000000-0000-4000-8000-00000000000b', 'request_callback', now() + interval '15 minutes');

create function pg_temp.lead(key text, body text, proposal uuid, business uuid default '11111111-1111-4111-8111-111111111111')
returns jsonb
language sql
as $$
    select public.create_public_lead(
        'c0000000-0000-4000-8000-00000000000a', business,
        1800, repeat(key, 64), repeat(body, 64), proposal,
        '{"name": "Ada", "email": "ada@example.com", "phone": "555 010 9999", "interest": "Kitchen"}'::jsonb,
        '{"intent": "callback", "service_type": "kitchen renovation", "timeline": "next month",
          "evidence": {"timing": {"points": 20}}, "rule_version": "2026-12-v1",
          "score": 80, "priority": "high", "missing_fields": ["location"]}'::jsonb,
        true, '2026-12-02'
    );
$$;

select test.expect(
    pg_temp.lead('a', '1', 'e0000000-0000-4000-8000-000000000001') ->> 'status' = 'created',
    'a confirmed callback creates a lead'
);
select test.expect(
    (select (source, phone, conversation_id::text, status)
            = ('assistant_callback', '555 010 9999', 'c0000000-0000-4000-8000-00000000000a', 'new')
     from public.leads where name = 'Ada'),
    'the lead records its source, phone and conversation'
);
select test.expect(
    (select (q.business_id::text, q.intent, q.service_type, q.timeline, q.location, q.budget,
             q.rule_version, q.score, q.priority, q.missing_fields)
            = ('11111111-1111-4111-8111-111111111111', 'callback', 'kitchen renovation', 'next month',
               null, null, '2026-12-v1', 80, 'high', array['location'])
     from public.lead_qualifications q
     join public.leads l on l.id = q.lead_id where l.name = 'Ada') is not false
    and (select count(*) from public.lead_qualifications) = 1,
    'the lead gets its qualification; what was not stated stays null'
);
select test.expect(
    (select q.location is null and q.budget is null from public.lead_qualifications q),
    'location and budget were never stated, so they are null'
);
select test.expect(
    (select array_agg(purpose || ':' || granted order by purpose)
     from public.consent_events where lead_id is not null)
        = array['contact:true', 'marketing:true'],
    'each consent choice is its own event'
);
select test.expect(
    (select consumed_at is not null from public.action_proposals
     where id = 'e0000000-0000-4000-8000-000000000001'),
    'the proposal is used up'
);

-- AT-12: the same request again
select test.expect(
    pg_temp.lead('a', '1', 'e0000000-0000-4000-8000-000000000001')
        = jsonb_build_object(
            'status', 'replayed',
            'receipt', (select jsonb_build_object('id', id, 'status', status)
                        from public.leads where name = 'Ada')
        ),
    'the same request again returns the original receipt'
);
select test.expect(
    (select count(*) from public.leads where name = 'Ada') = 1
    and (select count(*) from public.consent_events where lead_id is not null) = 2,
    'the repeated request created nothing'
);

-- AT-13: the same key, a different body
select test.expect(
    pg_temp.lead('a', '2', null) = '{"status": "conflict"}'::jsonb,
    'the same key with a different body is refused'
);

-- A proposal works once, in time, in its own conversation
select test.expect(
    pg_temp.lead('b', '1', 'e0000000-0000-4000-8000-000000000001') = '{"status": "proposal_invalid"}'::jsonb,
    'a used proposal is refused'
);
select test.expect(
    pg_temp.lead('c', '1', 'e0000000-0000-4000-8000-000000000002') = '{"status": "proposal_invalid"}'::jsonb,
    'an expired proposal is refused'
);
select test.expect(
    pg_temp.lead('d', '1', 'e0000000-0000-4000-8000-000000000003') = '{"status": "proposal_invalid"}'::jsonb,
    'a proposal from another conversation is refused'
);
select test.expect(
    pg_temp.lead('e', '1', null, '22222222-2222-4222-8222-222222222222') = '{"status": "not_found"}'::jsonb,
    'a conversation cannot create a lead for another business'
);
select test.expect(
    (select count(*) from public.leads where name = 'Ada') = 1
    and (select count(*) from public.idempotency_keys) = 1,
    'refused requests created nothing and remembered nothing'
);

-- A separate, intentional request makes a second lead
select test.expect(
    pg_temp.lead('f', '1', null) ->> 'status' = 'created',
    'a new key without a proposal creates a second lead'
);
select test.expect(
    (select count(*) from public.leads where name = 'Ada' and source = 'web_form') = 1,
    'a lead without a proposal is a web form lead'
);

-- A broken qualification undoes the whole request
do $$
begin
    perform public.create_public_lead(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        1800, repeat('9', 64), repeat('1', 64), null,
        '{"name": "Broken", "email": "x@example.com", "interest": "x"}'::jsonb,
        '{"rule_version": "v", "priority": "urgent"}'::jsonb, false, 'v1'
    );
    raise exception 'FAILED: an invalid qualification was accepted';
exception
    when check_violation then
        raise notice 'ok: an invalid qualification is rejected';
end;
$$;
select test.expect(
    (select count(*) from public.leads where name = 'Broken') = 0,
    'no lead is left behind when its qualification fails'
);


-- Tickets: transcript only when chosen (AT-22)
create function pg_temp.ticket(key text, body text, share boolean)
returns jsonb
language sql
as $$
    select public.create_public_ticket(
        'c0000000-0000-4000-8000-00000000000a', '11111111-1111-4111-8111-111111111111',
        1800, repeat(key, 64), repeat(body, 64),
        jsonb_build_object('email', 'ada@example.com', 'subject', 'Share ' || share, 'description', 'Help'),
        share, 20, '2026-12-02'
    );
$$;

select test.expect(
    pg_temp.ticket('a', '1', false) ->> 'status' = 'created',
    'a ticket is created (keys are separate for leads and tickets)'
);
select test.expect(
    (select transcript = '[]'::jsonb from public.support_tickets where subject = 'Share false'),
    'no transcript is kept unless the customer chose to share it'
);
select test.expect(
    pg_temp.ticket('b', '1', true) ->> 'status' = 'created',
    'a ticket with a shared transcript is created'
);
select test.expect(
    (select transcript from public.support_tickets where subject = 'Share true')
        = '[{"role": "customer", "text": "I want a kitchen renovation next month."},
            {"role": "assistant", "text": "I can pass that on."}]'::jsonb,
    'a shared transcript is the server''s copy of the conversation'
);
select test.expect(
    (select array_agg(t.subject || ':' || c.purpose || ':' || c.granted order by t.subject, c.purpose)
     from public.consent_events c join public.support_tickets t on t.id = c.ticket_id)
        = array['Share false:contact:true', 'Share false:transcript:false',
                'Share true:contact:true', 'Share true:transcript:true'],
    'the transcript choice is recorded either way'
);
select test.expect(
    pg_temp.ticket('b', '1', true) ->> 'status' = 'replayed'
    and pg_temp.ticket('b', '2', true) ->> 'status' = 'conflict'
    and (select count(*) from public.support_tickets where subject like 'Share%') = 2,
    'a repeated ticket is not created twice'
);

-- Ended session: nothing new, but an earlier receipt still replays
update public.conversations
set last_activity_at = now() - interval '31 minutes'
where id = 'c0000000-0000-4000-8000-00000000000a';

select test.expect(
    pg_temp.lead('g', '1', null) = '{"status": "expired"}'::jsonb
    and pg_temp.ticket('g', '1', false) = '{"status": "expired"}'::jsonb,
    'an ended session cannot create records'
);
select test.expect(
    pg_temp.lead('a', '1', 'e0000000-0000-4000-8000-000000000001') ->> 'status' = 'replayed',
    'an earlier receipt can still be fetched again'
);

-- Clean-up of idempotency keys
update public.idempotency_keys set expires_at = now() - interval '1 minute'
where scope = 'public_ticket';

select test.expect(
    pg_temp.ticket('b', '1', true) ->> 'status' = 'expired',
    'an expired key is forgotten'
);
select test.expect(
    public.purge_expired_idempotency_keys() = 2,
    'clean-up deletes expired idempotency keys'
);
select test.expect(
    (select count(*) from public.idempotency_keys) = 2,
    'clean-up keeps idempotency keys that have not expired'
);

-- Usage has no customer text and survives the conversation
insert into public.usage_events (business_id, conversation_id, model, tokens_in, tokens_out)
values ('11111111-1111-4111-8111-111111111111', 'c0000000-0000-4000-8000-00000000000a', 'test-model', 900, 120);

update public.conversations set expires_at = now() - interval '1 minute'
where id = 'c0000000-0000-4000-8000-00000000000a';

select public.purge_expired_conversations();

select test.expect(
    (select count(*) from public.action_proposals
     where conversation_id = 'c0000000-0000-4000-8000-00000000000a') = 0
    and (select conversation_id is null and tokens_in = 900 from public.usage_events),
    'proposals go with their conversation; usage is kept without the link'
);
select test.expect(
    (select count(*) from public.lead_qualifications) = 2,
    'qualifications stay with their leads'
);

rollback;


-- Staff: read their own business's qualifications,
-- override the priority in their own name only.
begin;

insert into public.lead_qualifications (business_id, lead_id, rule_version, score, priority)
select business_id, id, '2026-12-v1', 80, 'high' from public.leads;

insert into public.consent_events (business_id, lead_id, purpose, granted, notice_version)
select business_id, id, 'contact', true, 'v1' from public.leads;

-- Agent of business A
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    (select count(*) from public.lead_qualifications) = 1
    and (select count(*) from public.consent_events) = 1,
    'agent reads only their own business''s qualifications and consent events'
);
select test.expect(
    test.denied('update public.lead_qualifications set score = 100'),
    'agent cannot change the calculated score'
);
select test.expect(
    test.denied($$update public.lead_qualifications set priority = 'low'$$),
    'agent cannot change the calculated priority'
);
select test.expect(
    test.denied('update public.consent_events set granted = false'),
    'agent cannot rewrite consent'
);
select test.expect(
    test.denied('delete from public.lead_qualifications'),
    'agent cannot delete a qualification directly'
);
select test.expect(
    test.denied($$update public.lead_qualifications
                  set override_priority = 'low', override_reason = 'x', overridden_at = now(),
                      overridden_by = 'aaaaaaaa-0000-4000-8000-000000000001'$$),
    'agent cannot record an override in someone else''s name'
);
select test.expect(
    test.affected($$update public.lead_qualifications
                    set override_priority = 'not_fit', override_reason = 'Outside our area',
                        overridden_at = now(),
                        overridden_by = 'aaaaaaaa-0000-4000-8000-000000000002'$$) = 1,
    'agent can override the priority of their own business''s lead, in their own name'
);
select test.expect(
    (select (score, priority, override_priority) = (80, 'high', 'not_fit')
     from public.lead_qualifications),
    'the calculated score and priority are kept beside the override'
);
select test.expect(
    test.affected($$update public.lead_qualifications
                    set override_priority = null, override_reason = null,
                        overridden_at = null, overridden_by = null$$) = 1,
    'agent can remove an override'
);

-- An override needs a reason.
do $$
begin
    update public.lead_qualifications set override_priority = 'low',
        overridden_by = 'aaaaaaaa-0000-4000-8000-000000000002';
    raise exception 'FAILED: an override without a reason was accepted';
exception
    when check_violation then
        raise notice 'ok: an override needs a reason';
end;
$$;

-- Owner of business B
reset role;
select test.sign_in('bbbbbbbb-0000-4000-8000-000000000001');

select test.expect(
    (select count(*) from public.lead_qualifications
     where business_id = '11111111-1111-4111-8111-111111111111') = 0,
    'another business''s owner cannot read the qualification'
);

-- Erasing a customer removes what hangs off the lead.
reset role;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
select public.erase_customer_records('11111111-1111-4111-8111-111111111111', 'a@example.com');
reset role;

select test.expect(
    (select count(*) from public.lead_qualifications
     where business_id = '11111111-1111-4111-8111-111111111111') = 0
    and (select count(*) from public.consent_events
         where business_id = '11111111-1111-4111-8111-111111111111') = 0,
    'erasing a customer also erases their qualification and consent events'
);
select test.expect(
    (select count(*) from public.lead_qualifications) = 1,
    'another business''s records are untouched by the erasure'
);

rollback;

-- A qualification cannot point at another business's lead.
do $$
begin
    insert into public.lead_qualifications (business_id, lead_id, rule_version, priority)
    select '22222222-2222-4222-8222-222222222222', id, 'v', 'unassessed'
    from public.leads where business_id = '11111111-1111-4111-8111-111111111111';
    raise exception 'FAILED: cross-business qualification was accepted';
exception
    when foreign_key_violation then
        raise notice 'ok: a qualification cannot point at another business''s lead';
end;
$$;

-- A score and "unassessed" never go together.
do $$
begin
    insert into public.lead_qualifications (business_id, lead_id, rule_version, score, priority)
    select business_id, id, 'v', 50, 'unassessed' from public.leads;
    raise exception 'FAILED: a scored but unassessed qualification was accepted';
exception
    when check_violation then
        raise notice 'ok: an unassessed lead has no score';
end;
$$;


-- =========================================
-- OWNER ALERTS AND TASKS (migration 009)
-- =========================================
-- The fixtures are two leads and two tickets, one
-- of each per business, created after the migration.

-- AT-17
select test.expect(
    (select count(*) from public.tasks where status = 'pending') = 4
    and (select count(*) from public.notifications where state = 'queued') = 4,
    'AT-17: every new lead and ticket has a follow-up task and a queued alert'
);
select test.expect(
    (select count(*) from public.tasks t
     join public.leads l on l.id = t.lead_id and l.business_id = t.business_id) = 2
    and (select count(*) from public.notifications n
         join public.support_tickets s on s.id = n.ticket_id and s.business_id = n.business_id) = 2,
    'tasks and alerts belong to the same business as their lead or ticket'
);

-- AT-14: nothing is left behind when the lead is not saved.
begin;
insert into public.leads (business_id, name, email, interest, consent)
values ('11111111-1111-4111-8111-111111111111', 'Undone', 'undone@example.com', 'x', true);
select test.expect(
    (select count(*) from public.tasks) = 5 and (select count(*) from public.notifications) = 5,
    'a task and an alert are created in the lead''s own transaction'
);
rollback;

do $$
begin
    insert into public.leads (business_id, name, email, interest, consent)
    values ('11111111-1111-4111-8111-111111111111', 'Undone', 'undone@example.com', 'x', true);
    insert into public.lead_qualifications (business_id, lead_id, rule_version, score, priority)
    select business_id, id, 'v', 50, 'unassessed' from public.leads where name = 'Undone';
    raise exception 'FAILED: a broken qualification was accepted';
exception
    when check_violation then
        raise notice 'ok: the request failed part-way, as intended';
end;
$$;

select test.expect(
    (select count(*) from public.tasks) = 4 and (select count(*) from public.notifications) = 4,
    'AT-14: a lead that is not saved leaves no task and no alert'
);

-- The same event cannot be queued twice.
do $$
begin
    insert into public.notifications (business_id, event_type, lead_id, dedupe_key)
    select business_id, 'lead_created', id, 'lead_created:' || id from public.leads limit 1;
    raise exception 'FAILED: a second alert for the same lead was accepted';
exception
    when unique_violation then
        raise notice 'ok: the same event cannot be queued twice';
end;
$$;

-- A task cannot point at another business's lead.
do $$
begin
    delete from public.tasks;
    insert into public.tasks (business_id, lead_id, type, due_at)
    select '22222222-2222-4222-8222-222222222222', id, 'lead_follow_up', now()
    from public.leads where business_id = '11111111-1111-4111-8111-111111111111';
    raise exception 'FAILED: a cross-business task was accepted';
exception
    when foreign_key_violation then
        raise notice 'ok: a task cannot point at another business''s lead';
end;
$$;


-- Due times: working hours in the business's timezone.
begin;

update public.businesses set timezone = 'America/New_York'
where id = '11111111-1111-4111-8111-111111111111';

select test.expect(
    public.follow_up_due_at('11111111-1111-4111-8111-111111111111',
        timestamp '2026-12-02 10:00' at time zone 'America/New_York', 240)
    = timestamp '2026-12-02 14:00' at time zone 'America/New_York',
    'due time: counted from arrival during working hours'
);
select test.expect(
    public.follow_up_due_at('11111111-1111-4111-8111-111111111111',
        timestamp '2026-12-02 07:00' at time zone 'America/New_York', 60)
    = timestamp '2026-12-02 10:00' at time zone 'America/New_York',
    'due time: before opening, counted from opening'
);
select test.expect(
    public.follow_up_due_at('11111111-1111-4111-8111-111111111111',
        timestamp '2026-12-04 16:30' at time zone 'America/New_York', 60)
    = timestamp '2026-12-07 09:30' at time zone 'America/New_York',
    'due time: Friday afternoon carries over to Monday morning'
);
select test.expect(
    public.follow_up_due_at('11111111-1111-4111-8111-111111111111',
        timestamp '2026-12-05 12:00' at time zone 'America/New_York', 480)
    = timestamp '2026-12-07 17:00' at time zone 'America/New_York',
    'due time: a weekend arrival is due on Monday'
);
-- Clocks go forward in New York on Sunday 14 March 2027.
select test.expect(
    public.follow_up_due_at('11111111-1111-4111-8111-111111111111',
        timestamptz '2027-03-12 21:30+00', 60)
    = timestamptz '2027-03-15 13:30+00',
    'due time: correct across a daylight-saving change'
);

update public.businesses set follow_up_hours = '{"6": ["10:00", "14:00"]}'
where id = '11111111-1111-4111-8111-111111111111';

select test.expect(
    public.follow_up_due_at('11111111-1111-4111-8111-111111111111',
        timestamp '2026-12-04 16:30' at time zone 'America/New_York', 60)
    = timestamp '2026-12-05 11:00' at time zone 'America/New_York',
    'due time: uses the business''s own working hours'
);

update public.businesses set follow_up_hours = '{"1": ["nonsense", "17:00"], "2": ["nonsense", "17:00"], "3": ["nonsense", "17:00"], "4": ["nonsense", "17:00"], "5": ["nonsense", "17:00"], "6": ["nonsense", "17:00"], "7": ["nonsense", "17:00"]}'
where id = '11111111-1111-4111-8111-111111111111';

select test.expect(
    public.follow_up_due_at('11111111-1111-4111-8111-111111111111',
        timestamptz '2026-12-04 21:30+00', 60) = timestamptz '2026-12-04 22:30+00',
    'due time: unreadable working hours never block a lead'
);
select test.expect(
    public.follow_up_due_at('99999999-9999-4999-8999-999999999999',
        timestamptz '2026-12-04 21:30+00', 60) = timestamptz '2026-12-04 22:30+00',
    'due time: an unknown business falls back to plain minutes'
);

rollback;


-- A lead's priority sets how soon its follow-up is due.
begin;
set local role service_role;

insert into public.lead_qualifications (business_id, lead_id, rule_version, score, priority)
select business_id, id, 'v', 90, 'high' from public.leads
where business_id = '11111111-1111-4111-8111-111111111111';

select test.expect(
    (select t.due_at = public.follow_up_due_at(t.business_id, t.created_at, 60)
            and t.due_at < public.follow_up_due_at(t.business_id, t.created_at, 240)
     from public.tasks t join public.leads l on l.id = t.lead_id
     where l.business_id = '11111111-1111-4111-8111-111111111111'),
    'a high-priority lead is due sooner than the default'
);

rollback;


-- Browser roles
begin;
set local role anon;

select test.expect(test.denied('select 1 from public.tasks'), 'anon cannot read tasks');
select test.expect(test.denied('select 1 from public.notifications'), 'anon cannot read alerts');
select test.expect(test.denied('select public.claim_notifications(10, 120)'), 'anon cannot claim alerts');
select test.expect(
    test.denied($$select public.retry_notification('c0000000-0000-4000-8000-00000000000a')$$),
    'anon cannot ask for an alert to be sent again'
);
select test.expect(
    test.denied($$select public.record_delivery_report('x', 'delivered')$$),
    'anon cannot report a delivery'
);

rollback;

-- Agent of business A
begin;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    (select count(*) from public.tasks) = 2 and (select count(*) from public.notifications) = 2,
    'agent reads only their own business''s tasks and alerts'
);
select test.expect(test.denied('update public.tasks set due_at = now()'), 'agent cannot change a due time');
select test.expect(
    test.denied($$insert into public.tasks (business_id, lead_id, type, due_at)
                  select business_id, id, 'lead_follow_up', now() from public.leads$$),
    'agent cannot create tasks'
);
select test.expect(test.denied('delete from public.tasks'), 'agent cannot delete tasks');
select test.expect(
    test.denied($$update public.notifications set state = 'delivered'$$),
    'agent cannot change an alert'
);
select test.expect(test.denied('select public.claim_notifications(10, 120)'), 'agent cannot claim alerts');
select test.expect(
    test.denied($$select public.complete_notification(
        'c0000000-0000-4000-8000-00000000000a', 'c0000000-0000-4000-8000-00000000000a',
        'accepted', 'x', null, 60, 1)$$),
    'agent cannot record a send result'
);

-- Marking the lead contacted completes its follow-up.
select test.expect(
    test.affected($$update public.leads set status = 'contacted'$$) = 1,
    'agent marks the lead contacted'
);
select test.expect(
    (select t.status = 'done' and t.completed_at is not null
            and t.completed_by = 'aaaaaaaa-0000-4000-8000-000000000002'
     from public.tasks t where t.lead_id is not null),
    'contacting a lead completes its follow-up, in the agent''s name'
);
select test.expect(
    (select status from public.tasks where ticket_id is not null) = 'pending',
    'the ticket''s follow-up is untouched'
);
select test.expect(
    test.affected($$update public.tasks set status = 'pending' where lead_id is not null$$) = 1,
    'agent can reopen a task'
);
select test.expect(
    (select completed_at is null and completed_by is null from public.tasks where lead_id is not null),
    'a reopened task is no longer marked completed'
);
select test.expect(
    test.affected($$update public.tasks set status = 'done' where ticket_id is not null$$) = 1,
    'agent can complete a task directly'
);
select test.expect(
    (select completed_by from public.tasks where ticket_id is not null) = 'aaaaaaaa-0000-4000-8000-000000000002',
    'a completed task records who completed it'
);
select test.expect(
    (select count(*) from public.tasks where status = 'in_progress') = 0
    and test.affected($$update public.support_tickets set status = 'in_progress'$$) = 1,
    'agent picks up the ticket'
);

rollback;

-- Owner of business B
begin;
select test.sign_in('bbbbbbbb-0000-4000-8000-000000000001');

select test.expect(
    (select count(*) from public.tasks where business_id = '11111111-1111-4111-8111-111111111111') = 0
    and (select count(*) from public.notifications where business_id = '11111111-1111-4111-8111-111111111111') = 0,
    'another business''s owner cannot read the tasks or alerts'
);
select test.expect(
    test.affected($$update public.tasks set status = 'done'
                    where business_id = '11111111-1111-4111-8111-111111111111'$$) = 0,
    'another business''s owner cannot change the tasks'
);

rollback;


-- The worker: claim, send, record.
begin;
set local role service_role;

update public.businesses set notification_emails = array['alerts@b.example.com', 'second@b.example.com']
where id = '22222222-2222-4222-8222-222222222222';

create temp table claim_1 as select public.claim_notifications(10, 120) as jobs;

create temp table job as
select (j->>'id')::uuid as id, (j->>'lease_token')::uuid as lease,
       j->>'event_type' as event_type, (j->>'business_id')::uuid as business_id,
       j->>'send_key' as send_key, j->'recipients' as recipients,
       (j->>'attempt')::integer as attempt, j as full_job
from claim_1, jsonb_array_elements(jobs) j;

select test.expect((select count(*) from job) = 4, 'the worker claims every queued alert');
select test.expect(
    (select count(*) from public.notifications where state = 'sending' and attempts = 1 and lease_token is not null) = 4,
    'claimed alerts are marked as being sent, with a lease'
);
select test.expect(
    (select bool_and(recipients = '["owner-a@example.com"]'::jsonb) from job
     where business_id = '11111111-1111-4111-8111-111111111111'),
    'with no recipients set, alerts go to the owner''s sign-in email'
);
select test.expect(
    (select bool_and(recipients = '["alerts@b.example.com", "second@b.example.com"]'::jsonb) from job
     where business_id = '22222222-2222-4222-8222-222222222222'),
    'alerts go to the business''s chosen recipients'
);
select test.expect(
    (select bool_and(full_job->>'business_name' is not null and full_job->>'due_at' is not null
                     and not (full_job ? 'email') and not (full_job ? 'name')) from job),
    'a claimed alert carries the business and due time, and no customer details'
);

create temp table claim_2 as select public.claim_notifications(10, 120) as jobs;
select test.expect(
    (select jobs from claim_2) = '[]'::jsonb,
    'AT-15: a second worker cannot claim alerts that are already leased'
);

-- Lead A: accepted, then delivered, then bounced.
create temp table result_1 as
select public.complete_notification(id, gen_random_uuid(), 'accepted', 'msg-wrong', null, 60, 1) as state
from job where event_type = 'lead_created' and business_id = '11111111-1111-4111-8111-111111111111';
select test.expect((select state from result_1) = 'lease_lost', 'a result without the lease is refused');

create temp table result_2 as
select public.complete_notification(id, lease, 'accepted', 'msg-lead-a', null, 60, 1) as state
from job where event_type = 'lead_created' and business_id = '11111111-1111-4111-8111-111111111111';
select test.expect(
    (select state from result_2) = 'accepted'
    and (select count(*) from public.notifications
         where state = 'accepted' and provider_message_id = 'msg-lead-a'
           and accepted_at is not null and lease_token is null and recipient_count = 1) = 1,
    'an accepted alert records the provider''s message and releases the lease'
);

create temp table report_1 as select public.record_delivery_report('msg-lead-a', 'delivered') as changed;
select test.expect(
    (select changed from report_1)
    and (select state = 'delivered' and delivered_at is not null from public.notifications
         where provider_message_id = 'msg-lead-a'),
    'a delivery report marks the alert delivered'
);
create temp table report_2 as select public.record_delivery_report('msg-lead-a', 'delivered') as changed;
select test.expect(not (select changed from report_2), 'a repeated delivery report changes nothing');
create temp table report_3 as select public.record_delivery_report('msg-nobody', 'bounced') as changed;
select test.expect(not (select changed from report_3), 'a report for an unknown message changes nothing');
create temp table report_4 as select public.record_delivery_report('msg-lead-a', 'bounced') as changed;
select test.expect(
    (select changed from report_4)
    and (select state from public.notifications where provider_message_id = 'msg-lead-a') = 'bounced',
    'a bounce report marks the alert bounced'
);

-- Ticket B: a permanent failure (AT-16).
create temp table result_3 as
select public.complete_notification(id, lease, 'failed', null, 'validation_error', 60, 2) as state
from job where event_type = 'ticket_created' and business_id = '22222222-2222-4222-8222-222222222222';
select test.expect(
    (select state from result_3) = 'failed'
    and (select count(*) from public.notifications
         where state = 'failed' and error_code = 'validation_error') = 1,
    'AT-16: a permanent failure is parked with its reason'
);

-- Lead B: the worker stopped after its last allowed attempt.
update public.notifications set attempts = max_attempts, lease_expires_at = now() - interval '1 minute'
where id = (select id from job where event_type = 'lead_created'
            and business_id = '22222222-2222-4222-8222-222222222222');

-- Ticket A: try again later.
create temp table result_4 as
select public.complete_notification(id, lease, 'retry', null, 'provider_unavailable', 300, 1) as state
from job where event_type = 'ticket_created' and business_id = '11111111-1111-4111-8111-111111111111';
select test.expect(
    (select state from result_4) = 'queued'
    and (select count(*) from public.notifications
         where state = 'queued' and error_code = 'provider_unavailable'
           and next_attempt_at > now() + interval '4 minutes') = 1,
    'a temporary failure is queued again for later'
);

create temp table claim_3 as select public.claim_notifications(10, 120) as jobs;
select test.expect(
    (select jobs from claim_3) = '[]'::jsonb,
    'an alert waiting for its retry time is not claimed early'
);
select test.expect(
    (select count(*) from public.notifications
     where state = 'unknown' and error_code = 'worker_stopped_mid_send') = 1,
    'AT-15: a send interrupted on its last attempt is marked unknown, not resent'
);

-- Its retry time arrives.
update public.notifications set next_attempt_at = now() - interval '1 second' where state = 'queued';
create temp table claim_4 as select public.claim_notifications(10, 120) as jobs;
select test.expect(
    (select jsonb_array_length(jobs) = 1 and (jobs->0->>'attempt')::integer = 2 from claim_4),
    'the alert is claimed again when its retry time arrives'
);

-- The worker stops mid-send: the lease runs out.
update public.notifications set lease_expires_at = now() - interval '1 second' where state = 'sending';
create temp table claim_5 as select public.claim_notifications(10, 120) as jobs;
select test.expect(
    (select jsonb_array_length(jobs) = 1 and (jobs->0->>'attempt')::integer = 3
            and jobs->0->>'send_key' = (select send_key from job
                where event_type = 'ticket_created' and business_id = '11111111-1111-4111-8111-111111111111')
            and jobs->0->>'lease_token' <> (select lease::text from job
                where event_type = 'ticket_created' and business_id = '11111111-1111-4111-8111-111111111111')
     from claim_5),
    'AT-15: an interrupted alert is recovered with the same send key and a new lease'
);

create temp table result_5 as
select public.complete_notification(n.id, j.lease, 'accepted', 'msg-old-worker', null, 60, 1) as state
from public.notifications n join job j on j.id = n.id where n.state = 'sending';
select test.expect(
    (select state from result_5) = 'lease_lost',
    'the stopped worker''s old lease can no longer record a result'
);

-- Retries are limited (AT-16).
update public.notifications set attempts = max_attempts where state = 'sending';
create temp table result_6 as
select public.complete_notification(n.id, n.lease_token, 'retry', null, 'provider_unavailable', 60, 1) as state
from public.notifications n where n.state = 'sending';
select test.expect(
    (select state from result_6) = 'failed',
    'AT-16: after the last attempt a temporary failure becomes failed'
);
create temp table claim_6 as select public.claim_notifications(10, 120) as jobs;
select test.expect(
    (select jobs from claim_6) = '[]'::jsonb
    and (select count(*) from public.notifications where state in ('queued', 'sending')) = 0,
    'AT-16: nothing is retried for ever'
);

-- Staff ask for failed alerts to be sent again.
reset role;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');
select test.expect(
    not (select bool_or(public.retry_notification(n.id)) from public.notifications n where n.state = 'failed'),
    'an agent cannot send an alert again'
);
reset role;
select test.sign_in('bbbbbbbb-0000-4000-8000-000000000001');
select test.expect(
    (select count(*) from public.notifications where state = 'failed') = 1,
    'owner B sees only their own failed alert'
);
reset role;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000003');
select test.expect(
    (select bool_and(public.retry_notification(n.id)) from public.notifications n where n.state = 'failed'),
    'an administrator can send a failed alert again'
);
select test.expect(
    (select count(*) from public.notifications
     where state = 'queued' and attempts = 0 and manual_retries = 1 and error_code is null
       and retried_by = 'aaaaaaaa-0000-4000-8000-000000000003') = 1,
    'a manual retry is queued and records who asked'
);
select test.expect(
    not (select bool_or(public.retry_notification(n.id)) from public.notifications n where n.state = 'queued'),
    'an alert that is already queued cannot be queued again'
);

reset role;
set local role service_role;

select test.expect(
    (select count(*) from public.notifications
     where business_id = '22222222-2222-4222-8222-222222222222' and state in ('failed', 'unknown')) = 2,
    'an administrator of business A cannot retry business B''s alerts'
);

create temp table claim_7 as select public.claim_notifications(10, 120) as jobs;
select test.expect(
    (select jsonb_array_length(jobs) = 1 and (jobs->0->>'attempt')::integer = 1
            and jobs->0->>'send_key' like '%/1' from claim_7),
    'a manual retry is sent under a new send key'
);

-- A send that timed out on its last attempt is unknown.
update public.notifications set attempts = max_attempts where state = 'sending';
create temp table result_7 as
select public.complete_notification(n.id, n.lease_token, 'retry_ambiguous', null, 'provider_timeout', 60, 1) as state
from public.notifications n where n.state = 'sending';
select test.expect(
    (select state from result_7) = 'unknown',
    'AT-15: a send that may or may not have happened ends as unknown'
);

-- Erasing a customer removes their tasks and alerts.
reset role;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
select public.erase_customer_records('11111111-1111-4111-8111-111111111111', 'a@example.com');
reset role;

select test.expect(
    (select count(*) from public.tasks where business_id = '11111111-1111-4111-8111-111111111111') = 0
    and (select count(*) from public.notifications where business_id = '11111111-1111-4111-8111-111111111111') = 0,
    'erasing a customer also erases their tasks and alerts'
);
select test.expect(
    (select count(*) from public.tasks) = 2 and (select count(*) from public.notifications) = 2,
    'another business''s tasks and alerts are untouched by the erasure'
);

rollback;

-- Recipients have a limit.
do $$
begin
    update public.businesses set notification_emails = array_fill('a@example.com'::text, array[11]);
    raise exception 'FAILED: more than 10 alert recipients were accepted';
exception
    when check_violation then
        raise notice 'ok: at most 10 alert recipients';
end;
$$;


-- =========================================
-- WEBSITE WIDGET (migration 010)
-- =========================================

begin;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000003');

select test.expect(
    test.affected($$update public.businesses
                    set widget_accent_color = '#ffd23f', widget_greeting = 'Hello.',
                        allowed_origins = array['https://a.example'], timezone = 'America/Chicago',
                        follow_up_hours = '{"1": ["08:00", "16:00"]}'$$) = 1,
    'an administrator changes only their own business''s widget and settings'
);
select test.expect(
    test.denied($$update public.businesses set slug = 'taken-over'$$),
    'an administrator cannot change the public address'
);
select test.expect(
    test.denied($$update public.businesses set active = false$$),
    'an administrator cannot switch a business off'
);

reset role;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    test.affected($$update public.businesses set widget_accent_color = '#000000'$$) = 0,
    'an agent cannot change the widget'
);

reset role;

select test.expect(
    (select widget_accent_color is null and widget_greeting is null from public.businesses
     where id = '22222222-2222-4222-8222-222222222222'),
    'the other business''s widget is untouched'
);

rollback;

do $$
begin
    update public.businesses set widget_accent_color = 'red';
    raise exception 'FAILED: a colour that is not #rrggbb was accepted';
exception
    when check_violation then
        raise notice 'ok: the widget colour must be #rrggbb';
end;
$$;

do $$
begin
    update public.businesses set widget_greeting = repeat('x', 301);
    raise exception 'FAILED: a greeting over 300 characters was accepted';
exception
    when check_violation then
        raise notice 'ok: the widget greeting has a length limit';
end;
$$;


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
