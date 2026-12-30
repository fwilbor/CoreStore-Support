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

-- True if the database refuses the statement
-- with this error code.
create function test.rejected(statement text, code text)
returns boolean
language plpgsql
as $$
begin
    execute statement;
    return false;
exception
    when others then
        if sqlstate = code then
            return true;
        end if;
        raise;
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
    test.denied($$select public.erase_customer_records('11111111-1111-4111-8111-111111111111', 'a@example.com')$$),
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
    test.affected($$update public.business_members set role = 'owner'$$) = 0,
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
    test.rejected($$update public.business_members set role = 'agent'$$, 'CSOWN'),
    'owner cannot leave the business without an owner'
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
    test.denied($$select public.erase_customer_records('22222222-2222-4222-8222-222222222222', 'b@example.com')$$),
    'owner cannot erase another business''s customer'
);
select test.expect(
    (select public.erase_customer_records('11111111-1111-4111-8111-111111111111', '  A@Example.com '))
        @> '{"leads": 1, "support_tickets": 1}'::jsonb,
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
        @> '{"leads": 1, "support_tickets": 0}'::jsonb,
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
-- OWNER COMMAND CENTER (migration 011)
-- =========================================

select test.expect(
    (select count(*) from public.lead_activities where type = 'created') = 2,
    'every lead starts its history with a "created" entry'
);
select test.expect(
    (select count(*) from public.conversation_stats) = 2,
    'every conversation is counted when it starts'
);

-- The old status is gone; its replacement is accepted.
do $$
begin
    update public.leads set status = 'closed';
    raise exception 'FAILED: the old "closed" status was accepted';
exception
    when check_violation then
        raise notice 'ok: "closed" is no longer a lead status';
end;
$$;


-- Agent of business A works a lead.
begin;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    test.affected($$update public.leads set status = 'contacted' where version = 1$$) = 1,
    'agent changes a lead from the version they saw'
);
select test.expect(
    (select version = 2 and updated_at is not null from public.leads),
    'every change raises the lead''s version'
);
select test.expect(
    (select count(*) from public.lead_activities
     where type = 'status_changed' and metadata = '{"from": "new", "to": "contacted"}'
       and actor_id = 'aaaaaaaa-0000-4000-8000-000000000002') = 1,
    'a status change is written to the history, in the agent''s name'
);

-- AT-18: a second person, still looking at version 1.
select test.expect(
    test.affected($$update public.leads set status = 'qualified' where version = 1$$) = 0,
    'AT-18: an edit based on an old version changes nothing'
);
select test.expect(
    (select status = 'contacted' and version = 2 from public.leads),
    'AT-18: the first person''s change is not overwritten'
);
select test.expect(
    test.affected($$update public.leads set status = 'qualified' where version = 2$$) = 1,
    'AT-18: the same edit succeeds once based on the current version: the change is accepted'
);
select test.expect(
    (select version from public.leads) = 3,
    'AT-18: the same edit succeeds once based on the current version'
);

-- What members cannot touch
select test.expect(test.denied($$update public.leads set name = 'Changed'$$), 'agent cannot change a lead''s name');
select test.expect(test.denied('update public.leads set version = 1'), 'agent cannot set a version');
select test.expect(test.denied('update public.leads set closed_at = now()'), 'agent cannot set the closing time');
select test.expect(test.denied($$update public.leads set currency = 'EUR'$$), 'agent cannot set the currency');

-- Assigning
select test.expect(
    test.affected($$update public.leads set assignee_id = 'aaaaaaaa-0000-4000-8000-000000000003'$$) = 1,
    'agent assigns the lead to a member, and the history records it: the change is accepted'
);
select test.expect(
    (select count(*) from public.lead_activities
         where type = 'assigned' and metadata->>'to' = 'aaaaaaaa-0000-4000-8000-000000000003') = 1,
    'agent assigns the lead to a member, and the history records it'
);
select test.expect(
    test.affected($$update public.support_tickets set assignee_id = 'aaaaaaaa-0000-4000-8000-000000000002'$$) = 1,
    'agent assigns a ticket, and its version goes up: the change is accepted'
);
select test.expect(
    (select version from public.support_tickets) = 2,
    'agent assigns a ticket, and its version goes up'
);

-- Outcomes
select test.expect(
    test.affected($$update public.leads set status = 'won', won_value_minor = 250000$$) = 1,
    'a won lead records its value in the business''s currency, and when it closed: the change is accepted'
);
select test.expect(
    (select status = 'won' and won_value_minor = 250000 and currency = 'USD'
                and closed_at is not null from public.leads),
    'a won lead records its value in the business''s currency, and when it closed'
);

-- Reopening
select test.expect(
    test.denied($$update public.leads set status = 'contacted', outcome_reason = 'Customer came back'$$),
    'an agent cannot reopen a closed lead'
);

reset role;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000003');

select test.expect(
    test.affected($$update public.leads set status = 'contacted', outcome_reason = 'Customer came back'$$) = 1,
    'an administrator reopens a closed lead with a reason'
);
select test.expect(
    (select status = 'contacted' and closed_at is null and won_value_minor is null
            and currency is null and outcome_reason is null from public.leads),
    'a reopened lead has no outcome, value or closing time'
);
select test.expect(
    (select count(*) from public.lead_activities
     where type = 'reopened' and note = 'Customer came back'
       and actor_id = 'aaaaaaaa-0000-4000-8000-000000000003') = 1,
    'the reason for reopening is kept in the history'
);

-- Losing needs a reason, and stores it.
select test.expect(
    test.affected($$update public.leads set status = 'lost', outcome_reason = 'Chose another supplier'$$) = 1,
    'a lost lead keeps its reason, on the lead and in the history: the change is accepted'
);
select test.expect(
    (select outcome_reason = 'Chose another supplier' and closed_at is not null from public.leads)
    and (select count(*) from public.lead_activities
         where type = 'status_changed' and metadata->>'to' = 'lost'
           and note = 'Chose another supplier') = 1,
    'a lost lead keeps its reason, on the lead and in the history'
);

-- Tickets
select test.expect(
    test.affected($$update public.support_tickets set status = 'resolved'$$) = 1,
    'resolving a ticket records when: the change is accepted'
);
select test.expect(
    (select resolved_at is not null and version = 3 from public.support_tickets),
    'resolving a ticket records when'
);
select test.expect(
    test.affected($$update public.support_tickets set status = 'open'$$) = 1,
    'a reopened ticket is no longer marked resolved: the change is accepted'
);
select test.expect(
    (select resolved_at is null from public.support_tickets),
    'a reopened ticket is no longer marked resolved'
);
select test.expect(
    (select bool_and(version > 1) from public.tasks),
    'changing a task raises its version'
);

rollback;

-- Rules that hold whoever makes the change.
do $$
begin
    update public.leads set status = 'lost';
    raise exception 'FAILED: a lost lead without a reason was accepted';
exception
    when check_violation then
        raise notice 'ok: a lost lead needs a reason';
end;
$$;

do $$
begin
    update public.leads set status = 'closed_unknown';
    update public.leads set status = 'new';
    raise exception 'FAILED: a lead was reopened without a reason';
exception
    when check_violation then
        raise notice 'ok: reopening a lead needs a reason';
end;
$$;

do $$
begin
    update public.leads set assignee_id = 'bbbbbbbb-0000-4000-8000-000000000001'
    where business_id = '11111111-1111-4111-8111-111111111111';
    raise exception 'FAILED: a lead was assigned to another business''s member';
exception
    when check_violation then
        raise notice 'ok: a lead can only be assigned to a member of its business';
end;
$$;

do $$
begin
    update public.support_tickets set assignee_id = 'cccccccc-0000-4000-8000-000000000001';
    raise exception 'FAILED: a ticket was assigned to a non-member';
exception
    when check_violation then
        raise notice 'ok: a ticket can only be assigned to a member of its business';
end;
$$;

begin;
update public.leads set status = 'qualified', won_value_minor = 500;
select test.expect(
    (select bool_and(won_value_minor is null and currency is null) from public.leads),
    'a lead that is not won never carries a value'
);
rollback;


-- Notes and the history
begin;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    test.affected($$insert into public.lead_activities (business_id, lead_id, type, note, actor_id)
                    select business_id, id, 'contact_attempt', 'Left a voicemail',
                           'aaaaaaaa-0000-4000-8000-000000000002' from public.leads$$) = 1,
    'agent adds a note to their own business''s lead'
);
select test.expect(
    test.denied($$insert into public.lead_activities (business_id, lead_id, type, note, actor_id)
                  select business_id, id, 'note', 'Not me',
                         'aaaaaaaa-0000-4000-8000-000000000001' from public.leads$$),
    'agent cannot add a note in someone else''s name'
);
select test.expect(
    test.denied($$insert into public.lead_activities (business_id, lead_id, type, note, actor_id)
                  select business_id, id, 'status_changed', 'Forged',
                         'aaaaaaaa-0000-4000-8000-000000000002' from public.leads$$),
    'agent cannot forge a status change in the history'
);
select test.expect(
    test.denied($$insert into public.lead_activities (business_id, lead_id, type, note, actor_id, occurred_at)
                  select business_id, id, 'note', 'Backdated',
                         'aaaaaaaa-0000-4000-8000-000000000002', now() - interval '1 year' from public.leads$$),
    'agent cannot backdate a note'
);
select test.expect(test.denied($$update public.lead_activities set note = 'Rewritten'$$), 'the history cannot be edited');
select test.expect(test.denied('delete from public.lead_activities'), 'the history cannot be deleted');
select test.expect(
    (select count(*) from public.lead_activities) = 2,
    'agent reads only their own business''s history'
);

-- Members of the business, for choosing an assignee
select test.expect(
    (select array_agg(email order by email)
     from public.list_business_members('11111111-1111-4111-8111-111111111111'))
        = array['admin-a@example.com', 'agent-a@example.com', 'owner-a@example.com'],
    'a member sees the members of their own business'
);
select test.expect(
    (select count(*) from public.list_business_members('22222222-2222-4222-8222-222222222222')) = 0,
    'a member cannot list another business''s members'
);
select test.expect(
    test.denied($$select * from public.business_member_list('22222222-2222-4222-8222-222222222222')$$),
    'the unchecked member list is for the backend only'
);

reset role;
select test.sign_in('bbbbbbbb-0000-4000-8000-000000000001');

