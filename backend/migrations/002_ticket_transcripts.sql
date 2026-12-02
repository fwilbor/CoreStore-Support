-- =========================================
-- CORESTORE SUPPORT
-- Migration 002: Ticket Chat Transcripts (IMP-015)
-- =========================================

-- Stores the chat conversation a customer chose
-- to share when requesting human assistance.
-- Format: [{"role": "customer" | "assistant", "text": "..."}]
-- Validation (roles, lengths, max 20 messages)
-- happens in the API before insert.

alter table public.support_tickets
add column transcript jsonb not null default '[]'::jsonb
    check (jsonb_typeof(transcript) = 'array');
