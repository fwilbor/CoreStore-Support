-- =========================================
-- CORESTORE SUPPORT
-- Migration 010: Website Widget (v0.7 step 4)
-- =========================================
--
-- How a business's assistant looks when it is
-- embedded in the business's own website.
--
-- The websites allowed to embed it are in
-- businesses.allowed_origins (migration 007).

alter table public.businesses

    -- Colour of the launcher button and the widget's
    -- header, as #rrggbb. Null = CoreStore blue.
    add column widget_accent_color text
        check (widget_accent_color ~ '^#[0-9a-fA-F]{6}$'),

    -- First message shown when the widget opens.
    -- Null = a standard welcome.
    add column widget_greeting text
        check (char_length(widget_greeting) between 1 and 300);

-- Owners and administrators may change these (the
-- update policy is in migration 005).
grant update (widget_accent_color, widget_greeting)
on public.businesses
to authenticated, service_role;
