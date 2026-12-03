-- =========================================
-- CORESTORE SUPPORT: database security tests
-- Run just after migration 012.
-- =========================================
-- Checks that the gaps from before_012.sql were
-- grouped without losing their count or dates,
-- then removes them.

do $$
declare
    gap record;
    remaining integer;
begin

    select count(*) into remaining
    from public.knowledge_gaps
    where question ilike '%gift cards%' and status = 'open';

    if remaining <> 1 then
        raise exception 'FAILED: % open gift card gaps after grouping, expected 1', remaining;
    end if;

    select * into gap
    from public.knowledge_gaps
    where question ilike '%gift cards%' and status = 'open';

    if gap.occurrence_count <> 3
       or gap.created_at <> '2026-11-01T10:00:00Z'
       or gap.last_seen_at <> '2026-11-09T10:00:00Z' then
        raise exception 'FAILED: grouped gap lost its count or dates';
    end if;

    select count(*) into remaining
    from public.knowledge_gaps
    where question ilike '%gift cards%' and status = 'dismissed';

    if remaining <> 1 then
        raise exception 'FAILED: a dismissed gap was folded into an open one';
    end if;

    select * into gap
    from public.knowledge_gaps
    where question = 'Do you deliver?';

    if gap.occurrence_count <> 1 or gap.last_seen_at <> gap.created_at then
        raise exception 'FAILED: a gap asked once was changed';
    end if;

    delete from public.knowledge_gaps
    where question ilike '%gift cards%' or question = 'Do you deliver?';

    raise notice 'ok: existing knowledge gaps are grouped by question';

end;
$$;
