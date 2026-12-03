-- =========================================
-- CORESTORE SUPPORT: database security tests
-- Run just before migration 012.
-- =========================================
--
-- Knowledge gaps as they were before grouping:
-- the same question recorded several times.
-- after_012.sql checks how the migration folded
-- them together, then removes them.

insert into public.knowledge_gaps (business_id, question, category, status, created_at) values
    ('11111111-1111-4111-8111-111111111111', 'Do you offer gift cards?', 'other', 'open', '2026-11-01T10:00:00Z'),
    ('11111111-1111-4111-8111-111111111111', 'do you offer GIFT cards', 'other', 'open', '2026-11-05T10:00:00Z'),
    ('11111111-1111-4111-8111-111111111111', '  Do you offer   gift cards?! ', 'other', 'open', '2026-11-09T10:00:00Z'),
    ('11111111-1111-4111-8111-111111111111', 'Do you offer gift cards?', 'other', 'dismissed', '2026-10-01T10:00:00Z'),
    ('11111111-1111-4111-8111-111111111111', 'Do you deliver?', 'other', 'open', '2026-11-02T10:00:00Z');