select test.expect(
    test.denied($$insert into public.lead_activities (business_id, lead_id, type, note, actor_id)
                  values ('11111111-1111-4111-8111-111111111111',
                          (select id from public.leads limit 1), 'note', 'Intruder',
                          'bbbbbbbb-0000-4000-8000-000000000001')$$)
    or (select count(*) from public.lead_activities
        where business_id = '11111111-1111-4111-8111-111111111111') = 0,
    'another business''s owner cannot read or add to the history'
);

rollback;

begin;
set local role anon;
select test.expect(test.denied('select 1 from public.lead_activities'), 'anon cannot read lead history');
select test.expect(test.denied('select 1 from public.conversation_stats'), 'anon cannot read conversation counts');
select test.expect(
    test.denied($$select * from public.list_leads_page('11111111-1111-4111-8111-111111111111', 25, null, null, null)$$),
    'anon cannot page through leads'
);
select test.expect(
    test.denied($$select public.business_metrics('11111111-1111-4111-8111-111111111111', '2025-11-01', '2025-11-30')$$),
    'anon cannot read metrics'
);
rollback;

-- A staff priority is written to the history.
begin;
insert into public.lead_qualifications (business_id, lead_id, rule_version, priority)
select business_id, id, 'v', 'unassessed' from public.leads
where business_id = '11111111-1111-4111-8111-111111111111';
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');
update public.lead_qualifications set override_priority = 'high', override_reason = 'Repeat customer',
    overridden_by = 'aaaaaaaa-0000-4000-8000-000000000002', overridden_at = now();
select test.expect(
    (select count(*) from public.lead_activities
     where type = 'priority_overridden' and note = 'Repeat customer'
       and metadata->>'priority' = 'high') = 1,
    'a staff priority is written to the lead''s history'
);
rollback;


-- Paged lists
begin;

insert into public.leads (business_id, name, email, interest, consent, created_at, status, outcome_reason)
select '11111111-1111-4111-8111-111111111111', 'Page ' || n, 'p' || n || '@example.com', 'x', true,
       timestamptz '2025-06-01 12:00+00' + make_interval(days => n),
       case when n = 2 then 'lost' else 'new' end, case when n = 2 then 'r' end
from generate_series(1, 5) n;

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    (select array_agg(name) from public.list_leads_page(
        '11111111-1111-4111-8111-111111111111', 2, null, null, null))
        = array['Lead A', 'Page 5', 'Page 4'],
    'a page is newest first, with one extra row when there is more'
);
select test.expect(
    (select array_agg(name) from public.list_leads_page(
        '11111111-1111-4111-8111-111111111111', 2,
        (select created_at from public.leads where name = 'Page 5'),
        (select id from public.leads where name = 'Page 5'), null))
        = array['Page 4', 'Page 3', 'Page 2'],
    'the next page starts after the last row seen'
);
select test.expect(
    (select array_agg(name) from public.list_leads_page(
        '11111111-1111-4111-8111-111111111111', 2,
        (select created_at from public.leads where name = 'Page 3'),
        (select id from public.leads where name = 'Page 3'), null))
        = array['Page 2', 'Page 1'],
    'the last page has no extra row'
);
select test.expect(
    (select array_agg(name) from public.list_leads_page(
        '11111111-1111-4111-8111-111111111111', 25, null, null, 'lost')) = array['Page 2'],
    'a page can be limited to one status'
);
select test.expect(
    (select count(*) from public.list_leads_page(
        '11111111-1111-4111-8111-111111111111', 100000, null, null, null)) = 6
    and (select count(*) from public.list_leads_page(
        '11111111-1111-4111-8111-111111111111', 0, null, null, null)) = 2,
    'the page size is kept between 1 and 100'
);
select test.expect(
    (select count(*) from public.list_leads_page(
        '22222222-2222-4222-8222-222222222222', 25, null, null, null)) = 0
    and (select count(*) from public.list_tickets_page(
        '22222222-2222-4222-8222-222222222222', 25, null, null, null)) = 0,
    'a member cannot page through another business''s leads or tickets'
);
select test.expect(
    (select array_agg(subject) from public.list_tickets_page(
        '11111111-1111-4111-8111-111111111111', 25, null, null, 'open')) = array['Ticket A'],
    'tickets are paged the same way'
);

rollback;


-- AT-25: metrics from a known set of records.
-- Business A is in New York. November 2025 includes
-- the end of daylight saving (2 November).
begin;

update public.businesses set timezone = 'America/New_York'
where id = '11111111-1111-4111-8111-111111111111';

insert into public.leads (business_id, name, email, interest, consent, created_at) values
    -- Inside: the first and last half hours of the month, local time
    ('11111111-1111-4111-8111-111111111111', 'M first',  'm1@example.com', 'x', true, timestamp '2025-11-01 00:30' at time zone 'America/New_York'),
    ('11111111-1111-4111-8111-111111111111', 'M last',   'm2@example.com', 'x', true, timestamp '2025-11-30 23:30' at time zone 'America/New_York'),
    ('11111111-1111-4111-8111-111111111111', 'M mid a',  'm3@example.com', 'x', true, timestamptz '2025-11-10 15:00+00'),
    ('11111111-1111-4111-8111-111111111111', 'M mid b',  'm4@example.com', 'x', true, timestamptz '2025-11-12 15:00+00'),
    ('11111111-1111-4111-8111-111111111111', 'M euro',   'm5@example.com', 'x', true, timestamptz '2025-11-20 15:00+00'),
    -- Outside: half an hour either side of the month, local time
    ('11111111-1111-4111-8111-111111111111', 'M before', 'm6@example.com', 'x', true, timestamp '2025-10-31 23:30' at time zone 'America/New_York'),
    ('11111111-1111-4111-8111-111111111111', 'M after',  'm7@example.com', 'x', true, timestamp '2025-12-01 00:30' at time zone 'America/New_York'),
    -- Another business
    ('22222222-2222-4222-8222-222222222222', 'M other',  'm8@example.com', 'x', true, timestamptz '2025-11-15 15:00+00');

update public.leads set status = 'won', won_value_minor = 150000 where name = 'M first';
update public.leads set status = 'won' where name = 'M mid a';
update public.leads set status = 'lost', outcome_reason = 'Too far away' where name = 'M mid b';
update public.leads set status = 'won', won_value_minor = 1 where name in ('M before', 'M other');
update public.businesses set currency = 'EUR' where id = '11111111-1111-4111-8111-111111111111';
update public.leads set status = 'won', won_value_minor = 9900 where name = 'M euro';

-- First responses after 10, 30, 20 and 40 minutes.
update public.lead_activities a
set occurred_at = l.created_at + case l.name
        when 'M first' then interval '10 minutes'
        when 'M mid a' then interval '30 minutes'
        when 'M mid b' then interval '20 minutes'
        else interval '40 minutes' end
from public.leads l
where l.id = a.lead_id and a.type = 'status_changed';

insert into public.lead_qualifications (business_id, lead_id, rule_version, score, priority)
select business_id, id, 'v', case name when 'M last' then 80 else 10 end,
       case name when 'M last' then 'high' else 'low' end
from public.leads where name in ('M last', 'M mid b');

insert into public.conversation_stats (conversation_id, business_id, started_at, engaged_at, lead_at) values
    (gen_random_uuid(), '11111111-1111-4111-8111-111111111111', '2025-11-05 15:00+00', '2025-11-05 15:01+00', '2025-11-05 15:05+00'),
    (gen_random_uuid(), '11111111-1111-4111-8111-111111111111', '2025-11-06 15:00+00', '2025-11-06 15:01+00', null),
    (gen_random_uuid(), '11111111-1111-4111-8111-111111111111', '2025-11-07 15:00+00', null, null),
    (gen_random_uuid(), '11111111-1111-4111-8111-111111111111', '2025-12-02 15:00+00', '2025-12-02 15:01+00', null),
    (gen_random_uuid(), '22222222-2222-4222-8222-222222222222', '2025-11-05 15:00+00', '2025-11-05 15:01+00', null);

insert into public.support_tickets (business_id, email, subject, description, consent, created_at, status) values
    ('11111111-1111-4111-8111-111111111111', 't@example.com', 'M ticket a', 'x', true, '2025-11-03 15:00+00', 'resolved'),
    ('11111111-1111-4111-8111-111111111111', 't@example.com', 'M ticket b', 'x', true, '2025-11-04 15:00+00', 'open'),
    ('11111111-1111-4111-8111-111111111111', 't@example.com', 'M ticket c', 'x', true, '2025-12-05 15:00+00', 'open');

-- Alerts are dated with their lead or ticket.
update public.notifications n set created_at = l.created_at
from public.leads l where l.id = n.lead_id and l.name like 'M %';
update public.notifications n set created_at = t.created_at
from public.support_tickets t where t.id = n.ticket_id and t.subject like 'M %';
update public.notifications n set state = 'delivered'
from public.leads l where l.id = n.lead_id and l.name = 'M first';
update public.notifications n set state = 'accepted'
from public.leads l where l.id = n.lead_id and l.name = 'M last';
update public.notifications n set state = 'failed'
from public.leads l where l.id = n.lead_id and l.name = 'M mid a';

create temp table metrics as
select public.business_metrics_data(
    '11111111-1111-4111-8111-111111111111', '2025-11-01', '2025-11-30') as m;
grant select on metrics to authenticated;

select test.expect(
    (select m->'leads' from metrics) = '{
        "created": 5, "from_assistant": 0, "open": 1, "won": 3, "lost": 1,
        "closed_unknown": 0, "qualified_by_rules": 1, "qualified_by_staff": 3,
        "won_without_value": 1}'::jsonb,
    'AT-25: leads are counted by the business''s own calendar days, and no other business''s'
);
select test.expect(
    (select m->'won_value' from metrics) = '[
        {"currency": "EUR", "total_minor": 9900, "leads": 1},
        {"currency": "USD", "total_minor": 150000, "leads": 1}]'::jsonb,
    'AT-25: won value is totalled per currency, and only where a value was entered'
);
select test.expect(
    (select m->'first_response' from metrics)
        = '{"responded": 4, "not_yet": 1, "median_seconds": 1500}'::jsonb,
    'AT-25: median first response leaves out leads nobody has answered, and says how many'
);
select test.expect(
    (select m->'conversations' from metrics)
        = '{"started": 3, "engaged": 2, "with_lead": 1}'::jsonb,
    'AT-25: conversations give the numerator and denominator for conversion'
);
select test.expect(
    (select m->'tickets' from metrics) = '{"created": 2, "resolved": 1, "open": 1}'::jsonb,
    'AT-25: tickets are counted in the same date range'
);
select test.expect(
    (select m->'alerts' from metrics) = '{
        "created": 7, "delivered": 1, "sent_unconfirmed": 1,
        "waiting": 4, "needs_review": 1}'::jsonb,
    'AT-25: sent is not counted as delivered'
);
select test.expect(
    (select (m->'tasks_now'->>'overdue')::integer >= 3
            and (m->'tasks_now'->>'open')::integer >= (m->'tasks_now'->>'overdue')::integer
            and m->>'timezone' = 'America/New_York' from metrics),
    'AT-25: open and overdue follow-ups are reported as of now'
);

