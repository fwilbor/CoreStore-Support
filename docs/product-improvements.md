# CoreStore Support — Product Improvement Backlog

## Purpose

Preserve the findings from the CoreStore Support v0.6.0 MVE evaluation and identify opportunities to increase product differentiation, usability and commercial value.

## Current Assessment

- Technical acceptance: 20/20.
- Automated regression: 30/30.
- Overall internal experience: 44/70.
- Commercial value: 2/10.

The application has a functional technical foundation, but its current commercial value proposition requires further validation and differentiation.

## Proposed Product Positioning

CoreStore Support helps businesses transform customer inquiries into qualified, actionable business opportunities through artificial intelligence and automated customer engagement workflows.

This positioning is a hypothesis requiring customer validation.

## Proposed Improvement Backlog

| ID | Enhancement | Proposed Priority |
|---|---|---|
| IMP-001 | Intelligent customer intent detection | High |
| IMP-002 | Structured lead qualification | High |
| IMP-003 | Business owner notifications | High |
| IMP-004 | Personalized follow-up drafting and approved delivery | High |
| IMP-005 | Website-embeddable customer assistant | High |
| IMP-006 | Premium customer and administrator experience | High |
| IMP-007 | Customer conversation history | Medium |
| IMP-008 | Improved business onboarding | Medium |
| IMP-009 | Lead conversion and performance analytics | Medium |
| IMP-010 | CRM integrations | Medium |
| IMP-011 | Duplicate submission prevention | High |
| IMP-012 | Production authentication and access controls | Critical before deployment |
| IMP-013 | Verified tenant isolation | Critical before deployment |
| IMP-014 | Privacy, retention and abuse prevention | Critical before deployment |
| IMP-015 | One-click human hand-off with chat transcript attached | High |
| IMP-016 | Multi-turn conversation context and improved knowledge retrieval | High |
| IMP-017 | Unanswered-question reporting (knowledge gaps) | Medium |
| IMP-018 | Self-service business profile and knowledge base editing | Medium |

### Added Enhancement Notes

- **IMP-015:** When the assistant sets `requires_human`, customers can request help in one step. The chat transcript is attached to the support ticket, so customers don't have to repeat themselves and staff have full context.
- **IMP-016:** The assistant currently receives only the latest question, so follow-up questions lose context. Retrieval matches exact words in `keywords` and `title` only, and ignores document `content`.
- **IMP-017:** Record questions that matched no knowledge documents. Show them to owners as a list of gaps to fill in the knowledge base. Related to IMP-009.
- **IMP-018:** Move the business profile and knowledge base from JSON files into the database, and add an editor to the administrator workspace. Related to IMP-008 and IMP-013.

Priorities are provisional and should be reviewed using customer discovery and engineering effort estimates.

## Proposed Success Criteria

### Internal Experience

- Overall experience: at least 56/70.
- Professional appearance: at least 8/10.
- AI usefulness: at least 8/10.
- Commercial value: at least 7/10.

These are proposed internal targets, not customer-validated outcomes.

### Engineering

- Preserve existing verified business workflows.
- Maintain passing regression tests.
- Add feature-specific tests for new functionality.
- Avoid exposing sensitive customer information.
- Preserve explicit customer consent.
- Establish production security before public use.

### Business Validation

Conduct discovery sessions with prospective businesses.

Determine:

- How they currently handle customer inquiries.
- What opportunities they lose.
- Which systems they already use.
- How much time they spend on repetitive customer engagement.
- Which improvements would justify paying for a new service.

Measure actual business outcomes through an appropriately secured and consented pilot.

## Current Product Decision

Preserve v0.6.0 as the development foundation.

Investigate commercial differentiation before committing to a broad public deployment.

No additional functionality should be represented as implemented until it has been developed and validated.