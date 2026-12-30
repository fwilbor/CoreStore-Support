-- =========================================
-- CORESTORE SUPPORT: refresh the default business
-- =========================================
--
-- A one-off for the SQL Editor, not a migration.
-- Migration 005 seeded the deployment's default
-- business ("CoreStore AI") with placeholder text
-- about planned products. This replaces that with
-- the same profile and eight articles now shipped in
-- backend/business_config.json and
-- backend/knowledge_base.json, so the assistant on
-- the front page answers about the product as it is.
--
-- Safe to run more than once. Articles are updated
-- in place (the version history keeps the old text).
-- Business hours are left as they are, and websites
-- and alert recipients are not touched: set those in
-- the dashboard.
--
-- Generated from the two JSON files; regenerate
-- rather than edit if they change.

begin;

update public.businesses
set
    industry = 'AI customer assistants for small businesses',
    description = 'CoreStore AI puts an AI assistant on a small business''s website. It answers visitors'' questions from information the business approves, captures leads and callback requests with the visitor''s permission, and hands anything else to a person.',
    products_and_services = array['AI assistant for your website, day and night', 'Lead and callback capture with the visitor''s consent', 'Hand-off to a person, with the conversation attached', 'Email alerts and follow-up tasks for every lead', 'Owner dashboard with leads, requests and unanswered questions', 'Assisted set-up: profile, first articles and the install done with you']::text[],
    website = 'https://www.corestoreai.com',
    pricing_policy = 'Pilot pricing is shown at www.corestoreai.com and confirmed with each business before anything is charged. Do not quote other figures.',
    tone = 'Professional, friendly, knowledgeable and concise',
    escalation_policy = 'Refer questions requiring confirmation to a human business representative.',
    business_hours = case
        when business_hours = 'Not specified' then ''
        else business_hours
    end,
    updated_at = now()
where id = '11111111-1111-4111-8111-111111111111';


-- Articles: update by reference, insert any that
-- are missing, and publish them.

with refreshed (ref, category, title, keywords, content) as (
    values
    ('KB001', 'services', 'What CoreStore AI does',
     array['assistant', 'chat', 'chatbot', 'support', 'customer', 'website', 'what', 'product']::text[],
     'CoreStore AI is an AI assistant for a small business''s website. It answers visitors'' questions around the clock using only the information the business approves: services, prices, hours and policies published as articles. When a visitor wants a quote or a callback it collects their details with their permission and emails the business. When it doesn''t know an answer it says so and offers to put the visitor in touch with a person.'),
    ('KB002', 'services', 'Leads, callbacks and hand-off to a person',
     array['lead', 'leads', 'callback', 'quote', 'consultation', 'human', 'person', 'ticket', 'follow-up']::text[],
     'When a visitor asks for a quote, a consultation or a callback, the assistant asks only for what is missing, shows a summary and asks the visitor''s permission before sending it to the business. The business is emailed and a follow-up task with a due time is created. Anyone can ask for a person at any time: the request reaches the business as a support ticket, with the conversation attached if the visitor chooses. The assistant never books appointments or takes payments itself.'),
    ('KB003', 'onboarding', 'Installing it on a website',
     array['install', 'installation', 'embed', 'code', 'wordpress', 'wix', 'squarespace', 'shopify', 'godaddy', 'webflow', 'website builder']::text[],
     'Installation is one line of code pasted into the website builder''s custom-code or footer setting. The dashboard gives step-by-step instructions for WordPress, Wix, Squarespace, Shopify, GoDaddy Website Builder, Webflow and other sites, and shows when the chat button has been seen on the site. The assistant appears only on websites the business lists.'),
    ('KB004', 'onboarding', 'Getting started',
     array['start', 'sign up', 'signup', 'account', 'setup', 'set up', 'onboarding', 'checklist', 'how long']::text[],
     'A business creates its account at www.corestoreai.com/signup with its name, industry and an email address, and receives a link to choose a password. A guided checklist in the dashboard then walks through the business profile, hours, the first three knowledge articles, trying the assistant, and the install. Most owners finish in under an hour. The Assisted plan includes a set-up session where CoreStore does this with the owner.'),
    ('KB005', 'services', 'The owner dashboard',
     array['dashboard', 'alerts', 'email', 'notification', 'team', 'roles', 'knowledge', 'articles', 'unanswered', 'gaps']::text[],
     'The dashboard lists every lead and support request with its status, the follow-up tasks due, and the questions the assistant could not answer so the business can add the missing article. Owners choose who is emailed about new leads, invite team members with owner, administrator or agent roles, and write, publish and review knowledge articles. Each business sees only its own information.'),
    ('KB006', 'pricing', 'Pricing',
     array['price', 'pricing', 'cost', 'plan', 'plans', 'subscription', 'fee', 'setup fee', 'charge', 'free']::text[],
     'CoreStore AI is in a commercial pilot. The current pilot prices are published at www.corestoreai.com: a Starter plan where the owner sets up the assistant with the guided checklist, and an Assisted plan where CoreStore sets it up with the owner. Each has a monthly fee plus a one-time setup fee. Nothing is charged at sign-up; the pilot plan is agreed with each business before billing starts. AI usage is included within a daily allowance that covers normal use for a small business. Exact figures should be confirmed by a CoreStore representative.'),
    ('KB007', 'privacy', 'Privacy and customer data',
     array['privacy', 'data', 'consent', 'permission', 'delete', 'deletion', 'retention', 'secure', 'security', 'gdpr']::text[],
     'Visitors are told what is collected and the assistant asks their permission before taking any contact details. Marketing consent is separate and off by default. Each business''s information is kept apart from every other business''s. Businesses set how long records are kept, and a visitor can ask for their details to be deleted from the chat page. The full privacy notice is at www.corestoreai.com/privacy.'),
    ('KB008', 'privacy', 'What the assistant will not do',
     array['password', 'card', 'payment', 'confidential', 'make up', 'invent', 'accurate', 'hallucinate', 'limits']::text[],
     'The assistant never asks for passwords, payment card numbers or other confidential personal information. It does not invent prices, availability or promises: if the answer is not in the business''s published information it says it doesn''t know and offers to pass the question to a person. It does not offer voice or telephone answering, marketing content, or CRM integrations; these are not part of the current product.')
)
, updated as (
    update public.knowledge_documents k
    set category = r.category,
        title = r.title,
        keywords = r.keywords,
        content = r.content,
        status = 'published',
        updated_at = now()
    from refreshed r
    where k.business_id = '11111111-1111-4111-8111-111111111111'
      and k.ref = r.ref
    returning k.ref
)
insert into public.knowledge_documents (
    business_id, ref, category, title, keywords, content, status
)
select '11111111-1111-4111-8111-111111111111', r.ref, r.category, r.title, r.keywords, r.content, 'published'
from refreshed r
where exists (select 1 from public.businesses where id = '11111111-1111-4111-8111-111111111111')
  and not exists (select 1 from updated u where u.ref = r.ref);

-- Anything else the old seed left behind that is
-- not one of the eight is archived, not deleted.
update public.knowledge_documents
set status = 'archived', updated_at = now()
where business_id = '11111111-1111-4111-8111-111111111111'
  and status <> 'archived'
  and ref not in ('KB001', 'KB002', 'KB003', 'KB004', 'KB005', 'KB006', 'KB007', 'KB008');

commit;

-- What the assistant now answers from:
select ref, status, title
from public.knowledge_documents
where business_id = '11111111-1111-4111-8111-111111111111'
order by ref;