create temp table empty_metrics as
select public.business_metrics_data(
    '11111111-1111-4111-8111-111111111111', '2020-01-01', '2020-01-31') as m;

select test.expect(
    (select m->'first_response' = '{"responded": 0, "not_yet": 0, "median_seconds": null}'::jsonb
            and m->'won_value' = '[]'::jsonb
            and (m->'conversations'->>'engaged')::integer = 0 from empty_metrics),
    'AT-25: a range with nothing in it gives zeros and blanks, not errors'
);
select test.expect(
    (select public.business_metrics_data(
        '99999999-9999-4999-8999-999999999999', '2025-11-01', '2025-11-30')) is null,
    'metrics for an unknown business are empty'
);

-- Who may read them
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    (select public.business_metrics('11111111-1111-4111-8111-111111111111', '2025-11-01', '2025-11-30')->'leads')
        = (select m->'leads' from metrics),
    'a member reads their own business''s metrics'
);
select test.expect(
    test.denied($$select public.business_metrics('22222222-2222-4222-8222-222222222222', '2025-11-01', '2025-11-30')$$),
    'a member cannot read another business''s metrics'
);
select test.expect(
    test.denied($$select public.business_metrics_data('22222222-2222-4222-8222-222222222222', '2025-11-01', '2025-11-30')$$),
    'the unchecked metrics are for the backend only'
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
        @> '{"leads": 1, "support_tickets": 1, "knowledge_gaps": 1}'::jsonb,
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

-- =========================================
-- KNOWLEDGE WORKFLOW (migration 012)
-- =========================================

begin;

-- Agent of business A: writes drafts, cannot publish (AT-04)
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    test.affected($$insert into public.knowledge_drafts (business_id, category, title, content)
                    values ('11111111-1111-4111-8111-111111111111', 'general', 'Parking', 'Free parking behind the shop.')$$) = 1,
    'agent can draft a new document'
);
select test.expect(
    test.affected($$insert into public.knowledge_drafts (business_id, document_id, category, title, content)
                    select business_id, id, category, title, 'Draft wording.'
                    from public.knowledge_documents
                    where business_id = '11111111-1111-4111-8111-111111111111' and ref = 'KB001'$$) = 1,
    'agent can draft a change to a published document'
);
select test.expect(
    (select base_version = 1 and author_id = 'aaaaaaaa-0000-4000-8000-000000000002'
     from public.knowledge_drafts where content = 'Draft wording.'),
    'the database records the author and the version the draft started from'
);
select test.expect(
    test.rejected($$insert into public.knowledge_drafts (business_id, document_id, category, title, content)
                    select business_id, id, category, title, 'A second draft.'
                    from public.knowledge_documents
                    where business_id = '11111111-1111-4111-8111-111111111111' and ref = 'KB001'$$, '23505'),
    'a document has one draft at a time'
);
select test.expect(
    test.denied($$insert into public.knowledge_drafts (business_id, category, title, content)
                  values ('22222222-2222-4222-8222-222222222222', 'general', 'x', 'x')$$),
    'agent cannot draft for another business'
);
select test.expect(
    test.denied($$insert into public.knowledge_drafts (business_id, category, title, content, author_id)
                  values ('11111111-1111-4111-8111-111111111111', 'general', 'x', 'x',
                          'aaaaaaaa-0000-4000-8000-000000000001')$$),
    'agent cannot name someone else as the author'
);
select test.expect(
    test.affected($$update public.knowledge_drafts set content = 'Draft wording, improved.'
                    where content = 'Draft wording.'$$) = 1,
    'agent can edit a draft'
);
select test.expect(
    (select version from public.knowledge_drafts where content = 'Draft wording, improved.') = 2,
    'editing a draft raises its version'
);
select test.expect(
    test.denied($$update public.knowledge_drafts set document_id = null$$),
    'a draft cannot be moved to another document'
);
select test.expect(
    test.denied($$select public.publish_knowledge_draft(
                      '11111111-1111-4111-8111-111111111111',
                      (select id from public.knowledge_drafts where title = 'Parking'), 1, null)$$),
    'agent cannot publish a draft of a new document'
);
select test.expect(
    test.denied($$select public.publish_knowledge_draft(
                      '11111111-1111-4111-8111-111111111111',
                      (select id from public.knowledge_drafts where content = 'Draft wording, improved.'), 2, 1)$$),
    'agent cannot publish a draft change'
);
select test.expect(
    (select count(*) from public.knowledge_drafts) = 2
    and (select count(*) from public.knowledge_documents
         where business_id = '11111111-1111-4111-8111-111111111111') = 8
    and (select version from public.knowledge_documents where ref = 'KB001'
         and business_id = '11111111-1111-4111-8111-111111111111') = 1,
    'a refused publish changes nothing'
);

-- AT-19: customers get the published wording while a draft waits.
reset role;
set local role service_role;
select test.expect(
    (select count(*) from public.knowledge_documents
     where business_id = '11111111-1111-4111-8111-111111111111'
       and status = 'published'
       and (content like 'Draft wording%' or title = 'Parking')) = 0,
    'a draft is not part of the published knowledge'
);
reset role;

-- Another business cannot see or publish the drafts.
select test.sign_in('bbbbbbbb-0000-4000-8000-000000000001');
select test.expect(
    (select count(*) from public.knowledge_drafts) = 0,
    'another business cannot read the drafts'
);
reset role;
select test.expect(
    (select id from public.knowledge_drafts where title = 'Parking') is not null,
    'the draft is still there'
);
create temporary table draft_ids on commit drop as
select title, id from public.knowledge_drafts;
grant select on draft_ids to authenticated;
select test.sign_in('bbbbbbbb-0000-4000-8000-000000000001');
select test.expect(
    test.rejected($$select public.publish_knowledge_draft(
                        '11111111-1111-4111-8111-111111111111',
                        (select id from draft_ids where title = 'Parking'), 1, null)$$, 'CS404'),
    'another business''s owner cannot publish the draft'
);
select test.expect(
    test.rejected($$select public.publish_knowledge_draft(
                        '22222222-2222-4222-8222-222222222222',
                        (select id from draft_ids where title = 'Parking'), 1, null)$$, 'CS404'),
    'a draft cannot be published into another business'
);
reset role;

-- Owner of business A publishes.
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');

select test.expect(
    test.rejected($$select public.publish_knowledge_draft(
                        '11111111-1111-4111-8111-111111111111',
                        (select id from draft_ids where title <> 'Parking'), 1, 1)$$, 'CS409'),
    'publishing a draft that changed since it was read is refused'
);
select test.expect(
    test.rejected($$select public.publish_knowledge_draft(
                        '11111111-1111-4111-8111-111111111111',
                        (select id from draft_ids where title <> 'Parking'), 2, 7)$$, 'CS409'),
    'publishing over a document that changed since it was read is refused'
);
select test.expect(
    (select count(*) from public.publish_knowledge_draft(
        '11111111-1111-4111-8111-111111111111',
        (select id from draft_ids where title <> 'Parking'), 2, 1)) = 1,
    'owner can publish a draft change'
);
select test.expect(
    (select content = 'Draft wording, improved.' and version = 2 and status = 'published'
            and updated_by = 'aaaaaaaa-0000-4000-8000-000000000001'
     from public.knowledge_documents
     where ref = 'KB001' and business_id = '11111111-1111-4111-8111-111111111111'),
    'publishing copies the draft into the document as a new version'
);
select test.expect(
    (select v.content not like 'Draft wording%' from public.knowledge_document_versions v
     join public.knowledge_documents d on d.id = v.document_id
     where d.ref = 'KB001' and d.business_id = '11111111-1111-4111-8111-111111111111'
       and v.version = 1),
    'the version it replaced is kept in history'
);
select test.expect(
    (select count(*) from public.knowledge_drafts) = 1,
    'a published draft is removed'
);

-- Rollback: an owner copies version 1 back.
select test.expect(
    test.affected($$update public.knowledge_documents d
                    set content = v.content, title = v.title, category = v.category,
                        keywords = v.keywords, status = 'published'
                    from public.knowledge_document_versions v
                    where v.document_id = d.id and v.version = 1 and d.ref = 'KB001'
                      and d.business_id = '11111111-1111-4111-8111-111111111111'$$) = 1,
    'owner can roll a document back to an earlier version'
);
select test.expect(
    (select d.version = 3 and d.content = v.content
     from public.knowledge_documents d
     join public.knowledge_document_versions v on v.document_id = d.id and v.version = 1
     where d.ref = 'KB001' and d.business_id = '11111111-1111-4111-8111-111111111111'),
    'a rollback is recorded as a new version with the earlier wording'
);
select test.expect(
    (select count(*) from public.knowledge_document_versions v
     join public.knowledge_documents d on d.id = v.document_id
     where d.ref = 'KB001' and d.business_id = '11111111-1111-4111-8111-111111111111') = 2,
    'the version that was rolled back stays in history'
);

select test.expect(
    (select count(*) from public.publish_knowledge_draft(
        '11111111-1111-4111-8111-111111111111',
        (select id from draft_ids where title = 'Parking'), 1, null)) = 1,
    'owner can publish a draft of a new document'
);
select test.expect(
    (select status = 'published' and version = 1 and ref like 'KB-%'
     from public.knowledge_documents where title = 'Parking'),
    'the new document is published with its own reference'
);

rollback;


-- Discarding drafts
begin;

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000003');
select test.affected($$insert into public.knowledge_drafts (business_id, category, title, content)
                       values ('11111111-1111-4111-8111-111111111111', 'general', 'Admin draft', 'x')$$);
reset role;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');
select test.affected($$insert into public.knowledge_drafts (business_id, category, title, content)
                       values ('11111111-1111-4111-8111-111111111111', 'general', 'Agent draft', 'x')$$);

