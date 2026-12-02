# CoreStore Support — Changelog

All notable development milestones for CoreStore Support are documented in this file.

## [Unreleased]

### Added

- IMP-015: One-click human hand-off from escalated AI answers, with an optional chat transcript attached to the support ticket and shown in the Business Operations Center. Requires migration `002_ticket_transcripts.sql`.
- IMP-016: Multi-turn conversation context. The latest 10 turns are sent with each question so follow-up questions are understood. The assistant does not treat earlier turns as verified facts.
- IMP-016: Improved knowledge retrieval. It now searches document content as well as keywords and titles, matches related word forms (price/prices/pricing), ignores common words, gives less weight to terms found in every document, and uses recent customer messages to resolve follow-ups.

- IMP-017: Knowledge gap reporting.
  - The assistant flags questions asking for business information it doesn't have (`knowledge_gap` in chat responses).
  - Flagged questions are recorded in the background after the response is sent. Email addresses and long numbers are redacted first.
  - The Business Operations Center has a new Knowledge Gaps tab, with the most-asked open questions at the top and statuses Open, Added to knowledge base and Dismissed. The overview shows an open-gap count.
  - Requires migration `003_knowledge_gaps.sql`.

### Proposed

- Commercial differentiation and customer experience enhancements.
- Intelligent lead qualification.
- Automated customer follow-up.
- Business owner notifications.
- Production authentication and role-based access.
- Verified tenant isolation.
- Rate limiting and abuse prevention.
- Controlled cloud deployment.
- Real-world customer validation.

## [0.6.0] — Business Automation

### Added

- Supabase and PostgreSQL database integration.
- Business-specific record ownership.
- Persistent customer lead creation.
- Persistent support ticket creation.
- Consent-based customer submissions.
- Modular business service architecture.
- Protected administrator API endpoints.
- Business Operations Center.
- Customer lead lifecycle management.
- Support ticket lifecycle management.
- Derived business metrics.
- Lead pipeline visualization.
- Administrator refresh and sign-out workflows.
- Responsive administrator styling.
- 19 automated business API tests.
- 20 final MVE acceptance scenarios.

### Verified

- 30 combined automated regression tests passed.
- 20 manual MVE acceptance scenarios passed.
- Frontend lint and production build passed.
- Customer records survived application restarts.
- Controlled backend outage recovery succeeded.

### Known Limitations

- Shared development administrator token.
- Single active business configuration.
- Limited record retrieval and historical analytics.
- No automated customer or business owner notifications.
- No verified commercial adoption or customer ROI.
- Internal commercial value assessment requires improvement.

## [0.5.0] — Branded Customer Experience

- React customer application.
- CoreStore AI branding.
- Responsive layout.
- Light and dark themes.
- AI conversation interface.
- Business information display.
- Knowledge source references.
- Escalation indicators.

## [0.4.0] — REST API Platform

- FastAPI backend.
- Health endpoint.
- Public business profile endpoint.
- AI conversation endpoint.
- Request validation.
- Swagger API documentation.
- 11 automated API tests.

## [0.3.0] — Business Knowledge Engineering

- Structured business knowledge base.
- Keyword-based knowledge retrieval.
- Pydantic Structured Outputs.
- Knowledge source validation.
- Configuration mismatch protection.

## [0.2.0] — Reusable AI Engine

- Configurable business profiles.
- Reusable assistant instructions.
- Cross-industry portability.
- Responsible response and escalation rules.

## [0.1.0] — Initial AI Assistant

- Python development environment.
- OpenAI API connectivity.
- Initial command-line AI assistant.