select test.expect(
    test.affected($$delete from public.knowledge_drafts where title = 'Admin draft'$$) = 0,
    'agent cannot discard someone else''s draft'
);
select test.expect(
    test.affected($$delete from public.knowledge_drafts where title = 'Agent draft'$$) = 1,
    'agent can discard their own draft'
);
reset role;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
select test.expect(
    test.affected($$delete from public.knowledge_drafts where title = 'Admin draft'$$) = 1,
    'owner can discard any draft'
);

rollback;


-- Knowledge gaps: grouping, and links to the answer
begin;

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');
select test.expect(
    test.denied($$select public.record_knowledge_gap(
                      '11111111-1111-4111-8111-111111111111', 'x', 'other', 'k')$$),
    'only the backend records knowledge gaps'
);
reset role;

set local role service_role;
select public.record_knowledge_gap('11111111-1111-4111-8111-111111111111', 'Do you sell vouchers?', 'other', 'key-vouchers');
select public.record_knowledge_gap('11111111-1111-4111-8111-111111111111', 'do you sell vouchers', 'other', 'key-vouchers');
select public.record_knowledge_gap('22222222-2222-4222-8222-222222222222', 'Do you sell vouchers?', 'other', 'key-vouchers');
select test.expect(
    (select count(*) = 1 and max(occurrence_count) = 2 and max(question) = 'Do you sell vouchers?'
     from public.knowledge_gaps
     where business_id = '11111111-1111-4111-8111-111111111111' and question_key = 'key-vouchers'),
    'the same question asked again raises the count on the open gap'
);
select test.expect(
    (select occurrence_count from public.knowledge_gaps
     where business_id = '22222222-2222-4222-8222-222222222222' and question_key = 'key-vouchers') = 1,
    'gaps are grouped within one business only'
);
reset role;

-- Agent of business A
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    test.rejected($$update public.knowledge_gaps set status = 'resolved'
                    where question_key = 'key-vouchers'$$, '23514'),
    'a gap cannot be resolved without naming a document'
);
reset role;
create temporary table other_documents on commit drop as
select id from public.knowledge_documents
where business_id = '22222222-2222-4222-8222-222222222222';
grant select on other_documents to authenticated;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');
select test.expect(
    test.rejected($$update public.knowledge_gaps
                    set status = 'resolved', linked_document_id = (select id from other_documents limit 1)
                    where question_key = 'key-vouchers'$$, '23514'),
    'a gap cannot be linked to another business''s document'
);
reset role;
update public.knowledge_documents set status = 'archived'
where business_id = '11111111-1111-4111-8111-111111111111' and ref = 'KB002';
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');
select test.expect(
    test.rejected($$update public.knowledge_gaps
                    set status = 'resolved',
                        linked_document_id = (select id from public.knowledge_documents
                                              where ref = 'KB002'
                                                and business_id = '11111111-1111-4111-8111-111111111111')
                    where question_key = 'key-vouchers'$$, '23514'),
    'a gap cannot be linked to a document that is not published'
);
select test.expect(
    test.affected($$update public.knowledge_gaps
                    set status = 'resolved',
                        linked_document_id = (select id from public.knowledge_documents
                                              where ref = 'KB001'
                                                and business_id = '11111111-1111-4111-8111-111111111111')
                    where question_key = 'key-vouchers'$$) = 1,
    'a member can resolve a gap by naming the published document that answers it'
);
select test.expect(
    (select linked_document_version = 1 and resolved_at is not null
            and resolved_by = 'aaaaaaaa-0000-4000-8000-000000000002'
     from public.knowledge_gaps
     where question_key = 'key-vouchers'),
    'the database records the document version, who resolved the gap and when'
);
select test.expect(
    test.denied($$update public.knowledge_gaps set linked_document_version = 9$$),
    'the recorded version cannot be set by hand'
);
reset role;

-- Asked again after it was resolved: a new open gap.
set local role service_role;
select public.record_knowledge_gap('11111111-1111-4111-8111-111111111111', 'Do you sell vouchers?', 'other', 'key-vouchers');
select test.expect(
    (select count(*) from public.knowledge_gaps
     where business_id = '11111111-1111-4111-8111-111111111111'
       and question_key = 'key-vouchers' and status = 'open' and occurrence_count = 1) = 1,
    'a question asked again after it was resolved opens a new gap'
);
reset role;

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');
select test.expect(
    test.rejected($$update public.knowledge_gaps set status = 'open'
                    where question_key = 'key-vouchers' and status = 'resolved'$$, '23505'),
    'a resolved gap cannot be reopened while the same question is open'
);
select test.expect(
    test.affected($$update public.knowledge_gaps set status = 'dismissed'
                    where question_key = 'key-vouchers' and status = 'resolved'$$) = 1,
    'a member can change a resolved gap'
);
select test.expect(
    (select linked_document_id is null and resolved_at is null
     from public.knowledge_gaps
     where question_key = 'key-vouchers' and status = 'dismissed'),
    'a gap that is no longer resolved loses its link'
);

-- A draft written for a gap resolves it when published.
select test.affected($$insert into public.knowledge_drafts (business_id, gap_id, category, title, content)
                       select business_id, id, 'general', 'Vouchers', 'We sell vouchers at the counter.'
                       from public.knowledge_gaps
                       where question_key = 'key-vouchers' and status = 'open'$$);
reset role;
create temporary table gap_draft on commit drop as
select id from public.knowledge_drafts where title = 'Vouchers';
grant select on gap_draft to authenticated;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000003');
select test.expect(
    (select count(*) from public.publish_knowledge_draft(
        '11111111-1111-4111-8111-111111111111', (select id from gap_draft), 1, null)) = 1,
    'administrator can publish a draft'
);
select test.expect(
    (select g.status = 'resolved' and g.linked_document_version = 1 and d.title = 'Vouchers'
            and g.resolved_by = 'aaaaaaaa-0000-4000-8000-000000000003'
     from public.knowledge_gaps g
     join public.knowledge_documents d on d.id = g.linked_document_id
     where g.question_key = 'key-vouchers' and g.status = 'resolved'),
    'publishing a draft written for a gap resolves the gap and links the document'
);

rollback;


-- A gap that customers still ask is kept by the clean-up.
begin;

update public.businesses set retention_days = 30
where id = '11111111-1111-4111-8111-111111111111';

insert into public.knowledge_gaps (business_id, question, category, created_at) values
    ('11111111-1111-4111-8111-111111111111', 'Asked long ago', 'other', now() - interval '100 days'),
    ('11111111-1111-4111-8111-111111111111', 'Still being asked', 'other', now() - interval '100 days');

set local role service_role;

select public.record_knowledge_gap(
    '11111111-1111-4111-8111-111111111111', 'Still being asked', 'other',
    (select question_key from public.knowledge_gaps where question = 'Still being asked')
);
select test.expect(
    (select public.purge_expired_records()) -> 'knowledge_gaps' = '1'::jsonb,
    'clean-up removes a gap nobody has asked within the retention period'
);
select test.expect(
    (select occurrence_count from public.knowledge_gaps where question = 'Still being asked') = 2,
    'clean-up keeps a gap that was asked again recently'
);

rollback;


-- =========================================
-- TEAM, PRIVACY REQUESTS AND AUDIT LOG (migration 013)
-- =========================================

-- AT-04: agents and administrators cannot manage the team
begin;

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');

select test.expect(
    test.denied($$insert into public.business_invitations (business_id, email, role)
                  values ('11111111-1111-4111-8111-111111111111', 'friend@example.com', 'owner')$$),
    'agent cannot invite a member'
);
select test.expect(
    test.denied($$insert into public.business_members (business_id, user_id, role)
                  values ('11111111-1111-4111-8111-111111111111', 'cccccccc-0000-4000-8000-000000000001', 'agent')$$),
    'agent cannot add a member directly'
);
select test.expect(
    test.affected($$update public.business_members set role = 'owner'$$) = 0,
    'agent cannot change a role'
);
select test.expect(
    test.affected($$delete from public.business_members$$) = 0,
    'agent cannot remove a member'
);
select test.expect(
    (select count(*) from public.business_invitations) = 0
    and (select count(*) from public.audit_logs) = 0
    and (select count(*) from public.privacy_requests) = 0,
    'agent cannot read invitations, the audit log or privacy requests'
);
reset role;

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000003');
select test.expect(
    test.denied($$insert into public.business_invitations (business_id, email, role)
                  values ('11111111-1111-4111-8111-111111111111', 'friend@example.com', 'agent')$$),
    'administrator cannot invite a member'
);
select test.expect(
    test.affected($$update public.business_members set role = 'owner'$$) = 0
    and test.affected($$delete from public.business_members$$) = 0,
    'administrator cannot change roles or remove members'
);
reset role;

select test.expect(
    (select count(*) from public.business_members) = 4
    and (select count(*) from public.business_invitations) = 0,
    'refused team changes change nothing'
);

rollback;


-- Owners invite
begin;

insert into auth.users (id, email) values
    ('dddddddd-0000-4000-8000-000000000001', 'new.person@example.com'),
    ('dddddddd-0000-4000-8000-000000000002', 'unconfirmed@example.com');

update auth.users set email_confirmed_at = null
where id = 'dddddddd-0000-4000-8000-000000000002';

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');

select test.expect(
    test.affected($$insert into public.business_invitations (business_id, email, role)
                    values ('11111111-1111-4111-8111-111111111111', '  New.Person@Example.com ', 'admin')$$) = 1,
    'owner can invite a member'
);
select test.expect(
    (select email = 'new.person@example.com' and status = 'pending'
            and invited_by = 'aaaaaaaa-0000-4000-8000-000000000001'
            and expires_at > now() + interval '6 days'
     from public.business_invitations),
    'the database records the address in lower case, who invited and when it runs out'
);
select test.expect(
    test.rejected($$insert into public.business_invitations (business_id, email)
                    values ('11111111-1111-4111-8111-111111111111', 'NEW.person@example.com')$$, '23505'),
    'a person has one open invitation per business'
);
select test.expect(
    test.rejected($$insert into public.business_invitations (business_id, email)
                    values ('11111111-1111-4111-8111-111111111111', 'Agent-A@example.com')$$, 'CSMEM'),
    'a member cannot be invited again'
);
select test.expect(
    test.rejected($$insert into public.business_invitations (business_id, email)
                    values ('11111111-1111-4111-8111-111111111111', 'not an address')$$, '23514'),
    'an invitation needs an email address'
);
select test.expect(
    test.denied($$insert into public.business_invitations (business_id, email)
                  values ('22222222-2222-4222-8222-222222222222', 'friend@example.com')$$),
    'owner cannot invite to another business'
);
select test.expect(
    test.denied($$insert into public.business_invitations (business_id, email, invited_by)
                  values ('11111111-1111-4111-8111-111111111111', 'friend@example.com',
                          'aaaaaaaa-0000-4000-8000-000000000003')$$),
    'owner cannot name someone else as the inviter'
);
select test.expect(
    test.denied($$update public.business_invitations set status = 'accepted'$$),
    'owner cannot mark an invitation accepted'
);
select test.affected($$insert into public.business_invitations (business_id, email)
                       values ('11111111-1111-4111-8111-111111111111', 'unconfirmed@example.com')$$);
select test.affected($$insert into public.business_invitations (business_id, email)
                       values ('11111111-1111-4111-8111-111111111111', 'changed-mind@example.com')$$);
select test.expect(
    test.affected($$update public.business_invitations set status = 'revoked'
                    where email = 'changed-mind@example.com'$$) = 1,
    'owner can revoke an invitation'
);
select test.expect(
    test.rejected($$update public.business_invitations set status = 'pending'
                    where email = 'changed-mind@example.com'$$, '23514'),
    'a closed invitation stays closed'
);
select test.expect(
    (select count(*) from public.audit_logs
     where action = 'invitation.created'
       and actor_id = 'aaaaaaaa-0000-4000-8000-000000000001' and actor_type = 'member') = 3
    and (select count(*) from public.audit_logs where action = 'invitation.revoked') = 1,
    'invitations are written to the audit log'
);
select test.expect(
    (select count(*) from public.audit_logs where metadata::text like '%@%') = 0,
    'the audit log holds no email addresses'
);
reset role;

-- Another business's owner sees none of it.
select test.sign_in('bbbbbbbb-0000-4000-8000-000000000001');
select test.expect(
    (select count(*) from public.business_invitations) = 0
    and (select count(*) from public.audit_logs
         where business_id = '11111111-1111-4111-8111-111111111111') = 0,
    'another business cannot read the invitations or the audit log'
);
select test.expect(
    test.affected($$update public.business_invitations set status = 'revoked'$$) = 0
    and test.affected($$update public.business_members set role = 'agent'
                        where business_id = '11111111-1111-4111-8111-111111111111'$$) = 0
    and test.affected($$delete from public.business_members
                        where business_id = '11111111-1111-4111-8111-111111111111'$$) = 0,
    'another business''s owner cannot change the team'
);
select test.expect(
    (select public.accept_business_invitations()) = 0,
    'an invitation for someone else''s address is not accepted'
);
reset role;

-- An address that was never confirmed joins nothing.
select test.sign_in('dddddddd-0000-4000-8000-000000000002');
select test.expect(
    (select public.accept_business_invitations()) = 0,
    'an unconfirmed email address does not accept an invitation'
);
reset role;

-- The invited person signs in.
select test.sign_in('dddddddd-0000-4000-8000-000000000001');
select test.expect(
    (select count(*) from public.leads) = 0,
    'an invited person sees nothing before accepting'
);
select test.expect(
    (select public.accept_business_invitations()) = 1,
    'signing in with the invited address accepts the invitation'
);
select test.expect(
    (select role from public.business_members
     where user_id = 'dddddddd-0000-4000-8000-000000000001') = 'admin',
    'the new member has the invited role'
);
select test.expect(
    (select public.accept_business_invitations()) = 0,
    'an invitation is accepted once'
);
reset role;
select test.expect(
    (select status = 'accepted' and accepted_by = 'dddddddd-0000-4000-8000-000000000001'
            and closed_at is not null
     from public.business_invitations where email = 'new.person@example.com'),
    'the invitation records who accepted it'
);
select test.expect(
    (select count(*) from public.audit_logs
     where action = 'member.added' and object_id = 'dddddddd-0000-4000-8000-000000000001') = 1
    and (select count(*) from public.audit_logs where action = 'invitation.accepted') = 1,
    'joining is written to the audit log'
);

-- An invitation that ran out is not accepted, and can be sent again.
update auth.users set email_confirmed_at = now()
where id = 'dddddddd-0000-4000-8000-000000000002';
update public.business_invitations set expires_at = now() - interval '1 minute'
where email = 'unconfirmed@example.com';
select test.sign_in('dddddddd-0000-4000-8000-000000000002');
select test.expect(
    (select public.accept_business_invitations()) = 0,
    'an invitation that ran out is not accepted'
);
reset role;
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
select test.expect(
    test.affected($$insert into public.business_invitations (business_id, email)
                    values ('11111111-1111-4111-8111-111111111111', 'unconfirmed@example.com')$$) = 1,
    'a person whose invitation ran out can be invited again'
);
reset role;
select test.expect(
    (select count(*) from public.business_invitations
     where email = 'unconfirmed@example.com' and status = 'expired') = 1,
    'the old invitation is marked as run out'
);

rollback;


-- Roles, removal, and the last owner
begin;

update public.leads set assignee_id = 'aaaaaaaa-0000-4000-8000-000000000002'
where name = 'Lead A';
update public.support_tickets set assignee_id = 'aaaaaaaa-0000-4000-8000-000000000002'
where subject = 'Ticket A';

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');

select test.expect(
    (select count(*) from public.business_members) = 3,
    'owner sees the members of their own business only'
);
select test.expect(
    test.rejected($$update public.business_members set role = 'agent'
                    where user_id = 'aaaaaaaa-0000-4000-8000-000000000001'$$, 'CSOWN'),
    'the last owner cannot give up the role'
);
select test.expect(
    test.rejected($$delete from public.business_members
                    where user_id = 'aaaaaaaa-0000-4000-8000-000000000001'$$, 'CSOWN'),
    'the last owner cannot be removed'
);
select test.expect(
    test.denied($$update public.business_members
                  set business_id = '22222222-2222-4222-8222-222222222222'$$),
    'a membership cannot be moved to another business'
);
select test.expect(
    test.affected($$update public.business_members set role = 'admin'
                    where user_id = 'aaaaaaaa-0000-4000-8000-000000000002'$$) = 1,
    'owner can change a member''s role'
);
select test.expect(
    (select metadata = '{"from": "agent", "to": "admin"}'::jsonb from public.audit_logs
     where action = 'member.role_changed'),
    'a role change is written to the audit log with the old and new role'
);
select test.expect(
    test.affected($$delete from public.business_members
                    where user_id = 'aaaaaaaa-0000-4000-8000-000000000002'$$) = 1,
    'owner can remove a member'
);
select test.expect(
    (select assignee_id is null from public.leads where name = 'Lead A')
    and (select assignee_id is null from public.support_tickets where subject = 'Ticket A'),
    'nothing stays assigned to a removed member'
);
select test.expect(
    (select count(*) from public.audit_logs
     where action = 'member.removed' and object_id = 'aaaaaaaa-0000-4000-8000-000000000002') = 1,
    'a removal is written to the audit log'
);
reset role;

-- The removed member has no access left.
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');
select test.expect(
    (select count(*) from public.leads) = 0
    and (select count(*) from public.knowledge_documents) = 0,
    'a removed member reads nothing'
);
reset role;

-- With a second owner, the first can step down.
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
select test.affected($$update public.business_members set role = 'owner'
                       where user_id = 'aaaaaaaa-0000-4000-8000-000000000003'$$);
select test.expect(
    test.affected($$update public.business_members set role = 'agent'
                    where user_id = 'aaaaaaaa-0000-4000-8000-000000000001'$$) = 1,
    'an owner can step down when another owner remains'
);
select test.expect(
    test.affected($$update public.business_members set role = 'owner'$$) = 0,
    'a former owner cannot take the role back'
);
reset role;

-- Deleting the account of a last owner is refused; deleting a business is not.
select test.expect(
    test.rejected($$delete from auth.users where id = 'aaaaaaaa-0000-4000-8000-000000000003'$$, 'CSOWN'),
    'the account of a business''s last owner cannot be deleted'
);
insert into public.businesses (id, name, industry)
values ('33333333-3333-4333-8333-333333333333', 'Short-lived Business', 'Retail');
insert into public.business_members (business_id, user_id, role)
values ('33333333-3333-4333-8333-333333333333', 'cccccccc-0000-4000-8000-000000000001', 'owner');
select test.expect(
    test.affected($$delete from public.businesses where id = '33333333-3333-4333-8333-333333333333'$$) = 1,
    'a business can still be deleted with its last owner'
);

rollback;


-- AT-23: a customer asks for deletion
begin;

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
select test.expect(
    test.denied($$select public.record_privacy_request('11111111-1111-4111-8111-111111111111', 'x@example.com')$$),
    'only the backend records a privacy request'
);
reset role;

-- The customer's records: a lead from a conversation, a ticket,
-- and a lead with another business under the same address.
insert into public.conversations (id, business_id) values
    ('eeeeeeee-0000-4000-8000-000000000001', '11111111-1111-4111-8111-111111111111'),
    ('eeeeeeee-0000-4000-8000-000000000002', '11111111-1111-4111-8111-111111111111');
insert into public.conversation_messages (business_id, conversation_id, sequence_no, role, content) values
    ('11111111-1111-4111-8111-111111111111', 'eeeeeeee-0000-4000-8000-000000000001', 1, 'customer', 'My number is 555 0100, I am Gone Customer.'),
    ('11111111-1111-4111-8111-111111111111', 'eeeeeeee-0000-4000-8000-000000000002', 1, 'customer', 'Someone else entirely.');
insert into public.leads (business_id, name, email, interest, consent, conversation_id) values
    ('11111111-1111-4111-8111-111111111111', 'Gone Customer', 'Gone@Example.com', 'Brakes', true, 'eeeeeeee-0000-4000-8000-000000000001'),
    ('11111111-1111-4111-8111-111111111111', 'Staying Customer', 'staying@example.com', 'Brakes', true, 'eeeeeeee-0000-4000-8000-000000000002'),
    ('22222222-2222-4222-8222-222222222222', 'Gone Customer', 'gone@example.com', 'Bread', true, null);
insert into public.support_tickets (business_id, email, subject, description, consent) values
    ('11111111-1111-4111-8111-111111111111', 'gone@example.com', 'Gone ticket', 'Help', true);

create temporary table before_erasure on commit drop as
select
    (select count(*) from public.notifications n
     where n.business_id = '11111111-1111-4111-8111-111111111111'
       and n.state = 'queued'
       and (n.lead_id in (select id from public.leads where name = 'Gone Customer')
            or n.ticket_id in (select id from public.support_tickets where subject = 'Gone ticket'))
    ) as queued_alerts,
    (select count(*) from public.notifications) as all_alerts;

set local role service_role;
select public.record_privacy_request('11111111-1111-4111-8111-111111111111', ' GONE@example.com ');
select public.record_privacy_request('11111111-1111-4111-8111-111111111111', 'gone@example.com');
select public.record_privacy_request('11111111-1111-4111-8111-111111111111', 'nobody@example.com');
select public.record_privacy_request('22222222-2222-4222-8222-222222222222', 'gone@example.com');
reset role;

select test.expect(
    (select count(*) from public.privacy_requests
     where business_id = '11111111-1111-4111-8111-111111111111') = 2,
    'the same request twice is one request'
);
select test.expect(
    (select queued_alerts from before_erasure) = 2,
    'alerts about the customer''s lead and ticket are waiting to be sent'
);
select test.expect(
    (select count(*) from public.audit_logs
     where action = 'privacy.request_received' and actor_type = 'customer' and actor_id is null) = 3,
    'a request is written to the audit log as coming from a customer'
);

create temporary table request_ids on commit drop as
select business_id, email, id from public.privacy_requests;
grant select on request_ids to authenticated;

-- Agent: no part in it
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');
select test.expect(
    test.denied($$select public.complete_privacy_request('11111111-1111-4111-8111-111111111111',
                      (select id from request_ids where email = 'gone@example.com'
                       and business_id = '11111111-1111-4111-8111-111111111111'))$$),
    'agent cannot approve a deletion request'
);
select test.expect(
    test.denied($$select public.erase_customer_records('11111111-1111-4111-8111-111111111111', 'gone@example.com')$$),
    'agent cannot delete a customer''s data'
);
select test.expect(
    test.affected($$update public.privacy_requests set status = 'declined'$$) = 0,
    'agent cannot decline a deletion request'
);
reset role;

-- Another business's owner
select test.sign_in('bbbbbbbb-0000-4000-8000-000000000001');
select test.expect(
    (select count(*) from public.privacy_requests) = 1,
    'an owner sees their own business''s requests only'
);
select test.expect(
    test.denied($$select public.complete_privacy_request('11111111-1111-4111-8111-111111111111',
                      (select id from request_ids where email = 'gone@example.com'
                       and business_id = '11111111-1111-4111-8111-111111111111'))$$),
    'another business''s owner cannot approve the request'
);
select test.expect(
    test.rejected($$select public.complete_privacy_request('22222222-2222-4222-8222-222222222222',
                        (select id from request_ids where email = 'gone@example.com'
                         and business_id = '11111111-1111-4111-8111-111111111111'))$$, 'CS404'),
    'a request cannot be approved under another business'
);
reset role;

select test.expect(
    (select count(*) from public.leads where name = 'Gone Customer') = 2
    and (select count(*) from public.privacy_requests where status = 'pending') = 3,
    'refused approvals delete nothing'
);

-- Administrator of business A: declines one, cannot fake a completion
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000003');
select test.expect(
    test.denied($$update public.privacy_requests set status = 'completed'$$),
    'a request cannot be marked completed without deleting the data'
);
select test.expect(
    test.affected($$update public.privacy_requests set status = 'declined'
                    where email = 'nobody@example.com'$$) = 1,
    'administrator can decline a request'
);
select test.expect(
    (select count(*) from public.privacy_requests
     where status = 'declined' and email is null and handled_at is not null
       and handled_by = 'aaaaaaaa-0000-4000-8000-000000000003') = 1,
    'a declined request loses its email address and records who handled it'
);
reset role;

-- Owner of business A approves.
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
create temporary table erasure_result on commit drop as
select public.complete_privacy_request(
    '11111111-1111-4111-8111-111111111111',
    (select id from request_ids where email = 'gone@example.com'
     and business_id = '11111111-1111-4111-8111-111111111111')
) as outcome;
reset role;

select test.expect(
    (select outcome @> '{"leads": 1, "support_tickets": 1, "conversations": 1}'::jsonb
            and (outcome ->> 'alerts_cancelled')::integer = (select queued_alerts from before_erasure)
     from erasure_result),
    'approving reports what was deleted and how many waiting alerts were cancelled'
);
select test.expect(
    (select count(*) from public.leads
     where business_id = '11111111-1111-4111-8111-111111111111' and lower(email) = 'gone@example.com') = 0
    and (select count(*) from public.support_tickets where email = 'gone@example.com') = 0,
    'AT-23: the customer''s leads and tickets are deleted'
);
select test.expect(
    (select count(*) from public.conversations where id = 'eeeeeeee-0000-4000-8000-000000000001') = 0
    and (select count(*) from public.conversation_messages where content like '%555 0100%') = 0,
    'AT-23: the customer''s conversation and its messages are deleted'
);
select test.expect(
    (select count(*) from public.notifications)
        < (select all_alerts from before_erasure)
    and (select count(*) from public.notifications n
         where n.lead_id is not null
           and not exists (select 1 from public.leads l where l.id = n.lead_id)) = 0,
    'AT-23: alerts about the deleted records are gone, so none can be sent'
);
select test.expect(
    (select count(*) from public.leads where name = 'Staying Customer') = 1
    and (select count(*) from public.conversation_messages where content = 'Someone else entirely.') = 1,
    'another customer''s records are untouched'
);
select test.expect(
    (select count(*) from public.leads
     where business_id = '22222222-2222-4222-8222-222222222222' and email = 'gone@example.com') = 1
    and (select count(*) from public.privacy_requests
         where business_id = '22222222-2222-4222-8222-222222222222' and status = 'pending') = 1,
    'AT-23: the same address with another business is untouched'
);
select test.expect(
    (select status = 'completed' and email is null and handled_at is not null
            and handled_by = 'aaaaaaaa-0000-4000-8000-000000000001'
            and outcome @> '{"leads": 1}'::jsonb
     from public.privacy_requests
     where id = (select id from request_ids where email = 'gone@example.com'
                 and business_id = '11111111-1111-4111-8111-111111111111')),
    'the request is completed, without its email address, with the outcome'
);
select test.expect(
    (select count(*) from public.audit_logs
     where action in ('privacy.customer_erased', 'privacy.request_completed')
       and actor_id = 'aaaaaaaa-0000-4000-8000-000000000001') = 2
    and (select count(*) from public.audit_logs where metadata::text ilike '%gone%') = 0,
    'the deletion is written to the audit log without the customer''s details'
);

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');
select test.expect(
    test.rejected($$select public.complete_privacy_request('11111111-1111-4111-8111-111111111111',
                        (select id from request_ids where email = 'gone@example.com'
                         and business_id = '11111111-1111-4111-8111-111111111111'))$$, 'CS404'),
    'a request is approved once'
);
reset role;

rollback;


-- The audit log: other entries, and nobody edits it
begin;

select test.sign_in('aaaaaaaa-0000-4000-8000-000000000001');

select test.affected($$update public.knowledge_documents set content = 'New wording.'
                       where ref = 'KB001' and business_id = '11111111-1111-4111-8111-111111111111'$$);
select test.affected($$update public.knowledge_documents set status = 'archived'
                       where ref = 'KB001' and business_id = '11111111-1111-4111-8111-111111111111'$$);
select test.affected($$update public.knowledge_documents set keywords = '{x}'
                       where ref = 'KB001' and business_id = '11111111-1111-4111-8111-111111111111'$$);
select test.affected($$update public.businesses set retention_days = 90
                       where id = '11111111-1111-4111-8111-111111111111'$$);

select test.expect(
    (select array_agg(action order by created_at) from public.audit_logs
     where created_at >= now())
        = array['knowledge.published', 'knowledge.unpublished', 'privacy.retention_changed'],
    'publishing, unpublishing and a retention change are written to the audit log'
);
select test.expect(
    (select metadata @> '{"ref": "KB001", "version": 2}'::jsonb from public.audit_logs
     where action = 'knowledge.published')
    and (select count(*) from public.audit_logs where metadata::text like '%New wording%') = 0,
    'a knowledge entry names the document and version, not its wording'
);
select test.expect(
    test.denied($$insert into public.audit_logs (business_id, actor_type, action)
                  values ('11111111-1111-4111-8111-111111111111', 'member', 'made.up')$$)
    and test.denied($$update public.audit_logs set action = 'nothing.happened'$$)
    and test.denied($$delete from public.audit_logs$$),
    'owner cannot add, change or delete audit entries'
);
select test.expect(
    test.denied($$select public.record_audit('11111111-1111-4111-8111-111111111111', 'made.up', null, null, '{}'::jsonb)$$),
    'owner cannot write to the audit log through its function'
);
reset role;

rollback;


-- Clean-up of audit entries and handled requests
begin;

update public.businesses set retention_days = 30
where id = '11111111-1111-4111-8111-111111111111';

insert into public.audit_logs (business_id, actor_type, action, created_at) values
    ('11111111-1111-4111-8111-111111111111', 'backend', 'old.entry', now() - interval '400 days'),
    ('11111111-1111-4111-8111-111111111111', 'backend', 'recent.entry', now() - interval '300 days');

insert into public.privacy_requests (business_id, email, status, handled_at, created_at) values
    ('11111111-1111-4111-8111-111111111111', null, 'completed', now() - interval '100 days', now() - interval '101 days'),
    ('11111111-1111-4111-8111-111111111111', null, 'declined', now() - interval '5 days', now() - interval '6 days'),
    ('11111111-1111-4111-8111-111111111111', 'waiting@example.com', 'pending', null, now() - interval '200 days');

set local role service_role;

select test.expect(
    (select public.purge_expired_records())
        @> '{"privacy_requests": 1, "audit_logs": 1}'::jsonb,
    'clean-up removes audit entries after a year and handled requests after the retention period'
);
select test.expect(
    (select count(*) from public.privacy_requests where status = 'pending') = 1
    and (select count(*) from public.audit_logs where action = 'recent.entry') = 1,
    'clean-up keeps a request that is still waiting and recent audit entries'
);

rollback;



-- =========================================
-- SHARED LIMITS AND AI SPEND CAP (migration 014)
-- =========================================

-- Nobody but the backend.
begin;
select test.sign_in('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa');

select test.expect(
    test.denied($$select * from public.rate_limit_counters$$)
    and test.denied($$select * from public.ai_usage_daily$$),
    'an owner cannot read the rate limit counters or AI usage'
);
select test.expect(
    test.denied($$select public.hit_rate_limits('[{"key":"0123456789abcdef","limit":1,"window":60}]'::jsonb)$$)
    and test.denied($$select public.reserve_ai_request('11111111-1111-4111-8111-111111111111', 1000000, null, 10)$$)
    and test.denied($$select public.settle_ai_request('11111111-1111-4111-8111-111111111111', current_date, 10, 5)$$)
    and test.denied($$select public.purge_operational_records()$$),
    'an owner cannot count against a limit, reserve AI allowance or run the clean-up'
);
select test.expect(
    test.denied($$update public.businesses set daily_ai_token_cap = 999999999 where id = '11111111-1111-4111-8111-111111111111'$$),
    'an owner cannot raise their own AI allowance'
);
rollback;

begin;
set local role anon;
select test.expect(
    test.denied($$select public.hit_rate_limits('[{"key":"0123456789abcdef","limit":1,"window":60}]'::jsonb)$$)
    and test.denied($$select public.reserve_ai_request('11111111-1111-4111-8111-111111111111', 1000000, null, 10)$$),
    'a visitor cannot call the limit or allowance functions'
);
rollback;

-- Rate limits.
begin;
set local role service_role;

select test.expect(
    public.hit_rate_limits('[{"key":"limit-a-0123456789","limit":2,"window":60}]'::jsonb) is null
    and public.hit_rate_limits('[{"key":"limit-a-0123456789","limit":2,"window":60}]'::jsonb) is null,
    'events within the limit are allowed'
);
select test.expect(
    (public.hit_rate_limits('[{"key":"limit-a-0123456789","limit":2,"window":60}]'::jsonb) ->> 'index')::integer = 0
    and (public.hit_rate_limits('[{"key":"limit-a-0123456789","limit":2,"window":60}]'::jsonb) ->> 'wait')::integer between 1 and 60,
    'the event over the limit is refused, with how long to wait'
);
select test.expect(
    (select events from public.rate_limit_counters where key = 'limit-a-0123456789') = 3,
    'refused events are not counted without end'
);
select test.expect(
    public.hit_rate_limits('[{"key":"limit-b-0123456789","limit":2,"window":60}]'::jsonb) is null,
    'another subject has its own count'
);

-- Several limits at once: stops at the first full one.
select test.expect(
    public.hit_rate_limits('[
        {"key":"limit-c-0123456789","limit":5,"window":60},
        {"key":"limit-a-0123456789","limit":2,"window":60},
        {"key":"limit-d-0123456789","limit":5,"window":60}
    ]'::jsonb) ->> 'index' = '1',
    'with several limits, the one that is full is named'
);
select test.expect(
    (select events from public.rate_limit_counters where key = 'limit-c-0123456789') = 1
    and not exists (select 1 from public.rate_limit_counters where key = 'limit-d-0123456789'),
    'limits before the full one are counted, limits after it are not'
);

-- Looking without counting.
select test.expect(
    public.hit_rate_limits('[{"key":"limit-e-0123456789","limit":1,"window":60}]'::jsonb, false) is null
    and not exists (select 1 from public.rate_limit_counters where key = 'limit-e-0123456789'),
    'looking at a limit does not count against it'
);
select test.expect(
    public.hit_rate_limits('[{"key":"limit-e-0123456789","limit":1,"window":60}]'::jsonb) is null
    and public.hit_rate_limits('[{"key":"limit-e-0123456789","limit":1,"window":60}]'::jsonb, false) ->> 'index' = '0',
    'looking reports a limit that is full'
);

-- A finished window starts again.
update public.rate_limit_counters
set window_start = now() - interval '2 minutes', expires_at = now() - interval '1 minute'
where key = 'limit-a-0123456789';

select test.expect(
    public.hit_rate_limits('[{"key":"limit-a-0123456789","limit":2,"window":60}]'::jsonb) is null,
    'once the window has passed, events are allowed again'
);
select test.expect(
    (select events from public.rate_limit_counters where key = 'limit-a-0123456789') = 1,
    'and the count starts again'
);

select test.expect(
    test.rejected($$select public.hit_rate_limits('[{"key":"limit-a-0123456789","limit":0,"window":60}]'::jsonb)$$, '22023')
    and test.rejected($$select public.hit_rate_limits('{"key":"x"}'::jsonb)$$, '22023')
    and test.rejected($$select public.hit_rate_limits('[{"limit":1,"window":60}]'::jsonb)$$, '22023'),
    'a malformed limit check is refused'
);
rollback;

-- AI allowance (AT-21).
begin;
set local role service_role;

select test.expect(
    public.reserve_ai_request('11111111-1111-4111-8111-111111111111', 10000, null, 4000)
        @> '{"allowed": true, "used": 4000, "cap": 10000}'::jsonb,
    'an AI request within the allowance is reserved'
);
select test.expect(
    public.reserve_ai_request('11111111-1111-4111-8111-111111111111', 10000, null, 4000)
        @> '{"allowed": true, "used": 8000}'::jsonb,
    'a second request is reserved on top of the first'
);
select test.expect(
    public.reserve_ai_request('11111111-1111-4111-8111-111111111111', 10000, null, 4000)
        @> '{"allowed": false, "reason": "business", "used": 8000}'::jsonb,
    'a request that would pass the allowance is refused before any AI call'
);
select test.expect(
    (select (requests, refused, reserved_tokens, used_tokens) = (2, 1, 8000::bigint, 0::bigint)
     from public.ai_usage_daily
     where business_id = '11111111-1111-4111-8111-111111111111'),
    'the day''s usage counts allowed and refused requests'
);

-- Settling frees what was not used.
select public.settle_ai_request('11111111-1111-4111-8111-111111111111', (now() at time zone 'utc')::date, 4000, 900);

select test.expect(
    (select (reserved_tokens, used_tokens) = (4000::bigint, 900::bigint)
     from public.ai_usage_daily
     where business_id = '11111111-1111-4111-8111-111111111111'),
    'settling replaces the reservation with what was really used'
);
select test.expect(
    public.reserve_ai_request('11111111-1111-4111-8111-111111111111', 10000, null, 4000)
        @> '{"allowed": true, "used": 8900}'::jsonb,
    'the freed allowance can be used by the next request'
);

-- Unknown use counts in full.
select public.settle_ai_request('11111111-1111-4111-8111-111111111111', (now() at time zone 'utc')::date, 4000, null);

select test.expect(
    (select (reserved_tokens, used_tokens) = (4000::bigint, 4900::bigint)
     from public.ai_usage_daily
     where business_id = '11111111-1111-4111-8111-111111111111'),
    'a request whose use is unknown counts as its whole reservation'
);

-- The activity log: once each.
select test.expect(
    (select count(*) from public.audit_logs
     where business_id = '11111111-1111-4111-8111-111111111111'
       and action = 'usage.cap_warning') = 1
    and (select count(*) from public.audit_logs
     where business_id = '11111111-1111-4111-8111-111111111111'
       and action = 'usage.cap_reached') = 1,
    'passing 80% and reaching the allowance are each logged once a day'
);
select test.expect(
    public.reserve_ai_request('11111111-1111-4111-8111-111111111111', 10000, null, 4000) @> '{"allowed": false}'::jsonb,
    'the allowance stays reached for the rest of the day'
);
select test.expect(
    (select count(*) from public.audit_logs where action = 'usage.cap_reached') = 1,
    'further refusals the same day are not logged again'
);

-- Another business has its own allowance.
select test.expect(
    public.reserve_ai_request('22222222-2222-4222-8222-222222222222', 10000, null, 4000)
        @> '{"allowed": true, "used": 4000}'::jsonb,
    'one business reaching its allowance does not stop another'
);

-- The allowance for every business together.
select test.expect(
    public.reserve_ai_request('22222222-2222-4222-8222-222222222222', 10000, 16000, 4000)
        @> '{"allowed": false, "reason": "deployment"}'::jsonb,
    'the allowance for the whole deployment counts every business'
);
select test.expect(
    public.reserve_ai_request('22222222-2222-4222-8222-222222222222', 10000, 100000, 4000)
        @> '{"allowed": true}'::jsonb,
    'and allows a request while there is room'
);

select test.expect(
    test.rejected($$select public.reserve_ai_request('99999999-9999-4999-8999-999999999999', 10000, null, 4000)$$, 'CS404')
    and test.rejected($$select public.reserve_ai_request('11111111-1111-4111-8111-111111111111', 0, null, 4000)$$, '22023'),
    'an unknown business or an invalid allowance is refused'
);
rollback;

-- A business's own allowance wins over the default.
begin;
update public.businesses set daily_ai_token_cap = 5000
where id = '11111111-1111-4111-8111-111111111111';

set local role service_role;

select test.expect(
    public.reserve_ai_request('11111111-1111-4111-8111-111111111111', 1000000, null, 4000) @> '{"allowed": true, "cap": 5000}'::jsonb
    and public.reserve_ai_request('11111111-1111-4111-8111-111111111111', 1000000, null, 4000) @> '{"allowed": false, "reason": "business"}'::jsonb,
    'a business''s own allowance is used when it has one'
);
rollback;

-- Clean-up.
begin;
insert into public.rate_limit_counters (key, window_start, events, expires_at) values
    ('old-counter-0123456789', now() - interval '3 days', 4, now() - interval '2 days'),
    ('new-counter-0123456789', now(), 1, now() + interval '1 minute');

insert into public.ai_usage_daily (business_id, day, reserved_tokens, used_tokens) values
    ('11111111-1111-4111-8111-111111111111', (now() at time zone 'utc')::date - 500, 0, 10),
    ('11111111-1111-4111-8111-111111111111', (now() at time zone 'utc')::date - 1, 4000, 100),
    ('11111111-1111-4111-8111-111111111111', (now() at time zone 'utc')::date, 4000, 100);

set local role service_role;

select test.expect(
    public.purge_operational_records() = '{"rate_limit_counters": 1, "ai_usage_days": 1}'::jsonb,
    'clean-up removes finished limit windows and usage older than 400 days'
);
select test.expect(
    exists (select 1 from public.rate_limit_counters where key = 'new-counter-0123456789'),
    'clean-up keeps a limit window that is still running'
);
select test.expect(
    (select (reserved_tokens, used_tokens) = (0::bigint, 4100::bigint) from public.ai_usage_daily
     where day = (now() at time zone 'utc')::date - 1)
    and (select reserved_tokens = 4000 from public.ai_usage_daily
     where day = (now() at time zone 'utc')::date),
    'a reservation left from yesterday counts as used; today''s is untouched'
);
rollback;



-- =========================================
-- WIDGET SIGHTINGS (migration 015)
-- =========================================

begin;
update public.businesses
set allowed_origins = array['https://shop-a.example']
where id = '11111111-1111-4111-8111-111111111111';

set local role service_role;

select test.expect(
    public.record_widget_sighting('11111111-1111-4111-8111-111111111111', 'https://shop-a.example'),
    'the widget seen on a listed website is noted'
);
select test.expect(
    not public.record_widget_sighting('11111111-1111-4111-8111-111111111111', 'https://not-listed.example'),
    'a website the business has not listed is not noted'
);
select test.expect(
    not public.record_widget_sighting('11111111-1111-4111-8111-111111111111', 'https://shop-a.example'),
    'a second sighting within 10 minutes writes nothing'
);
update public.widget_sightings
set first_seen_at = now() - interval '1 day', last_seen_at = now() - interval '1 hour';
select test.expect(
    public.record_widget_sighting('11111111-1111-4111-8111-111111111111', 'https://shop-a.example'),
    'a sighting after 10 minutes is written'
);
select test.expect(
    (select last_seen_at > now() - interval '1 minute'
            and first_seen_at < now() - interval '23 hours'
     from public.widget_sightings),
    'a later sighting moves the last-seen time and keeps the first'
);
select test.expect(
    (select count(*) = 1 from public.widget_sightings),
    'only the listed website has a row'
);
reset role;

-- Members of business A see it; agents too.
select test.sign_in('aaaaaaaa-0000-4000-8000-000000000002');
select test.expect(
    (select count(*) = 1 from public.widget_sightings),
    'an agent of the business sees where its widget was seen'
);
select test.expect(
    test.denied($$insert into public.widget_sightings (business_id, origin)
                  values ('11111111-1111-4111-8111-111111111111', 'https://fake.example')$$)
    and test.denied($$select public.record_widget_sighting('11111111-1111-4111-8111-111111111111', 'https://shop-a.example')$$),
    'a member cannot add sightings or call the function'
);
reset role;

-- Another business's owner sees nothing.
select test.sign_in('bbbbbbbb-0000-4000-8000-000000000001');
select test.expect(
    (select count(*) = 0 from public.widget_sightings),
    'another business cannot see where this widget was seen'
);
reset role;

set local role anon;
select test.expect(
    test.denied($$select * from public.widget_sightings$$)
    and test.denied($$select public.record_widget_sighting('11111111-1111-4111-8111-111111111111', 'https://shop-a.example')$$),
    'a visitor cannot read sightings or note one'
);
rollback;


-- =========================================
-- SELF-SERVICE SIGN-UP (migration 016)
-- =========================================

begin;
set local role service_role;

select test.expect(
    (select created and new_slug = 'sunny-side-roofing'
     from public.sign_up_business(
         '  Sunny   Side Roofing ', 'Home improvement',
         'Owner@NewBiz.example', 'https://sunnyside.example')),
    'a sign-up creates the business with a readable address'
);
select test.expect(
    (select created_via = 'signup'
            and name = 'Sunny Side Roofing'
            and notification_emails = array['owner@newbiz.example']
            and allowed_origins = array['https://sunnyside.example']
     from public.businesses where slug = 'sunny-side-roofing'),
    'the new business is marked as a sign-up, alerts go to the owner, its website is listed'
);
select test.expect(
    (select count(*) = 1
     from public.business_invitations i
     join public.businesses b on b.id = i.business_id
     where b.slug = 'sunny-side-roofing'
       and i.email = 'owner@newbiz.example'
       and i.role = 'owner'
       and i.status = 'pending'
       and i.invited_by is null),
    'an owner invitation waits for the address, with nobody as the inviter'
);
select test.expect(
    (select not created and new_slug = 'sunny-side-roofing'
     from public.sign_up_business(
         'Sunny Side Roofing Again', 'Home improvement',
         'owner@newbiz.example')),
    'the same address again gets the same business, not a second one'
);
select test.expect(
    (select count(*) = 1 from public.businesses where created_via = 'signup'),
    'a retry creates nothing'
);
select test.expect(
    (select new_slug = 'sunny-side-roofing-2'
     from public.sign_up_business(
         'Sunny Side Roofing', 'Home improvement', 'other@newbiz.example')),
    'the same name from someone else gets a numbered address'
);
select test.expect(
    (select new_slug like 'business%'
     from public.sign_up_business('!!!', 'Retail', 'symbols@newbiz.example')),
    'a name with no letters gets a plain address'
);
select test.expect(
    (select new_slug <> 'default'
     from public.sign_up_business('Default', 'Retail', 'default@newbiz.example')),
    'the deployment''s own address is never given out'
);
select test.expect(
    (select count(*) = 4 from public.businesses where created_via = 'signup'),
    'four sign-ups made four businesses'
);

-- The plan chosen at sign-up (migration 017).
select test.expect(
    (select requested_plan is null
     from public.businesses where slug = 'sunny-side-roofing'),
    'a sign-up without a plan records none'
);
select test.expect(
    (select created and new_slug = 'plan-picked'
     from public.sign_up_business(
         'Plan Picked', 'Retail', 'plan@newbiz.example', null, ' Assisted ')),
    'a sign-up may name a plan'
);
select test.expect(
    (select requested_plan = 'assisted'
     from public.businesses where slug = 'plan-picked'),
    'the plan is kept with the business, tidied to lower case'
);
-- (Each call is its own statement: the order in
-- which "and" evaluates two subqueries is not
-- promised.)
select test.expect(
    (select not created and new_slug = 'plan-picked'
     from public.sign_up_business(
         'Plan Picked', 'Retail', 'plan@newbiz.example', null, 'starter')),
    'signing up again with another plan keeps the business'
);
select test.expect(
    (select requested_plan = 'starter'
     from public.businesses where slug = 'plan-picked'),
    'and takes the new plan'
);
select test.expect(
    (select not created
     from public.sign_up_business(
         'Plan Picked', 'Retail', 'plan@newbiz.example')),
    'signing up again without a plan keeps the business'
);
select test.expect(
    (select requested_plan = 'starter'
     from public.businesses where slug = 'plan-picked'),
    'and keeps the plan recorded before'
);
select test.expect(
    test.rejected($$select public.sign_up_business('Shop', 'Retail', 'badplan@newbiz.example', null, 'Gold Plan!')$$, '23514'),
    'a plan that is not an identifier is refused'
);
select test.expect(
    test.rejected($$select public.sign_up_business('Shop', 'Retail', 'not-an-address')$$, '23514')
    and test.rejected($$select public.sign_up_business('S', 'Retail', 'short@newbiz.example')$$, '23514')
    and test.rejected($$select public.sign_up_business('Shop', 'Retail', 'site@newbiz.example', 'javascript:alert(1)')$$, '23514'),
    'a bad address, a one-letter name or a bad website is refused'
);
reset role;

-- The owner confirms the address and signs in: the
-- existing invitation flow makes them the owner.
insert into auth.users (id, email)
values ('dddddddd-0000-4000-8000-000000000001', 'owner@newbiz.example');
select test.sign_in('dddddddd-0000-4000-8000-000000000001');
select test.expect(
    public.accept_business_invitations() = 1,
    'signing in with the confirmed address accepts the sign-up invitation'
);
select test.expect(
    (select count(*) = 1
     from public.business_members m
     join public.businesses b on b.id = m.business_id
     where b.slug = 'sunny-side-roofing'
       and m.user_id = 'dddddddd-0000-4000-8000-000000000001'
       and m.role = 'owner'),
    'the person who signed up is the owner of their business'
);
select test.expect(
    test.denied($$select public.sign_up_business('Shop', 'Retail', 'member@newbiz.example')$$)
    and test.denied($$select public.purge_abandoned_signups()$$),
    'a signed-in user cannot sign up businesses or run the clean-up'
);
reset role;

set local role anon;
select test.expect(
    test.denied($$select public.sign_up_business('Shop', 'Retail', 'anon@newbiz.example')$$)
    and test.denied($$select public.purge_abandoned_signups()$$),
    'a visitor cannot call either function directly'
);
reset role;
rollback;

-- The clean-up of sign-ups nobody claimed.
begin;
set local role service_role;
select public.sign_up_business('Claimed Later', 'Retail', 'claimed@newbiz.example');
select public.sign_up_business('Never Claimed', 'Retail', 'never@newbiz.example');
select public.sign_up_business('Has A Lead', 'Retail', 'lead@newbiz.example');
select public.sign_up_business('Still Fresh', 'Retail', 'fresh@newbiz.example');
reset role;

-- Three are old; their invitations ran out.
update public.businesses
set created_at = now() - interval '8 days'
where slug in ('claimed-later', 'never-claimed', 'has-a-lead');
update public.business_invitations
set expires_at = now() - interval '1 day'
where business_id in (
    select id from public.businesses
    where slug in ('claimed-later', 'never-claimed', 'has-a-lead')
);
-- One was claimed anyway (an owner joined by hand).
insert into public.business_members (business_id, user_id, role)
select id, 'cccccccc-0000-4000-8000-000000000001', 'owner'
from public.businesses where slug = 'claimed-later';
-- One got a lead through its public address.
insert into public.leads (business_id, name, email, interest, consent)
select id, 'A Customer', 'customer@example.com', 'A quote', true
from public.businesses where slug = 'has-a-lead';

set local role service_role;
select test.expect(
    public.purge_abandoned_signups() = 1,
    'the clean-up deletes exactly one unclaimed sign-up'
);
select test.expect(
    (select array_agg(slug order by slug)
     from public.businesses where created_via = 'signup')
    = array['claimed-later', 'has-a-lead', 'still-fresh'],
    'the claimed one, the one with a lead and the fresh one are kept'
);
select test.expect(
    (select count(*) = 2 from public.businesses where created_via = 'manual'),
    'businesses set up by hand are never touched'
);
reset role;
rollback;


\echo ALL DATABASE SECURITY CHECKS PASSED
