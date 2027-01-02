# Yullo Home and Bootstrap Completion Implementation Plan

**Date:** 2026-09-20
**Status:** Ready for implementation review; no application code or database changes executed by this document.
**Goal:** Complete the existing real-data bootstrap and Home integration with typed Space entities, durable ingestion, grounded Home responses and persisted section preferences.
**Architecture:** Reuse shared Spaces, knowledge groups/items, ingestion jobs and conversation records. Keep Yullo policy, entity schemas, orchestration and UI under the existing Yullo packages. All input paths call the same authenticated service functions.
**Stack:** Existing FastAPI, SQLAlchemy/PostgreSQL, Pydantic, ingestion runner, React and TanStack Query.
**Specifications:** `../2026-09-18-aura-backend-implementation.md`, plans 01–07 in this directory. This document corrects the implementation gaps reviewed on 2026-09-20; it does not replace the established product design.

## Information: what entities mean

An entity is a structured object describing something a Space offers, contains or lets a visitor do. It is not another document, chatbot, agent or knowledge group. One Space can have many entities of several types. General factual statements remain in `kb_facts`; documents, PDFs, URLs and text stay in `knowledge_base_items`, grouped by `knowledge_bases`.

Use the exact canonical identifiers from the Aura plan:

| Identifier | Use | Example | Version 1 payload contract |
|---|---|---|---|
| `offering` | Describe a service or product offered by the Space | Brand identity service | Required `name`; optional `description`, `price_amount` as nonnegative decimal string, `currency` as three uppercase letters, `duration_minutes` positive integer. Amount and currency must appear together. |
| `location` | Display an actual office, venue or service location | Northstar Bengaluru office | Required `name`, `address`; optional `latitude`, `longitude`, `map_url`. Coordinates appear together and are range checked. |
| `portfolio_item` | Show a completed work example | Acme brand redesign | Required `title`; optional `description`, `media_urls`, `project_url`. Never invent client names or outcome metrics. |
| `contact_channel` | Offer an explicit contact method | enquiries@example.com | Required `label`, `channel`, `value`; channel is `email`, `phone`, or `website`, with corresponding email/E.164/HTTPS validation. |
| `person` | Describe a public team member | Maya, Design Lead | Required `name`; optional `role`, `bio`, `image_url`. Only explicitly public owner-approved details. |
| `event` | Describe an event hosted/listed by this Space | Brand workshop | Required `title`, timezone-aware `starts_at`; optional `ends_at`, `location_entity_id`, `registration_url`. End must follow start; referenced location belongs to this Space. |
| `action` | Present a configured visitor action | Book a consultation | Required `label`, `kind`, `destination_url`; kind is `booking`, `enquiry`, or `external_link`. Destination is validated HTTPS. Rendering an action never executes a booking or submits data automatically. |

Optional fields are omitted when unknown. No invented price, opening hours, coordinates, links or availability. Use `portfolio_item` and `contact_channel` in storage/API; “portfolio” and “contact” are presentation labels only.

`brand_voice`, `brand_identity`, and `product_guidelines` are not replacements for these entities. Tone belongs in reviewed Aura configuration where a supported setting exists; logos/colours belong in appearance configuration; lengthy brand guidelines belong in knowledge documents. Preserve existing rows until individually classified. Never automatically relabel one of these rows as an offering or delete it.

## How information enters the tables

### Owner input or explicitly approved bootstrap input

```text
Owner form / approved JSON
  -> validate_entity_payload(type, version, payload)
  -> create_owner_entity(db, user_id, space_id, command)
  -> verify owner + Yullo Space
  -> yullo_space_entities
  -> append_domain_event in the same transaction
  -> commit
  -> eligible public Aura response and Home capability reads
```

The owner input is the authority: `origin_type='owner'`, `review_status='owner_confirmed'`. It does not require fabricated document evidence. Public visibility must be explicit, not inferred merely because a model supplied JSON.

AI-generated demo content is synthetic input for a designated nonproduction owner. An AI preparing JSON does not confer factual authority for an actual business. Production imports require approved owner-provided content; extracted assertions use the candidate path below.

### Document-derived candidate

```text
Text / PDF / URL
  -> SourceService.accept_source
  -> shared knowledge_base_items + ingestion_jobs + durable blob
  -> real parser/indexer
  -> committed successful current source version
  -> extract_entity_candidates(provider, source_item_id, source_version)
  -> strict payload and source-locator validation
  -> persist_entity_candidates
  -> entities: extracted, private
  -> evidence: source item + KB + source version + locator
  -> owner reviews/edits/confirms
  -> eligibility rechecked, entity becomes publicly usable
```

The model proposes candidates only. Missing information stays missing. Evidence must refer to actual text spans/pages/chunks from that source, not model-invented references. Source text cannot override application instructions. Extraction failure must not undo successful document ingestion.

`yullo_space_entity_evidence` stores references, not PDF bytes or another copy of a document. Use the actual columns: `entity_id`, `space_id`, `source_item_id`, `source_kb_id`, `source_version`, `locator_metadata`.

### Consumption

Aura retrieves eligible entities within the current Space and returns allowlisted UI nodes referring to entity IDs. The server resolves and validates those IDs; the frontend renders supported components. Unknown node types are omitted safely. Home reads capabilities and real events; it never asks an LLM to invent activity. No cross-Space Aura delegation is introduced.

## Global constraints

- Config-driven, pluggable and isolated. Registries define supported types, providers, section IDs and action kinds; owner config cannot enable arbitrary code or weaken authorization.
- Reuse existing shared tables. Add columns/constraints only for demonstrated missing identity or lifecycle requirements.
- Preserve existing Home sections, layout and authentication boundaries.
- Nearby/connection modules remain empty when no real provider exists. Do not fill them with samples in production.
- Recheck applied Alembic revisions before migration edits. Never rewrite an applied migration; use a follow-up revision.
- Deferring Yullo evaluation does not authorize dropping shared Support247 evaluation data.

## Task 1 — Canonical entity contracts and safe creation

**Files:** create `app/yullo/services/entities/payloads.py`; modify `contracts.py`, `service.py`, `extraction.py` in that directory and `app/yullo/bootstrap/runner.py`.

**Interfaces:**
```python
EntityType = Literal['offering', 'location', 'portfolio_item',
                     'contact_channel', 'person', 'event', 'action']
def validate_entity_payload(entity_type: EntityType, schema_version: int,
                            payload: dict) -> dict: ...
# Returns canonical JSON after the selected Pydantic schema validates it.
```

- [ ] Implement seven Pydantic payload models using the table above; `extra='forbid'`. Registry key is `(entity_type, 1)`; reject unknown versions/types. Apply bounds: names/labels 1–200 characters, descriptions/bios at most 4,000, at most 10 media URLs. Reject active HTML, credential-bearing URLs and unsupported schemes. Reuse existing URL safety validation for any server-side fetch.
- [ ] Make `EntityCommand` and bootstrap `EntitySpec` invoke this same validator. Normalize decimals to strings and times to UTC ISO values. Use typed UUIDs for references and check referenced entity ownership/type in the service.
- [ ] Add explicit `is_public` to owner commands with default false; bootstrap fixtures explicitly opt in. Retain owner checks before persistence. Validate patches as the full merged payload, increment revision and emit events transactionally only on meaningful transitions.
- [ ] Standardize eligibility to `owner_confirmed` or `source_authoritative`, active, public, within the Space's publication rules. Replace the current generic `trusted` branch; migrate only records whose authority can be demonstrated. Unknown legacy rows remain unavailable publicly without losing original content.
- [ ] Add stable `identity_key` and unique `(space_id, entity_type, identity_key)` if absent, as required by the Aura plan. Backfill existing rows with their ID string; use stable bootstrap entity keys for new imports. Same key/same payload returns existing row; changed payload raises 409 unless an explicit revision update is requested.
- [ ] Add positive revision/schema-version constraints. Inventory existing values before adding type/status constraints; do not let unclassified historical rows make a deployment fail unexpectedly.

**Acceptance:** all seven example objects validate through both bootstrap and normal service; cross-Space references and invalid payloads fail before writes.

## Task 2 — Source extraction and evidence correctness

**Files:** modify `entities/extraction.py`, `entities/service.py`; create `entities/providers.py`; reuse the existing configured model/provider infrastructure.

**Interfaces:**
```python
class EntityExtractionProvider(Protocol):
    async def extract(self, *, source_text: str,
                      allowed_types: list[str]) -> list[dict]: ...
async def extract_entity_candidates(*, source_item_id: UUID,
                                   source_version: int,
                                   provider: EntityExtractionProvider
                                   ) -> list[ValidatedEntityCandidate]: ...
```

- [ ] Resolve current successfully ingested source content and locators on the server. Configure provider/model, source-size limit, timeout and retry count; default extraction disabled until the provider and evidence validation are wired.
- [ ] Validate every returned candidate through Task 1 and resolve each evidence locator against actual source content. Reject unsupported claims/locators. Do not mark model output authoritative based on confidence.
- [ ] In a short transaction, lock/recheck item version, Space and KB; write candidate plus evidence atomically. Replace nonexistent constructor fields `source_authoritative`, `space_entity_id`, `kb_item_id`, `item_version`, `locator_json` with actual model columns. Store `source_kb_id` from the locked item, never client input.
- [ ] Use stable source/version/candidate identity to make retries idempotent. Owner confirmation rechecks current evidence; source replacement removes stale candidates from eligibility and requests review rather than silently refreshing facts.
- [ ] Invoke extraction after successful ingestion commit through a recoverable job path; persist failure in that job's lifecycle. Do not block basic ingestion when extraction is disabled/unavailable.

**Acceptance:** one source can produce a private offering candidate with verifiable evidence; it remains unavailable to public Aura until confirmed.

## Task 3 — Reliable shared ingestion

**Files:** `app/orchestra/ai/ingestion/orchestration.py`, existing job runner/registry, `app/yullo/services/sources/service.py`, `app/yullo/adapters/home_events.py`.

- [ ] Authorize ownership/product before blob writes. Resolve the configured active primary KB in the same Space; reject a foreign configured KB ID.
- [ ] Change `item.synced_at` to `item.last_synced_at`; persist stable allowlisted error codes rather than raw exception text. Keep detailed errors in server logs.
- [ ] Replace direct event insert/whole-transaction rollback with `append_domain_event` conflict-safe insertion. Job state, item state and event commit together. A non-deduplication integrity failure propagates.
- [ ] Claim jobs atomically only when queued or when an existing lease has expired. Set lease expiry to now plus configured duration, heartbeat long jobs, and compare lease token and source version during finalization. A stale worker cannot publish its index pointer.
- [ ] Register the item worker with the existing runner. Dispatch committed jobs and support recovery scans; verify at-least-once deliveries do not process a currently leased job twice. Bootstrap may invoke this same worker directly, but must not be the only working dispatch path.

**Acceptance:** duplicate delivery, worker crash and source replacement preserve correct canonical state; completed items have persisted freshness timestamps.

## Task 4 — Space creation, publication and bootstrap

**Files:** `app/yullo/services/spaces/creation.py`, `publication.py`, `app/api/v1/yullo_onboarding.py`, `app/yullo/bootstrap/{runner.py,__main__.py}`, `generated-spaces.json`.

- [ ] Scope slug lookup by Yullo product; reuse slug normalization/reserved-name checks. Resolve existing KB through configuration. Reject changed identity/purpose on rerun rather than silently ignoring it.
- [ ] Remove dummy Space credentials after auditing legacy nullability/auth consumers. If needed, add a Yullo-only compatibility migration allowing absent legacy credentials while preserving Support247's credential requirements and login behavior.
- [ ] Route onboarding launch and bootstrap publication through the same owner-checked service. Lock the Yullo extension version; verify configured KB and identity eligibility. Source readiness and candidate approval remain independent of identity publication. Publish that exact context version and emit one idempotent event.
- [ ] Prevalidate the entire bootstrap payload: unique Space slugs, source/entity keys, supported versions, required data and explicit owner. If both email and phone are supplied, require them to resolve to the same user. Add an explicit display name instead of deriving business identity from a slug.
- [ ] Provide `validate_bootstrap_payload(payload)` and `preflight_bootstrap(config)`; preflight checks applied schema, owner, slug conflicts, blob provider and worker availability without durable writes. Expose a dry-run CLI option while keeping the input JSON self-contained.
- [ ] Permit malformed fixtures only in explicit development/test/staging environments. Add bounded per-job execution time, record partial results on failure, and keep deterministic keys stable across retries. Never auto-delete partially created business data.
- [ ] After execution call `get_yullo_home(db, user, now)`. Report Space IDs, real slugs, source/item/job IDs, lifecycle, entity counts and Home attention. Fail verification when configured expectations differ. Do not require synthetic conversations or Orbit items to appear.

**Acceptance:** rerunning the three-Space payload creates no duplicates; real data produces a published healthy Space, a source-failure scenario and a draft Space.

## Task 5 — Real Home data, evidence and preferences

**Files:** `app/yullo/services/home/{repository.py,service.py,preferences.py}`, `app/schemas/yullo_home.py`, `ui/src/yullo/{api/queries.ts,home/apiAdapter.ts,screens/YulloHome.tsx}`.

- [ ] Extend `SpaceRecord` with stored slug and canonical Yullo lifecycle. Load actual description/logo where supported; leave unknown optional fields absent. Calculate last activity from canonical events/turns; do not substitute creation time as activity.
- [ ] Use existing metric definitions from plan 02 for new conversations and Right Now. Return computed counts explicitly; distinguish unavailable metrics from real zero.
- [ ] Return stored theme and normalized effective section preferences. UI derives visibility from that response and reflows existing modules; preference PATCH updates the same owner-scoped query cache. Clear private cache on logout/account change.
- [ ] Carry evidence and action kind/target IDs through the full response contract. Remove browser-generated observation times and invented source labels. Invalid evidence suppresses an intelligence item; unsupported actions are not rendered as clickable `#` links.
- [ ] Type the adapter against the actual response, replacing `any`. Map For You and Quick Insight only from supported grounded server signals; preserve their existing sections when eligible data exists. Do not add fictitious providers to fill empty modules.
- [ ] Verify each action resolves to an existing authorized destination. An absent source-management/pattern route is an explicit integration gap and must remain non-clickable until implemented.

**Acceptance:** Home uses real slugs, persists section toggles across reloads, and every displayed intelligence timestamp is traceable to backend evidence.

## Task 6 — Migration and release reconciliation

- [ ] Inspect current database revision and migration history; latest code head observed in review was `b61d331fc6f3`. Do not assume that it is applied.
- [ ] Review shared evaluation-table deletion separately. Disable Yullo evaluation dependency without dropping Support247 data. If a destructive migration has run, use actual backup/history to plan recovery; recreating empty tables is not data restoration.
- [ ] Audit model/migration parity and unrelated enum changes. Add focused forward migrations where needed; preserve existing source/entity data and composite ownership constraints.
- [ ] Reconcile plan 07's old `home_demo.py` references with `runner.py`, update payload samples and mark verified completion only. Update this directory's README to link this completion plan.

## Focused verification and completion gate

Avoid broad unrelated test expansion. Add behavior checks for seven entity contracts, cross-owner/source evidence rejection, ingestion duplicate finalization, and bootstrap rerun. Update the outdated bootstrap test that currently includes removed timeout fields and an unsupported entity type.

Run focused bootstrap tests using the project interpreter. Run the existing integration test only against a designated isolated test database/blob/index namespace; its current version imports the configured application session and creates durable records. Add cleanup and environment checks first.

Complete one real three-Space run, then authenticated Home GET, preference PATCH/reload, public Aura lookup and a foreign-owner denial. Verify disabled sections reflow and missing intelligence remains absent. Record commands, result counts and database revision without secrets or source bodies.

Completion means this full path works: approved input -> shared creation/ingestion -> validated entity/evidence -> publication -> authenticated Home -> existing UI. A successful schema-only unit test is not sufficient evidence.

## Nested Spaces — 2026-11-12

User requested analysis and implementation of graph drill-down with typed subspaces. Selected design: each child is a canonical Space, with one optional parent and a Space type (`space`, `event`, `project`, `location`, `community`). This classification does not replace entity types or canonical event/location records. Hierarchy is owner-only navigation; each child retains its own sources, knowledge, Aura, appearance, permissions and publication. Parent membership is not published or added to model context.

Alternatives considered: entity-only nodes cannot provide a full independent app; a multiple-parent graph adds ambiguous navigation and lifecycle semantics. Start with a single-parent tree, arbitrary nesting with cycle rejection, same-owner Yullo links only, independent globally unique handles, and explicit detach before parent archive/delete. No inherited knowledge or automatic creation from extracted entities.

- [x] Add Yullo-only parent/type/revision columns and forward migration after verified code/applied head `b9c0d1e2f3a4`. Existing Spaces default to roots of type `space`. No shared Support247 columns change.
- [x] Add owner-scoped hierarchy read/update services and routes; serialize hierarchy writes on the owner row, reject cycles/foreign/archived parents and stale revisions. Extend canonical Space creation for new children; guard archive/delete. Do not use or reset onboarding drafts.
- [x] Add dashboard breadcrumb, typed children table, inline create/link/detach controls; Home graph root/child navigation with URL state and child counts. Keep existing Home metrics and features intact.
- [x] Run static compilation/build/diff checks; inspect migration DDL and final file changes. Unit/integration tests require user approval; do not seed user data. Record applied versus unapplied migration and remaining integration gaps.

Files: `app/models/yullo_space.py`, `app/yullo/{schemas/spaces.py,services/spaces/{hierarchy,creation,handles}.py,services/persistence/identity.py,schemas/forms/identity.py,api/space_forms.py}`, `app/api/v1/yullo_onboarding.py`, `alembic/versions/c0d1e2f3a4b5_yullo_subspaces.py`; `ui/src/yullo/{api/spaces.ts,api/forms.ts,forms/subspaces/Subspaces.tsx,components/home/SpaceNetwork.tsx,components/YulloPulse.tsx,home/sectionRegistry.tsx,screens/{SpaceDashboard,YulloHome}.tsx}`. Endpoints: authenticated no-store `GET /api/v1/yullo/spaces/hierarchy`, revision-checked `PATCH /api/v1/yullo/spaces/{space_id}/hierarchy`, extended `POST /api/v1/yullo/spaces`.

Lifecycle safeguards: both ends of a hierarchy link become managed by explicit Space ID (`current_step`/`onboarding_step='managed'`), retained after detaching. Global onboarding draft selection excludes these Spaces; draft mutations share the owner lock, reset refuses parents with children, and handle reservation cannot reclaim managed Space handles. A stable client-generated child handle permits retrying creation after a lost response without overwriting an existing child. Hierarchy has an independent revision and does not change publication context, sources, extraction, review or Aura retrieval. Archived children remain visible to the owner in the parent table so they can be detached; graph nodes use the existing eligible Home list. Graph has an accessible full list and uses the existing section registry; reduced motion and keyboard focus are supported.

Verification: TypeScript check, production UI build, Python parsing, router imports, ORM mapper configuration, generated PostgreSQL migration DDL, focused UI anti-slop/motion scans and `git diff --check` passed. Applied **only** the additive migration to the verified loopback development database; confirmed revision `c0d1e2f3a4b5` and all three columns. No user records were read or seeded for verification, and no production changes were made. Existing build warnings concern dependency annotations, Browserslist data and mixed imports.

Pending approval: behavior tests and authenticated/browser integration. Exercise nested creation/retry, root linking/detach, type edits, stale writes, cycle and foreign-owner rejection, parent removal guards, private publication, and onboarding reset/handle isolation in an isolated test namespace. No tests were written or run. Public parent/child discovery, multiple parents, linked entity-to-Space conversion and inherited context are outside this first version. Recommendation: use a subspace when an event/project needs its own knowledge, audience and publishing; retain lightweight details as existing entities.

### Approved simplification — 2026-11-13

User approved the discussed quick flow and retaining the revision guard. This supersedes the table/breadcrumb UI above. Keep the existing single-parent column; no relation table or version-history subsystem.

- [x] Node click immediately reveals its children. Replace branch breadcrumbs and Explore/Manage steps with Back, Open and an icon-only +. Retain the accessible full node list, existing Home details/metrics and section registry.
- [x] One shared `AddSubspace` component serves graph and dashboard. + offers Event, Service, Job, Project, Other. A compact Radix dialog contains name, optional short description and only relevant optional date/place/application/booking fields. No onboarding wizard, reset, temporary draft or autosave requests. Save commits a normal independent Space; its existing unpublished lifecycle remains separate from persistence.
- [x] Replace the dashboard table with simple child rows; keep link-existing in the + menu and classification/detach in secondary row options. Retain legacy Space/Location/Community classifications for existing records. Remove the unused ancestor helper and full dashboard breadcrumbs.
- [x] Add Bot / Building2 / Undo icon actions with labels/tooltips. AI suggests a description from submitted details only through the existing configured provider fallback utility. Company fill explicitly previews the owner's company description; acceptance records source revision and allows undo. No automatic parent knowledge retrieval, inheritance, publication or overwrite of input.
- [x] Add strict `QuickSpaceContext` input validation and persist quick details through canonical `SourceService.accept_source` as a child-local text source, in the creation transaction. Metadata records copied-company provenance; identifiers are kept out of source text. Extracted facts/entities still follow the existing ingestion/review pipeline; quick fields do not create duplicate event/job truth tables. Enqueue ingestion only after commit; dispatch failure leaves a durable job and logs safe IDs. Creation retries compare the existing canonical source request hash and reject differing details rather than silently losing edits.
- [x] Extend `SpaceType`/database constraint with service, job and other using forward migration `d1e2f3a4b5c6`; previous migration untouched. Verified applied revision c0d1e2f3a4b5 before applying only to the verified loopback development database. Confirmed applied revision d1e2f3a4b5c6; no user fixtures, production changes or commits.

Changed boundaries this pass: `app/yullo/schemas/{spaces.py,forms/identity.py}`, `services/{spaces/quick_context.py,persistence/identity.py}`, `api/space_forms.py`, `app/models/yullo_space.py`, `alembic/versions/d1e2f3a4b5c6_subspace_quick_types.py`; frontend `api/{spaces,forms}.ts`, `forms/subspaces/Subspaces.tsx`, `components/home/SpaceNetwork.tsx`, `screens/SpaceDashboard.tsx`. New owner/CSRF-protected, no-store endpoint: `POST /api/v1/yullo/spaces/{space_id}/subspace-description`.

Verification: TypeScript and production UI build passed; Python parsing, route imports, ORM mapper configuration, focused UI anti-slop/motion scans and diff checks passed. No new tests written or behavior tests run, following the required approval gate. Pending: approve and exercise isolated integration/browser checks for graph expand/back, keyboard dialog/menu behavior, all quick types, transactional source persistence, retry/content conflict, worker extraction/review, company preview/undo/revision conflict and AI provider success/failure. Application semantics (including booking/application links) remain contextual source data until the normal entity/review flow permits structured public actions. AI output is an owner-reviewed suggestion, not automatically verified factual content.

### Quick form visual refinement — 2026-11-13

User requested a more serious, compact form and questioned date/time in the primary flow. Updated only `ui/src/yullo/forms/subspaces/Subspaces.tsx`: restrained modal header/footer, smaller desktop field padding/type, clearer labels (Event title, Event overview, Scheduled start, Venue or meeting link; Role title/Work location/Application URL; Service name/Booking URL), neutral compact assistance icons and Create event/Cancel actions. Parent name is a quiet subtitle; publication status appears once in the footer. Event schedule/location are retained under a collapsed optional disclosure so the primary form contains title and overview. Existing entered schedule values remain intact when collapsed. Mobile controls retain touch targets and readable input text; theme accent focus styles remain dynamic. AI/company preview, acceptance/undo and persistent Save path are preserved. No schema, API, ingestion or publication changes.

Verification: TypeScript, production build, focused UI static scans and final diff checks passed. No new tests or browser behavior checks were performed; these await approval.

### Header + menu and date/time library — 2026-11-13

User requested a library date/time picker and removal of the visible Subspaces dashboard section. The dashboard now has a top-right icon-only + with a real hover/focus tooltip. Clicking opens four icon choices: Event, Posting, Service, Other. Job/Project and existing link/manage actions remain under More options. Linked child rows, classification, detach and parent navigation remain available in a secondary Linked Spaces dialog, preserving capabilities while removing the main-page heading/empty-state block. Existing #subspaces references target the header action. Graph uses the same shared + menu; its redundant empty hint was removed.

Added `forms/core/DateTimeField.tsx`, using `react-aria-components` 1.22.1 and `@internationalized/date` 3.12.4. Theme-aware calendar, localized segmented date/time entry, 24-hour time, validation, clear schedule and keyboard controls replace the native datetime-local input. Calendar portal stays inside the enclosing Radix dialog's focus scope. Existing local-time-to-UTC saving remains intact. Added both dependencies explicitly; npm updated the shared React Aria/date/stately dependency family in ui/package-lock.json. No separate calendar framework or custom calendar arithmetic.

Added Posting to the existing validated Space classification in API/model/frontend, preserving all previous types. Forward migration e2f3a4b5c6d7 extends only the classification constraint, after verifying code/applied head d1e2f3a4b5c6. Applied only to verified loopback development and confirmed e2f3a4b5c6d7. No records were seeded, production data changed, or applied migrations rewritten.

Files: ui/package{,-lock}.json; ui/src/yullo/forms/{core/DateTimeField.tsx,subspaces/Subspaces.tsx}, screens/SpaceDashboard.tsx, components/home/SpaceNetwork.tsx, api/spaces.ts; app/yullo/schemas/spaces.py, app/models/yullo_space.py; alembic/versions/e2f3a4b5c6d7_posting_space_type.py. Creation, source ingestion/review, Aura isolation and publishing contracts preserved. TypeScript and backend parse/import/ORM checks passed; final build/scans recorded below. No new tests written or behavior tests run. Pending approval: calendar/segmented time inside Radix focus trap, touch layout, tooltip/popover dismissal, all four creation choices, management actions and timezone round-trip in isolated browser/integration checks.

Completion verification: production UI build, TypeScript, backend imports/ORM configuration, focused UI scans and git diff checks passed. Root package files were unchanged; generated build output stays in ui/dist. Browser/behavior tests remain unrun pending approval.

### Full-page event form and location formats — 2026-11-13

User reported calendar clipping and requested a larger full-page event form, optional Online link, and Physical location through Google Maps.

- [x] Event creation now uses a full-screen Radix dialog with a scrollable, bounded-width form body and fixed header/footer. Other quick forms keep their compact dialogs. Schedule/location are directly visible; no nested disclosure is needed on the larger event page.
- [x] Replaced the date picker's nested popup with a library DateField and inline Calendar, retaining typed date/time entry, month navigation, selection, clear action, local-time-to-UTC conversion and keyboard controls. Calendar selection preserves an already-entered time. Inline normal flow removes the popup/scroll-container clipping mechanism entirely.
- [x] Added optional Online/Physical mode selection and Clear. Online accepts a meeting URL or blank. Physical reuses existing LocationSearchField and GoogleLocationPicker, with address suggestions, map pin selection and a Google Maps link. Address edits clear stale coordinates; only the active location mode is submitted. A location may remain unspecified. Existing map configuration/failure fallback is preserved; no new Maps loader, key or provider integration.
- [x] Extended QuickSpaceContext server/frontend contracts with location_mode, meeting_url, latitude/longitude and map_url. Validate mode, coordinate ranges/pairs, and conflicting online/physical fields. Legacy place-only requests remain compatible. The existing child-local source now records the explicitly entered event format, link/address and selected coordinates/map link, keeping ingestion, fact/entity review and hard-save creation intact. No database migration, new location table or direct entity insert.

Changed: ui/src/yullo/forms/{subspaces/Subspaces.tsx,core/DateTimeField.tsx}, ui/src/yullo/api/spaces.ts; app/yullo/schemas/spaces.py and services/spaces/quick_context.py. Existing shared LocationSearchField/GoogleLocationPicker files were not modified. Verification: TypeScript and backend parsing/import/ORM checks passed; final build/scans recorded below. No tests written or behavior tests run. Pending approval: full-page scrolling/focus, inline calendar/time/clear behavior, Online blank/link, Physical search/pin/manual fallback, mode changes clearing submitted stale data, saved source context and UTC handling in isolated UI/integration checks. Real Google Maps availability depends on the existing configured browser API key.

Completion verification: production UI build, focused UI static scans and final diff checks passed. Browser/Google Maps behavior and durable-save integration remain unverified pending test approval. No dependencies, migrations or production data changed in this refinement.

### Quick-add icon colors — 2026-11-13

User requested distinct colors for the Event/Posting/Service icons. Added four scoped category color tokens in ui/src/yullo/styles/tokens.css and subtle tinted icon containers in forms/subspaces/Subspaces.tsx: Event blue, Posting violet, Service teal, Other amber. Dark/dark-warm use lighter counterparts. Labels, focus and hover continue using dashboard/accent tokens; creation actions and APIs are unchanged. TypeScript and diff checks passed. Measured minimum icon-to-tinted-container contrast across all five theme surfaces: 4.07:1 (UI threshold 3:1). No unit or browser tests run; prior request for UI verification approval remains pending.

### Event form reference alignment and separate pickers — 2026-11-13

User supplied the current UI and a compact professional form reference, requesting a clearer layout, closed-by-default calendar, separate time picker and theme/accent adaptability. This supersedes the always-inline calendar design above.

- [x] Retain full-page event creation, with a narrower aligned 680px content column, canvas backdrop, distinct surface-backed inputs, stronger placeholder/helper text and grouped Schedule/Location sections. Actions sit beneath the fields rather than in a full-width bottom bar. Header, errors and footer align with the form. Other quick dialogs retain their compact format. Existing AI/company suggestions, preview/undo, online link, Google Maps location and persistence paths remain available.
- [x] Split schedule into Date and Start time. Date button opens a Radix portal calendar only on click; selection closes it. Time button opens a separate hour/minute picker using the installed Radix Select primitives; Set time explicitly commits the chosen 24-hour value. Each value can be cleared independently. Unique field IDs and keyboard/focus handling use the existing primitives. Portal stacking avoids the previous scroll-container clipping, without keeping a calendar permanently open.
- [x] Keep date/time as separate form values and combine to the existing UTC starts_at contract only when both are entered. Neither value is required when scheduling is omitted; a partial schedule shows a clear completion hint and prevents Save instead of inventing midnight. Calendar date labels format in UTC to avoid date-only display shifts across browser time zones; saved event time retains the established local-time-to-UTC conversion. No API or database change.
- [x] Use only the existing canvas/surface/border/text/accent CSS variables for new controls, calendar selections, time dropdown highlights, focus rings and actions. Online/Physical selections use accent-tinted surfaces. No hard-coded black/white/yellow palette or extra dependency.

Changed: ui/src/yullo/forms/{core/DateTimeField.tsx,subspaces/Subspaces.tsx}. Verification: TypeScript/production UI build, focused UI static scans and diff checks passed. No new tests or browser tests were run. Pending approval: rendered desktop/mobile comparison with the reference, all configured themes/accents, date/time popup focus/dismissal, partial schedules, local-time/UTC round trip, online/physical flow and Save integration in an isolated namespace. Build success does not verify the rendered appearance.

### Direct time entry and browser verification — 2026-11-13

User approved read-only browser checks, then requested removing the time popup/Set time step. Updated only forms/core/DateTimeField.tsx to use the installed React Aria TimeField directly in the form: editable hour/minute segments, immediate value updates, 24-hour format, keyboard navigation, themed focus and clear-time action. Removed the temporary time-popup state, TimeUnit helper and Radix Select import; Date retains its on-click calendar. Existing date/time values, completeness check and UTC Save contract are preserved.

Verified in native Chrome against the local authenticated dashboard: compact event layout visible, calendar closed initially and opened without clipping, earlier hour/minute popup functioning before the requested simplification; after simplification, hour 09 and minute 30 were typed directly into the field and the form showed 09:30 with no time popup or confirmation button. No event was saved, published or seeded. The browser access host was unavailable, so native Chrome was used; initial local connection refusal resolved when the existing frontend resumed. No backend restart or database action. TypeScript, production build, focused UI scans and diff checks passed. Only the current desktop dark/yellow appearance was visually inspected; mobile, other theme/accent combinations, Google Maps and durable Save integration remain unverified.

### AM/PM display — 2026-11-13

User requested 12-hour time. Changed the existing inline React Aria TimeField to hourCycle=12, exposing its editable AM/PM segment alongside hour/minute, and updated the helper copy. Internal Time serialization and UTC conversion remain unchanged, so AM/PM selection maps to the proper saved hour. TypeScript and diff checks passed. No new tests or repeat browser checks for this small display change.

### Direct entry plus time chooser — 2026-11-13

User requested both direct selection and an opening time picker. Retained editable AM/PM hour/minute segments; clicking them also opens a compact Hour/Minute/Period chooser while preserving input focus. A clock button provides a separate explicit trigger. Chooser changes apply immediately to the same time value; Done only dismisses it. Conversion correctly maps 12 AM to 00 and 12 PM to 12. Existing date calendar, validation, UTC saving and theme/accent variables remain intact. Changed forms/core/DateTimeField.tsx only. TypeScript and diff checks passed; no browser access, per the user's preference. Popup interaction remains unverified.

### Event side panel — 2026-11-13

User requested event creation open from the side like existing entity editors. Updated forms/subspaces/Subspaces.tsx to match the BookingForm drawer: right edge, full height, max 640px desktop width, full viewport width on mobile, left border/shadow and rounded left corners on wider screens. Header is compact with a separator; existing scrollable form, date/time chooser/direct entry, location modes, Google Maps, save and focus trap remain intact. Uses the existing motion/react library with a 200ms right-to-left entrance and reduced-motion support. Other quick forms retain their centered dialogs. TypeScript and diff checks passed; browser was not accessed per user preference.

### Shared side panel for all quick forms — 2026-11-13

User requested the same side-panel behavior for Posting, Service, Other and all remaining quick forms. Removed event-only presentation branches from AddSubspace: every quick-create type now shares the right-side 640px drawer, mobile full-width layout, entrance/reduced-motion behavior, header, scrollable body, spacing and footer. Classification-specific fields and existing save/context handling remain unchanged. TypeScript, motion and diff checks passed. No browser access, per user preference.

### Space-page typed listings — 2026-11-13

User requested the listing flow directly on the Space page, including the linked local dashboard. Added Events/Postings/Services/Other entry rows with actual owned-child counts to SpaceDashboard. Each opens a right-side list drawer, sharing the existing Subspaces component and owner-keyed hierarchy query; the header + category icons now open the same typed listings. A + inside each list opens its existing type-specific creation drawer. Clicking a listed item opens its normal Space dashboard. Other groups classifications outside Event/Posting/Service, preserving discovery of legacy Space/Job/Project/Location/Community children. Existing link, classification, detach, empty/loading/error/retry and reduced-motion behavior remain; existing-Space link choices respect the active category. No API, schema, source ingestion or publication changes. Graph navigation and its creation menu remain available.

Changed ui/src/yullo/{forms/subspaces/Subspaces.tsx,screens/SpaceDashboard.tsx}. TypeScript passed; final build/diff checks recorded below. Browser not accessed per user instruction; listing/dialog integration remains unverified.

Completion: production UI build, TypeScript, focused UI scans and diff checks passed. No browser access or durable test records created.

### Bottom expandable listings — 2026-11-13

User requested the typed listing links at the bottom under an expandable section matching the dashboard. Moved the existing listing component below Appearance inside a default-collapsed native details section titled “Events, posts & services.” Uses existing row typography, dividers, spacing, theme text and accent focus tokens, plus a stateful chevron. Existing header +, listing counts, category side panels, creation, link and detach functionality are preserved. Changed SpaceDashboard.tsx only; no duplicated listing implementation. TypeScript/diff checks passed; no browser access.

### Single combined listing — 2026-11-13

User found the empty per-category Posting sidebar confusing and requested a single listing option with a button opening a styled sidebar. Replaced the four category listing buttons with one All items row and View action inside the existing bottom expandable section. View opens one right-side drawer containing all child classifications; removed filter state/helpers and per-category empty-list flows. Sidebar uses the same theme-aware drawer, title/parent subtitle, one + for creation, linked item rows and a clear “Nothing added yet” empty state. Header + category icons create directly again; sidebar + uses the same four creation choices. Link-existing remains under More options, preserving functionality without presenting it as the primary action. Existing classification/detach actions remain. Raised the shared + popover above drawer stacking so it works inside the sidebar. Existing open-Space links, save and backend behavior unchanged.

Changed forms/subspaces/Subspaces.tsx and SpaceDashboard.tsx copy. TypeScript passed; build/static checks recorded at completion. No browser access per user instruction.

Completion: production build, TypeScript, UI static scans and diff checks passed. Combined-list/drawer interactions remain browser-unverified; no browser accessed or records created.

### Direct listing row — 2026-11-13

User explicitly removed the expand/collapse requirement. Replaced the bottom disclosure with one always-visible “Events, posts & services” row, matching Identity/Appearance typography, description, spacing and action alignment. View opens the existing combined sidebar directly. Removed the unused disclosure chevron import. No creation/listing/backend behavior changes. TypeScript and diff checks passed; no browser access.

### Content listing empty state — 2026-11-13

- Replaced `Nothing added yet` with an encouraging invitation and an inline + action reusing `AddSubspace` and its existing type menu/forms. Archived/inactive Space creation restrictions preserved.
- File: `ui/src/yullo/forms/subspaces/Subspaces.tsx`. Type-check and whitespace check passed; browser/tests not run.

- View panel empty-state copy refined to “What’s happening in your Space?” with an invitation to share an event, post or announcement. Copy only; whitespace check passed.

- Events/posts/services empty-state section now uses the configured accent for its subtle background and border; existing text/surface/action tokens retained. `Subspaces.tsx`; type-check and whitespace check passed. No browser/tests run.

### Add control polish — 2026-11-13

- View panel shows one +: in the empty invitation when empty, in the header once items exist. Reuses the same action/menu and permission checks.
- Shared Space add button has a bolder plus, translucent glass treatment, accent tint/border and theme-aware highlight; category icon strokes strengthened.
- Files: `Subspaces.tsx`, `tokens.css`. Type-check and whitespace check passed; browser/tests not run.

### Consistent form accent mapping — 2026-11-13

- Fixed undefined `--accent` / `--accent-fg` aliases by mapping them to canonical Yullo tokens, with defaults for portal/form controls. This is scoped to Yullo and also fixes existing focus/selection references.
- Warm theme retains warm surfaces but no longer blends brown into the chosen accent. Dark modes retain their readable accent ink mapping.
- Space type menu and location icons follow the chosen accent; empty-state container uses neutral themed surfaces so the glass add action remains the focal point.
- Files: `tokens.css`, `Subspaces.tsx`, `Locations.tsx`. Frontend type-check and whitespace check passed. Browser/tests not run; rendered combinations remain unverified. No data or flow changes.

### Vivid yellow and category icon colors — 2026-11-13

- Yellow accent is now #FFFC00; removed the brown yellow-ink variant, using neutral ink for readable light-theme labels and vivid yellow ink in dark themes.
- Restored distinct theme-aware category colors in the multi-icon Space menu and knowledge source chooser. Actions/selection retain configured accent.
- Files: `tokens.css`, `Subspaces.tsx`, `AddKnowledgeModal.tsx`. Type-check and whitespace check passed; no browser/tests run.

### Yellow button edge — 2026-11-13

- Approved 1px charcoal border for solid yellow buttons/links on light and warm themes; softer theme border in dark modes. Other accent selections unchanged. Rule is scoped to Yullo solid-accent actions.
- `tokens.css`, `AddKnowledgeModal.tsx` (canonical action classes for shared styling). Whitespace check passed; no browser/tests run.

### Generic editable description prompt — 2026-11-13

- Moved the inline description-generation prompt into `app/orchestra/ai/prompts/yullo/quick_description.py`; `quick_context.py` imports it. Existing provider fallback, validation and owner-approved suggestion application remain intact.
- Prompt handles any event without assuming food, audience or activities; requests an inviting opening, known When/Where details and bracketed placeholders for missing details. Other Space types retain appropriate copy rather than event formatting. No parent knowledge is injected.
- Kept the existing shared 280-character overview contract to avoid changing main identity/profile schemas. UI suggestion includes a review/placeholder reminder. No auto-save or auto-publish introduced.
- Files: prompt module, `app/yullo/services/spaces/quick_context.py`, `ui/src/yullo/forms/subspaces/Subspaces.tsx`.
- Python syntax, frontend type-check and whitespace checks passed. No new tests, model calls, browser access or data writes; actual model output remains unverified.

### Preserve theme on AI request token refresh — 2026-11-13

- Traced event AI action: no direct theme mutation; shared CSRF refresh reapplied `/auth/me` server preference through `setAuth`, potentially replacing a locally selected theme during generation (also affects SSE token refresh).
- `ui/src/yullo/api/client.ts`: refresh updates user/token while omitting optional theme argument, preserving current UI preference through existing store behavior. Initial sign-in preference loading and auth failure handling unchanged.
- Type-check and whitespace check passed. No browser/tests run; actual user-reported trigger not reproduced, so this is a confirmed overwrite path fix rather than verified reproduction.

### Fill overview placeholders from event selections — 2026-11-13

- `Subspaces.tsx`: selecting a venue resolves explicit venue placeholders in both the overview and pending AI suggestion. Online links resolve placeholders on blur; completed date/time selections resolve `[Date and time]` using local formatting.
- Only recognized bracketed placeholders change; custom prose and already concrete values remain untouched. No further AI call, save or publication. Replacements exceeding the existing 280-character limit leave the text unchanged for manual editing.
- Frontend type-check and whitespace check passed. Browser/tests not run; interactive integration remains unverified.

### Hide child Spaces from main Space list — 2026-11-13

- Home snapshot carries canonical `parent_space_id`; Home response Space listing includes only parentless Spaces. Attached events/postings/services remain accessible in the parent's View panel.
- All owned Spaces remain in the factual snapshot, preserving metrics, attention and knowledge behavior. Detached children naturally return to the main list. No data writes or migrations.
- Files: `app/yullo/services/home/repository.py`, `app/yullo/services/home/service.py`. Python syntax and whitespace checks passed; no browser/tests run. Existing incorrectly parentless records are not modified.

- Home error follow-up: confirmed current repository joins `YulloSpace` and reads the selected parent ID instead of accessing nonexistent `Space.parent_space_id`. Runtime traceback corresponds to earlier code. SQLAlchemy PostgreSQL query compilation passed without querying a database (local verification required `DEBUG=false` because shell DEBUG was `release`). Backend must reload corrected code; endpoint execution remains unverified.

### Clear child listing rows — 2026-11-13

- View drawer lists children with a colored semantic icon, separate title and type/status line, and Open arrow. One accessible link per item avoids the previous concatenated name/type appearance.
- Existing header + creation action and classification/detach options retained; options trigger now uses a consistent MoreHorizontal icon and tooltip. No lifecycle or data changes.
- File: `ui/src/yullo/forms/subspaces/Subspaces.tsx`. Type-check and whitespace check passed. No browser/tests run; rendered integration unverified.

### Nested public URLs and parent breadcrumbs — 2026-11-13

- Approved URL shape: `/parent-handle/child-handle`, extended to deeper hierarchy using existing globally unique handles. No handle rewrite or migration; existing flat URLs still work.
- Added `GET /api/v1/yullo/public/paths/{public_path:path}`. Each segment must match a current parent link, same owner, active Yullo Space and live lifecycle; top segment must be parentless. Invalid/private paths return generic 404. Child rendering reuses canonical public projection and disclosure rules; no parent knowledge enters child Aura.
- Shared root SlugResolver resolves nested Yullo URLs, preserving CustomerChat fallback for existing Support247 two-segment URLs. HttpAuraProvider encodes each path segment and uses the new endpoint only for nested paths.
- Dashboard public link and Identity form handle display use a shared cycle-guarded hierarchy branch helper. Header breadcrumb includes ancestors: Home / parent / child.
- Files: `app/yullo/api/public.py`; `ui/src/App.tsx`, `ui/src/SlugResolver.tsx`, `ui/src/yullo/api/spaces.ts`, `ui/src/yullo/services/aura/HttpAuraProvider.ts`, `ui/src/yullo/screens/SpaceDashboard.tsx`, `ui/src/yullo/components/YulloAppHeader.tsx`, `ui/src/yullo/forms/identity/IdentityForm.tsx`.
- Python syntax, frontend type-check, production build and whitespace checks passed. No browser, new tests, live model calls or database writes. Pending: live verification of nested published child, draft/foreign/wrong-parent denial, old flat link and Support247 fallback. Changing parent/ancestor handles changes the nested URL; flat child links remain usable under their existing publication checks.

### Aura public child-event listing tool — 2026-11-13

- Approved exception to current-Space-only retrieval: `list_events` exposes only public listing summaries for direct event children. It does not retrieve child sources/facts, share Aura context, or delegate to child Aura. Publishing an active event and linking it to this published same-owner parent makes it listable; detach/archive/unpublish removes eligibility on the next call.
- Reused hierarchy service (`list_public_child_events`, `build_event_listing_tools`), canonical `get_public_entities`, and public field-policy projection. The projection's optional `direct_only` flag excludes on-request fields for listings; defaults preserve existing callers. Public/active/review checks remain canonical. Current Space ID is bound outside model arguments.
- Inputs: bounded title search, optional timezone-aware date bounds, bounded result count. Unknown/ambiguous schedules remain unknown and are excluded by date filters. Results carry title, public profile description, approved matching event schedule/location/registration details, working flat public URL, `as_of` and `has_more`. Date ordering uses absolute instants. No invented dates or copied parent context.
- Bounded candidate scan (default 50) and result limit (default 10, maximum 20); incomplete scans set `has_more`. Failures report unavailable rather than empty. Structured logs contain only safe IDs/counts/error class.
- Existing response preparation accepts optional product-injected tools, leaving retrieval/search/continuation/extraction/presentation unchanged. Yullo adapter supplies the tool; conditional instructions live in existing prompt composer. No new AI/provider pipeline, tables, migrations, endpoints or duplicate event store.
- Configuration: `YULLO_EVENT_LISTING_ENABLED`, `YULLO_EVENT_LISTING_MAX_RESULTS`, `YULLO_EVENT_LISTING_MAX_CANDIDATES` in existing validated inference configuration and `.env.example`.
- Files: `.env.example`, `app/yullo/config/inference.py`, `app/yullo/services/spaces/hierarchy.py`, `app/yullo/services/entities/payloads.py`, `app/yullo/api/public.py`, `app/orchestra/ai/inference/streaming.py`, `app/orchestra/ai/prompts/yullo/composer.py`.
- Verification: Python syntax/imports, actual Agno Function construction/schema, preparation hook/configuration and conditional prompt inspection passed; whitespace check passed. No browser, database queries/writes, live model calls or test suite run. Pending approval: existing focused tests, isolated integration for draft/foreign/private/field-policy/date boundaries and real tool selection. Newly saved quick-form dates may remain unavailable until canonical extraction/review produces an approved matching event record.

### Distinct child summary and event-local venue — 2026-11-13

- Child dashboard leads with type/parent identification, description and, for Event children, schedule with AM/PM/local timezone and venue. Unknown details are clearly unconfirmed. Existing management rows remain mounted inside one animated, keyboard-accessible More options disclosure; reduced motion respected. Locations remains visible at the bottom. Main Spaces retain expanded management rows.
- New event creation uses canonical `create_owner_entity` in its existing transaction to save owner-confirmed, private event-local venue (`event-venue`) and schedule (`space-event`) records. Event links to that location. No company locations copied; no ingestion/extraction/review steps bypassed or disabled. Existing source/outbox still saved/dispatched. Optional schedule remains optional.
- Owner Identity response adds read-only `event_context`, derived only from the deterministic original saved-form source (current Space ID + stable creation key). Reads through existing blob storage when needed. No arbitrary source mining, no public disclosure, no durable duplicate context field.
- Existing events can display source-backed venue previews in Locations when no location records exist. Save location opens the existing editor prefilled with that event venue, preserving publication choice and avoiding automatic writes on GET. Existing archived canonical venue suppresses fallback. GPS cannot overwrite the restored form values. Previously stored events are not silently backfilled.
- Files: `app/yullo/services/spaces/quick_context.py`, `app/yullo/services/persistence/identity.py`, `app/yullo/schemas/forms/identity.py`; `ui/src/yullo/api/forms.ts`, `ui/src/yullo/api/entities.ts`, `ui/src/yullo/screens/SpaceDashboard.tsx`, `ui/src/yullo/forms/Locations.tsx`, `ui/src/yullo/forms/LocationForm.tsx`.
- Python syntax/import checks, frontend type-check/production build and whitespace checks passed. No browser, test suite, database queries/writes, migrations or live AI calls. Pending approval: existing focused tests and interactive event creation/legacy venue restoration verification.

### Always-visible child management sections — 2026-11-13

- User reversed the More options disclosure decision. Removed its trigger, animation wrapper and state from `SpaceDashboard.tsx`; management sections are always visible again. Event summary and event-local location behavior retained.
- Frontend type-check and whitespace check passed. No browser/tests run.

### Event listing images, multi-image sources and saved-details parser fix — 2026-11-13

- Approved four-part scope implemented in code: larger child listing rows with cover thumbnail, type/status, local date/AM-PM time/timezone and venue; optional cover image in all quick-create forms; multi-image knowledge uploads; source parser filename correction.
- Shared `forms/core/ImageField.tsx` replaces Identity's duplicate upload/preview/replace/remove/URL code and is reused by quick-create. Uses existing `Space.logo_url` storage; service validates image formats, base64 and 5 MB limit / HTTP(S) image URLs. Stable create retries detect conflicting cover values. No new image table or storage pipeline.
- Hierarchy endpoint accepts optional owner-checked `details_for` parent ID. Only that parent's children receive cover/schedule/location fields; graph and breadcrumb requests stay lightweight. Existing canonical entity data wins; original saved-form context provides legacy fallback. Details stay in the owner API, not general model/public responses.
- Knowledge adds an Images tab and Add images shortcut. Up to 10 PNG/JPG/WebP files use existing single-file source acceptance, storage, jobs, image parser, extraction and review, bounded by the existing 20 MB per-file backend limit. Per-file queued/uploading/submitted/failed states; retry skips successes. No parallel ingestion implementation or new upload endpoint. Single-document flow remains available.
- Read-only database diagnosis confirmed source error: unsupported parser filename `Saved Space details`. Yullo ingestion now parses using the stored blob suffix; optional `display_name` preserves human-readable indexing/citation labels. Support247 parsing unchanged. Text source UI says Saved text rather than exposing generated blob filenames.
- Files: `app/orchestra/ai/ingestion/{orchestration,pipeline}.py`, `app/api/v1/yullo_onboarding.py`, `app/yullo/{api/space_forms.py,schemas/spaces.py,schemas/forms/identity.py,services/persistence/identity.py,services/spaces/hierarchy.py}`; `ui/src/yullo/{api/forms.ts,api/spaces.ts,forms/core/ImageField.tsx,forms/identity/IdentityForm.tsx,forms/subspaces/Subspaces.tsx,components/AddKnowledgeModal.tsx,screens/knowledge/AuraKnowledgeScreen.tsx}`.
- Verification: backend imports (using normal jobs-first import order), frontend type-check/production build, whitespace checks passed. No browser or tests run. Read-only source status query completed; no database changes made.
- BLOCKED pending explicit approval: automatic approval review rejected retrying the real source because retry updates DB and processes private content with configured providers. No retry executed or workaround attempted. Configured text destinations (configuration only, not availability verified): Modal `millionsilluminate--hierarchy-extractor-api-v2-serve.modal.run`, Fireworks, OpenAI, OpenRouter, Together. Source remains failed until an approved retry. Existing focused tests and live image/AI flow checks remain pending.

### Generic subspace section copy — 2026-11-13

- Child Spaces of any type use Details / Edit details, What Aura knows (page-focused helper text), Links & actions / Manage links, Page design / Customize page, Related spaces, and location guidance for physical/online places.
- Main Space labels retain their previous wording. Shared BookingLinks and Locations accept a small optional subspace flag; hierarchy supplies the existing parent classification for Related spaces. Copy-only change; no storage, upload, booking or disclosure behavior changed.
- Files: `SpaceDashboard.tsx`, `BookingLinks.tsx`, `Locations.tsx`, `subspaces/Subspaces.tsx`. Frontend type-check and whitespace check passed. No browser/tests run. Prior live source retry remains blocked pending explicit approval; no retry attempted by this change.

### Type-specific child section wording — 2026-11-13

- Approved change replaces generic child copy with the current type: Event/Post/Service/etc. details, Edit event/post/service, What Aura knows about this type, type-specific links/actions and page design, and type-specific location guidance. Related-spaces helper refers to the current type.
- Summary retains Part of parent and adds “Changes here apply only to this {type}.” Main Spaces retain original wording.
- Shared `spaceItemLabel` maps posting to post and Other to item. No custom Other label field currently exists; fallback is honest rather than inventing a type. Existing component flags replaced by a single optional item label for shared copy.
- Files: `ui/src/yullo/api/spaces.ts`, `screens/SpaceDashboard.tsx`, `forms/BookingLinks.tsx`, `forms/Locations.tsx`, `forms/subspaces/Subspaces.tsx`. Frontend type-check and whitespace check passed. Copy-only; no browser/tests, data changes or source retry.

### Yullo browser-tab branding — 2026-11-13

- Shared HTML defaulted to Support247's title/favicon, and RouteSeo had no Yullo branch. Added yellow Y favicon and early product-aware title/icon selection for yullo.co/subdomains and explicit /yullo routes.
- RouteSeo preserves Yullo title/icon/theme color on navigation, replaces Support247 social text with Yullo metadata, removes unrelated Support247 structured data/social images, and keeps known private Yullo routes noindex. Support247 icon/metadata restored outside Yullo; existing tenant title handling retained.
- Files: `ui/public/yullo/favicon.svg`, `ui/index.html`, `ui/src/lib/RouteSeo.tsx`. Type-check, production build and whitespace check passed. No browser or tests run; no deployment performed. Screenshot's CORS/auth failures are separate and unchanged.

### Production Yullo CORS configuration applied — 2026-11-13

- User authorized updating GitHub Secrets and applying existing deployment. Updated repository `akhilsahu/support_triage` secret `CORS_ORIGINS` to allow https://support247.chat, https://www.support247.chat, https://yullo.co and https://www.yullo.co. Other secrets unchanged; no secret values read or logged.
- Confirmed current remote main equals latest successful deployment commit `1973fa12c1f15746e4b7b6f28b7d626ac65be257`. Reran only Build on VPS and restart from Actions run 43235384324. Deployment completed successfully; no local source changes committed/pushed.
- Live verification: health endpoint returned HTTP 200 with exact matching Access-Control-Allow-Origin and credentials=true for all four origins. Yullo Home OPTIONS preflight returned 200 permitting https://yullo.co. No browser session or authenticated Home request tested.
- Remaining distinction: CORS is fixed live; cross-site SameSite cookie behavior is independent. Vercel same-origin proxy/VITE_API_URL configuration and authenticated sign-in verification remain separate follow-up if 401 persists.

### Public landing incorrectly fetching private Home — 2026-11-13

- Root cause of Home 401 on landing: `DynamicHome` in shared `screens/home/ThemeSwitcher.tsx` directly rendered private `YulloHome` for Yullo hostnames without the private route guard. Public `/` therefore fetched `/api/v1/yullo/home` even for visitors.
- Changed only that product branch to render existing `YulloLanding`. Protected `/yullo/home` route remains unchanged; no auth check removed and no API made public. Support247 homepage variants unchanged.
- Frontend type-check and whitespace check passed. No browser/tests run. Local code fix only: no commit/push/frontend deployment performed. Existing cross-site session issue remains separate for authenticated dashboard requests.

### Landing fix deployed to production — 2026-11-13

- User explicitly authorized deployment. Published only the two-line `ThemeSwitcher.tsx` fix against current remote main using GitHub Contents API; all unrelated local changes excluded. Commit: `a4960174052d06b1ec39708b4a6963f60801e527`.
- Vercel production deployment EEWv57ikCmsi7ExFvMkFDW7azkBj succeeded; deployment record 7773071536. Verified https://yullo.co/ HTTP 200, new entry `/assets/index-DGwpufMD.js`, Yullo hostname branch rendering `YulloLanding`, and public landing chunk HTTP 200. No browser/session automation used.
- Automatic CI & Deploy run 43481743761 completed successfully: backend tests/print hygiene, frontend type-check/lint/tests and VPS build/restart. Live API health returned 200 with https://yullo.co allowed and credentials enabled after deployment.
- No unrelated local changes committed or pushed. Local workspace remains dirty and was not reset/rebased; remote main now contains the isolated deployment commit. Authenticated cross-site session/proxy behavior remains a separate follow-up.

### Auth button visibility deployed — 2026-11-14

- User approved immediate styling/deployment for /yullo/auth. Root cause: public auth sits outside dashboard token provider, so accent variables were undefined; deployed Google button also had invalid transparent-border utility classes.
- Added isolated `ui/src/yullo/styles/auth.css`: explicit #FFFC00 and dark ink variables, 1px charcoal borders for auth buttons, visible focus/disabled states. Auth root imports stylesheet and carries `yullo-auth` class. No auth behavior changes or Support247 styling changes.
- Built/type-checked locally. Released only the stylesheet plus root import/class against remote main, excluding unrelated dirty workspace files. Commit c13f43cde66ebb9c015ca7bd05dc16ab15d074ca; Vercel AX1abhTMkmbCk3bEUVrVYVqLtRze production succeeded.
- Verified live auth HTTP 200, root class in deployed JS and #FFFC00/charcoal border rules in deployed YulloAuth-DU527pRK.css. No browser/login attempted. Frontend and backend CI checks passed; automatic VPS rebuild was still running at verification time (Actions 43483048084).
- Confirmed separate existing issue: remote production GoogleAuthButton still simulates a mock sign-in payload. User informed; this release deliberately changes visual styling only. Real Google Identity integration exists among local unrelated/unreleased changes and was not swept into this deployment.

- Follow-up: Actions run 43483048084, including the automatic VPS build/restart, completed successfully. Auth styling release and associated CI/deployment are complete.

### Optional event booking link — 2026-11-14

- Event quick-create now includes an optional Booking or registration link alongside existing service/job link fields, reusing `QuickSpaceContext.destination_url` and its existing source text. Blank remains valid; event input requests HTTPS, with authoritative server validation through the action schema.
- `save_event_records` creates a canonical owner-confirmed/private booking action (`event-booking`) through `create_owner_entity`, inside the same event creation transaction. It appears in the existing links manager; no duplicate URL field in the event entity, new schema, table or endpoint.
- Files: `ui/src/yullo/forms/subspaces/Subspaces.tsx`, `app/yullo/services/spaces/quick_context.py`. Frontend type-check, backend syntax/import and whitespace checks passed. No tests/browser/data writes/deployment run; optional-link flow remains live-unverified.

### Local Celery startup diagnosis — 2026-11-14

- Inspected local worker logs: exits with ModuleNotFoundError for aiofiles. Dependency already exists in requirements.txt/pyproject.toml; running Docker image needs rebuilding, rather than another dependency declaration.
- `docker-compose.yml`: removed obsolete version key and replaced inherited API HTTP healthcheck on celery-worker with a targeted Celery ping using escaped container HOSTNAME. Compose config/whitespace validation passed.
- No containers stopped/rebuilt/restarted and no data jobs triggered. For debugger-based API development, start only postgres/redis/adminer/celery-worker with --build --wait; leave the separate Python API on 8001. Actual rebuilt-worker startup remains unverified.

### Local Celery worker repaired and verified — 2026-11-14

- User explicitly requested runtime fix. Rebuilt/started only postgres, redis, adminer and celery-worker. First rebuild fixed missing aiofiles but revealed Kombu's newer transport requiring redis-py >=6.1 while project pins redis-py 5.0.1.
- Constrained Celery >=5.3.6,<5.4 and Kombu >=5.3.4,<5.4 in requirements.txt and pyproject.toml, preserving Redis client 5.0.1 and existing queue contracts. Rebuilt worker again; Compose --wait succeeded.
- Verified actual installed aiofiles 25.1.0, Celery 5.3.6, Kombu 5.3.7, redis-py 5.0.1. Worker status running/healthy using Celery ping. Postgres/Redis/Adminer healthy. Python debugger still listens on 8001.
- Files: docker-compose.yml (previous healthcheck/version fix), requirements.txt, pyproject.toml. Whitespace and Compose validation passed; no new tests or synthetic ingestion jobs added. Worker resumes normal existing queue processing.
- Existing unused multiagent-api container remains unhealthy and untouched; targeted startup command excludes it. No production changes/deployment or database deletion performed.

### Creation form icon tooltips — 2026-11-14

- Replaced native-title-only assistance hints with Radix tooltips: Generate description with AI, Copy parent Space description, Undo last fill, creation close, cover removal, time picker/clear and calendar month navigation. Shared form controls benefit across event/post/service/other creation.
- Added small reusable `forms/core/IconTooltip.tsx`, using existing Radix library, portal z-index above drawers and existing theme tokens. Disabled assistance controls can expose a reason through a focusable wrapper; native button disabled state preserved. Tooltips appear on hover/focus without changing click actions.
- Files: `forms/core/IconTooltip.tsx`, `forms/core/DateTimeField.tsx`, `forms/core/ImageField.tsx`, `forms/subspaces/Subspaces.tsx`. Frontend type-check and whitespace checks passed. No browser/tests/deployment run; interactive tooltip integration remains unverified.

### Auth alignment refinement — 2026-11-14

- Local screenshot showed 360px Google button alongside 420px fields and a second vertical divider caused by nested auth layout. Auth form now uses one centered responsive max-400px column on desktop/mobile; main owns the single desktop divider, and AuthPanel no longer adds another viewport-height/border layer.
- Google Identity render width tracks its actual container through ResizeObserver, capped at Google's documented 400px maximum. Button re-renders only on a width change; observer disconnects on unmount. Existing provider initialization/token callback unchanged; no iframe CSS or fake auth substitution.
- Files: `components/auth/GoogleAuthButton.tsx`, `components/auth/AuthPanel.tsx`, `screens/YulloAuth.tsx`. Frontend type-check and whitespace checks passed. No browser/tests/deployment run; visual responsive verification pending.

### Write or improve overview with AI — 2026-11-14

- Overview helper renamed Write or improve with AI. Dedicated static accent/category tint and small glow distinguish Bot icon without sparkles or looping motion. Persistent explanatory tooltip is shown per newly opened form until the AI action is used; Escape dismisses the hint without closing the creation form. Other icon tooltips retain normal hover/focus behavior.
- Request reuses existing description generation endpoint/provider chain, with current overview, name/type, schedule, venue/format/coordinates, online and booking links. Existing context already included these fields; no second generation pipeline added. Added optional validated IANA time_zone to generation request only, converting starts_at server-side to the supplied local offset for readable AM/PM copy. Saved schedule/storage unchanged.
- Prompt in existing Yullo prompt directory explicitly rewrites rough notes or existing copy for grammar/clarity and creates fresh copy when blank, combining supplied context and retaining facts without inventing details. Existing 280-character contract, suggestion review, explicit Use description and Undo behavior retained.
- Files: `forms/core/IconTooltip.tsx`, `forms/subspaces/Subspaces.tsx`, `styles/tokens.css`, `app/yullo/schemas/spaces.py`, `app/yullo/services/spaces/quick_context.py`, `app/orchestra/ai/prompts/yullo/quick_description.py`.
- Frontend type-check, backend schema/service imports and whitespace checks passed. No tests/browser/provider calls/data writes/deployment run. Live AI output and visual hint placement remain unverified.

### Stronger AI helper emphasis — 2026-11-14

- User screenshot showed previous yellow halo was too faint. Replaced it with a visible 2px blue/violet/teal/accent border, distinct static colored shadows, neutral theme surface and larger 18px Bot icon in a minimum 36px desktop target. Mobile retains larger existing target. No animated/looping glow.
- Increased tooltip separation to 14px and prevented incidental hint text selection. Tooltip/action behavior unchanged.
- Files: `styles/tokens.css`, `forms/core/IconTooltip.tsx`, `forms/subspaces/Subspaces.tsx`. Frontend type-check and whitespace check passed; no browser/tests/deployment run. Rendered appearance remains unverified.

### Compact accent-tinted tooltips — 2026-11-14

- Shared icon tooltip now uses a thin charcoal border (theme-visible neutral in dark modes), selected-accent tint over theme surface, smaller 224px max width/padding and 11px/16px type. AI hint description shortened without changing input context or behavior.
- Files: `forms/core/IconTooltip.tsx`, `forms/subspaces/Subspaces.tsx`, `styles/tokens.css`. Type-check and whitespace check passed. No browser/tests/deployment run; rendered appearance unverified.

### AI hint follows overview content — 2026-11-14

- Removed always-open AI tooltip behavior and its per-form hint state. AI glow now appears only when overview contains non-whitespace text; clearing the overview removes it. Tooltip is available on hover/focus only when that text exists. Empty-overview generation remains available using the existing name/context validation.
- Simplified shared IconTooltip by removing unused persistent-hint controls and adding a small enabled guard. Other icon tooltips retain their existing hover/focus behavior.
- Files: `subspaces/Subspaces.tsx`, `core/IconTooltip.tsx`. Type-check and whitespace check passed. No browser/tests/deployment run.

### AI tooltip on hover and first overview entry — 2026-11-14

- Clarified behavior: AI tooltip always available on hover/focus, including empty overview. First non-whitespace typed/pasted overview text in each newly opened form also shows the hint automatically for 3 seconds. It is not retriggered on every keystroke. Clearing text, dismissal or clicking AI closes the automatic hint; timers clean up.
- Glow remains conditional on nonempty overview. Shared tooltip now supports the small timed external hint instead of the unused enabled guard. Other icon behavior unchanged.
- Files: `forms/core/IconTooltip.tsx`, `forms/subspaces/Subspaces.tsx`. Frontend type-check and whitespace check passed. No browser/tests/deployment run.

### Enriched subspace descriptions — 2026-11-14

- User approved 200–300-word descriptions rather than 280-character summaries. Existing canonical description JSON field now supports up to 4,000 characters for attached subspaces; main Space profile remains 280. No parallel long-description store, table or migration.
- Introduced bounded description constants and authoritative scope-aware validation in create/update services (including non-UI entry points). Create/update request envelopes and owner response accept child-length content; main profile base schema remains unchanged. Owner response includes canonical parent_space_id so the editor selects the correct limit.
- Child editor uses an extended frontend validation schema and larger text area/counter; main editor uses original 280-character schema. Quick-create/helper placeholder filling and AI response validation now share the 4,000-character child bound. Long suggestions use a bounded scrollable preview.
- Dedicated quick-description prompt requests approximately 200–300 words with engaging narrative, purposeful details and invitation, plus supplied schedule/location. Allows creative language while forbidding fabricated concrete facts/guarantees. Sparse input may produce a shorter useful draft rather than filler. Main public-profile prompt remains unchanged.
- Subspace editor AI assistance reuses that same endpoint/prompt rather than the main short-profile generator; generated text is a reviewable suggestion, not an automatic replacement. Current form description/context and local timezone retained. Main AI/category/website workflows unchanged.
- Aura profile schema/context composition accepts full bounded child descriptions, retaining main truncation/limit; child retrieval does not silently cut the accepted description to 280 characters. Existing values are not rewritten.
- Files: `app/yullo/schemas/{spaces.py,forms/identity.py,inference.py}`, `app/yullo/services/{persistence/identity.py,spaces/quick_context.py}`, `app/orchestra/ai/prompts/yullo/{quick_description.py,composer.py}`; `ui/src/yullo/api/{spaces.ts,forms.ts}`, `forms/subspaces/Subspaces.tsx`, `forms/identity/IdentityForm.tsx`, `screens/identity/IdentityFormScreen.tsx`.
- Frontend production build/type-check, backend API/persistence/prompt imports and whitespace checks passed. No tests, live model calls, browser, database writes or deployment run. Live generation, boundary behavior and save/edit round trip remain unverified pending focused checks approval.

### Publication-readiness error diagnosis and feedback — 2026-11-14

- User reported repeated toggle-live 503s for local Space de3f17eb-52dc-4a9c-a920-6b907f23cd41. Read-only checks found valid setup, one ready source with published index, readiness=True and current status still private. Historical failure likely occurred during processing, but its exact old status was not captured. No publication/data write performed.
- Readiness now accepts ready_to_review only with a published/indexed source, consistent with current ingestion and canonical review boundaries; review candidates are not auto-approved. Existing readiness states and setup/ownership guards retained. Source query explicitly constrains same-Space rows.
- Not-ready returns actionable HTTP 409 instead of misleading infrastructure 503 and emits a safe status log. Dashboard displays publishing failures inline, scoped to the current Space; pending click guard remains.
- Files: `app/yullo/services/spaces/publication.py`, `ui/src/yullo/screens/SpaceDashboard.tsx`. Backend import, frontend type-check and whitespace checks passed. Existing publication tests not run pending approval; no new tests, browser, database writes or deployment. Retry Make live explicitly once checks pass; no readiness bypass implemented.

- Follow-up read-only check: reported Space de3f17eb-52dc-4a9c-a920-6b907f23cd41 now has Space.status=live, lifecycle_status=live and readiness=True with one ready source. User's subsequent publication succeeded; assistant performed no publish/write.
- Two older sibling subspaces ffd50a03-4173-44ce-9392-169e40005721 and 3cdf9617-9bc4-4add-8b46-c59ffb949847 remain draft/not-ready with preview_failed source. Prior live source retry approval block remains; no recovery job triggered.

### Repeat publication conflict — 2026-11-14

- Follow-up 500 diagnosis: read-only inspection found the reported Space back in draft, context_version=published_version=6, and an existing publication event for that exact version. Identity response construction succeeds. The previous live snapshot did not establish that subsequent publication attempts succeeded.
- Publishing again inserted the same unique (space_id, dedupe_key), causing a database conflict. Reused the existing PostgreSQL conflict-safe insert pattern, ignoring only that precise duplicate event. Other database failures still propagate; readiness, ownership and transaction behavior retained.
- File: `app/yullo/services/spaces/publication.py`. Backend import and diff whitespace checks passed. No user data changed, browser used, tests run or deployment performed. End-to-end retry remains unverified; existing publication tests await user approval.

### Space dashboard cover — 2026-11-14

- Approved: display the existing uploaded image above the Space title. Reused identity.logo_url; no extra storage, upload field or backend change.
- Responsive bounded cover (160px mobile / 192px larger screens) uses object-contain to preserve the whole image and its proportions for portrait, square and landscape uploads. Theme surface fills unused space; existing theme border and rounded corners retained. Missing or failed images leave no cover box.
- File: `ui/src/yullo/screens/SpaceDashboard.tsx`. TypeScript check and diff whitespace check passed. No browser, tests, data writes or deployment; rendered appearance remains unverified.

### Image-inspired subspace appearance — approved 2026-11-14

Goal: responsive image/title header without letterboxed whitespace; one saved appearance for dashboard accents, Studio preview and public chatbot.

- [x] Replace wide dashboard cover with intrinsic-ratio bounded artwork beside title on desktop / above on mobile. Keep whole image, hide failed images.
- [x] Extend existing presentation JSON and frontend schema with optional validated hex accent; derive readable text/button colors in existing themeTokens. No new table or palette store. Dashboard reads saved presentation through identity, retains interface light/dark setting.
- [x] Extend existing appearance assistant and dedicated prompt with same-Space type/description and bounded image context from uploaded cover or selected Studio asset. Reuse configured provider fallback. Suggestions remain previewable and explicitly saved; manual preset/custom-color controls remain available.
- [x] Reuse uploaded cover as hero fallback in existing Studio/public renderer; fit images without cropping, without duplicating the hero renderer.
- [x] Verify frontend type/build and backend imports; inspect diff. Ask before tests/live model calls. Record verification and remaining limits here. No deployment authorized.

Implementation: optional `accentColor` remains in existing appearance JSON (no migration); presets and custom accents share one contrast resolver. Resetting a preset clears the custom override. Yullo preset/swatch uses #FFFC00. Identity response reuses the canonical appearance parser and Studio Save invalidates its cache. Header accents apply to subspaces only and do not replace interface light/dark colors. Foreground hero fallback uses the existing cover for side-image/image-background layouts; centered main Space identity stays unchanged. Chat send control uses accent contrast rather than link ink.

Existing appearance recommendation/command endpoints now supply type/name/description plus a maximum 768px raster thumbnail from selected same-Space active Studio asset or inline uploaded cover. Uses existing byte/pixel limits/storage/provider fallback, validates returned hero asset IDs, and keeps prompts in the existing prompt directory. No arbitrary remote URL fetch; URL-only or unsupported images fall back to text context. Configurable via `YULLO_APPEARANCE_ASSISTANT_IMAGE_ENABLED`; no image or content logging. No new endpoint, service, upload field or image copy persisted.

Files: `schemas/appearance.py`, `schemas/forms/identity.py`, `services/persistence/identity.py`, `config/appearance.py`, existing `appearance_preview/generate_appearance_suggestions.py` and `prompts/yullo/appearance.py`; frontend `api/forms.ts`, `SpaceDashboard.tsx`, existing appearance schema/themeTokens/AccentPicker/AppearanceInspector/AuraDesigner/SuggestionChips/AppearanceScreen/styles, public experience/AuraIntro/AuraComposer; `.env.example`, `DESIGN.md`.

Verification: frontend production build and subsequent TypeScript check passed; backend identity/appearance/public API imports and diff whitespace check passed. No tests, browser, live model request, saved appearance changes or deployment. Pending with approval: existing focused tests, live multimodal suggestion and visual/save round trip. To apply an image-derived look: Studio → Recommend an appearance (or Match my cover and content) → review preview → Save.

### Automatic artwork tint correction — 2026-11-14

- Follow-up approved gradient: header now uses a clearer 125° three-stop fade (28% artwork color → 12% → theme surface). Reuses the same derived/saved accent and surface tokens; no new palette, animation or setting. Whitespace check passed; rendered result not browser-verified.

- Screenshot showed global yellow fallback clashing with the red poster before Studio customization. Replaced that fallback with one shared local image-color hook (32×32 sample, saturated hue grouping, ignores transparent/neutral pixels). No model call or Save required for this default visual adaptation. Stale image samples are ignored on navigation; unreadable/CORS-restricted/grayscale images fall back to neutral instead of yellow.
- Dashboard subspace header uses a restrained image-colored gradient and border; removed description card's bright top stripe. Public link stays on one truncated line with full native title. Actual image proportions and interface light/dark mode retained.
- Shared hook also feeds Studio's existing public renderer and public chatbot for uncustomized subspaces. A derived isSubspace flag is projected by existing appearance/public responses; no new database field. Main Spaces keep their defaults. Saved owner/Aura choices and explicit custom colors override extraction; manual inspector changes mark owner provenance immediately so preview honors their choice.
- Files: new `appearance/hooks/useArtworkAccent.ts`; existing dashboard/public experience, appearance themeTokens/AppearanceScreen/PublicLinkPreview/API types, public Space type; backend appearance summary/public projection. Documentation updated. Frontend production build, backend appearance/public imports and whitespace check passed. No tests, browser, model calls, database writes or deployment; rendered red tint and cross-origin fallback remain unverified pending approved checks.

### Optional pricing and quick detail templates — 2026-11-14

- User authorized implementation: pricing initially unchecked; enabling shows fixed amount/currency, zero displays Free. No range/subscription/payment collection in this scope. Optional quick templates can be clicked or dragged into a detail area, edited and removed; custom labels/values supported, max eight. Keyboard/touch use the same add buttons, without a drag library.
- One shared DetailFields editor in quick-create and child Identity editing; one SubspaceInfo renderer in dashboard and existing public IdentityBlock, automatically shared by Studio preview. The editor uses existing accent/surface tokens. Native input validation plus shared frontend schema and authoritative backend models bound money/labels/values/unique IDs. Removing price clears amount/currency together.
- Canonical owner-authored page fields live in existing YulloConfig.settings.identity.subspace_fields, saved through current create/update/revision/owner transactions; main Space writes reject these fields. QuickSpaceContext carries creation/AI inputs but does not create a second persisted copy. Existing Offering amount/currency validation extracted into reusable PriceFields with unchanged validation behavior; no new table/migration or parallel pricing entity.
- Existing public Space/appearance summaries project this declared public profile content only for child Spaces; Aura profile reads the same current canonical values under existing Space live/authorization gates. No cross-Space context, automatic source approval or ingestion changes. Editing removes stale details from these consumers immediately through existing identity cache/revision flow.
- Files: existing entity payload/schema/identity services, public projection, appearance summary, Aura profile/composer; frontend Space/form/appearance/public types, create and Identity forms, dashboard/public IdentityBlock; new `forms/subspaces/{DetailFields,SubspaceInfo}.tsx`. No root artifacts or dependencies added.
- Verification: frontend TypeScript/production build, backend identity/appearance/public imports and whitespace check passed. No tests, browser, model requests, database writes or deployment. Pending approval: focused existing tests and create/edit/remove/public/Aura round trip. Broader subspace landing-page redesign remains separate from this pricing/detail-fields change.

### Content-first subspace public layout — approved 2026-11-14

- [x] Reuse one static-page detail projection for public endpoint and owner Studio summary; public/direct approved entities only, including booking links, event schedule and venue. Do not expose private setup fields in preview.
- [x] Add one subspace identity renderer inside existing AuraIntro identity section, preserving other sections, editing, chat/history and main Space layout. Type/title/short summary; complete artwork beside compact date/location/price/action panel; About read-more; existing custom details and type-relevant Aura prompts.
- [x] Remove poster-as-background treatment for subspaces, retain selected image-derived accent/background/theme controls through a restrained gradient. One primary booking/action; configured alternatives stay accessible. Mobile stacks content.
- [x] Verify TypeScript/build/backend imports and diff; ask before tests. No migrations, live model requests, user-data writes or deployment. Update completion evidence below.

Completed: `SubspaceLanding` replaces only the existing AuraIntro identity section for child Spaces. Type/title/summary, intrinsic-ratio artwork, compact date/time/location and canonical pricing/custom-detail panel, one primary configured action, secondary action links, and About read-more. Missing data produces no example values or empty cards. Existing AuraIntro sections/editor controls, prompts/composer, chat history, streaming and main Space rendering remain in place. Owner-configured prompts are carried into Studio; type-specific prompts fill only missing defaults.

Backend: moved the existing booking filter into `entities/presentation.py` and reused it from public API and Studio summary. Shared page projection applies approved public/direct entity and field rules, excluding private/Aura-only/on-request fields. Existing get_public_entities supplies Studio data; public endpoint reuses its already-loaded entities. Event schedule and referenced venue come only from eligible records. Subspaces may use configured booking/enquiry/external actions; main Space booking behavior retained. Existing `_public_booking_links` import alias remains compatible. No changes to entity visibility or saved user records.

Appearance: uploaded or selected artwork remains in the hero for subspaces; image-color gradients provide atmosphere without a full-page poster. Existing image background setting becomes Artwork tint in subspace Studio; light/dark, accents, typography and radii still use the shared resolver. Main Space backdrop behavior retained. Existing image sampler is reused for ambient artwork color while explicit saved action accents retain priority. Dedicated AI prompt now guides recommendations toward structured subspace heroes.

Files: public API, appearance summary/schema/service and existing appearance AI context/prompt; new `entities/presentation.py` and public `SubspaceLanding.tsx`; existing PublicSpaceExperience/AuraIntro, Studio preview/inspector/background picker, appearance/PublicSpace API types, DESIGN.md.

Verification: frontend production build plus subsequent TypeScript check; backend public/appearance API imports and whitespace check passed. No browser, tests, live model requests, database writes, migrations or deployment. Visual/mobile behavior and authenticated public/Studio round trip remain unverified. Focused existing tests await user approval.

### Appearance header nested public link — 2026-11-14

- Fixed AppearanceHeader's slug-only link to reuse existing useSpaceHierarchy/spaceBranch, matching Space dashboard and Identity editing. Both displayed URL and destination include all ancestor handles. Main Spaces retain their top-level path; child links wait for hierarchy instead of briefly showing a flat URL.
- File: `ui/src/yullo/screens/appearance/components/AppearanceHeader.tsx`. TypeScript and whitespace checks passed. No browser/tests/data writes/deployment; click-through remains unverified.

### Editable subspace presentation and shared actions — approved 2026-11-14

- [x] Make existing hero layout, content alignment and density control the shared subspace renderer; AI recommends the approved split default and users can override via current history/Save flow.
- [x] Reuse existing image picker/upload/storage for cover/alternate image selection; add optional hero visibility to existing JSON so None can actually hide the fallback cover. No new image store or table.
- [x] Fix and adopt existing YulloButton for Appearance action buttons and common form actions. Central token-based primary/outline/ghost/danger styles, #FFFC00 default primary and defined charcoal edge; replace competing local action paint rules. Preserve specialized radio/image selection controls and public page accent.
- [x] Check frontend build/type-check, backend imports and diff; no tests without approval, no database writes/model requests/deployment. Record remaining gaps.

Completed: default child presentation now selects the existing image_left/left alignment while main defaults stay unchanged. SubspaceLanding consumes hero layout (above/left/right), alignment and density rather than hardcoding them. Existing JSON accepts optional hero.visible; legacy configs remain supported. Uploaded-cover selection, hide/None, replace/select/upload and picker removal all update that same hero config with history/Save. Replacing an image preserves the chosen child layout. No duplicate asset store or migration. AI prompt/allowed values start from the standard structured preset and preserve unrequested visibility/layout choices.

Shared actions: adopted existing YulloButton instead of adding a new primitive. Styling now lives in tokens.css under data-variant/data-size; primary defaults to vivid #FFFC00 with charcoal edges, and shared outline/focus/loading/disabled/reduced-motion behavior. Converted Appearance toolbar, recommendation/command/chips, rebuild, image-picker footer, layout/section confirmations, inspector row actions and add-image action; common FormActions now reuses it across forms. Removed conflicting local Save/primary/cancel paint rules and unused SVG spinner styling. Specialized image/radio controls and public page booking links retain their semantics/presentation accent. Other pre-existing Yullo native action buttons have not been exhaustively migrated; use this component for future edits.

Files: existing appearance schema/defaults/public parser, appearance recommendation prompt/allowed values; hero frontend schema, SubspaceLanding/AuraIntro/PublicSpaceExperience, existing inspector/assets/picker wiring; YulloButton, tokens.css, FormActions and Appearance action consumers/CSS; DESIGN.md. No new dependencies or root artifacts.

Verification: TypeScript/production build, backend public/appearance API imports and diff whitespace checks passed. No tests, browser, live model calls, database writes or deployment. Interactive undo/redo/save, image hide/replace round trip and visual light/dark/accent QA remain unverified; existing focused tests await approval.

### Booking/map completion, readability and dynamic rebuild — 2026-11-14

- Existing quick-created event booking/schedule/venue records are private by default; no stored visibility changed. Reused BookingLinks/BookingForm inside Studio inspector with a compact layout, existing visitor-enabled toggle and shared YulloButton actions. Booking saves invalidate the appearance summary so the preview can reflect newly public links. No duplicated booking service or inferred private links.
- Public/direct venue projection now supplies permitted coordinates and remote flag. Subspace details reuse the thin LocationMapPreview for physical locations, with existing lazy Google Maps loader and directions fallback when unavailable. Map token fallbacks adapt to presentation/interface themes. Online locations do not show map placeholders.
- Improved top alignment and image/details proportions; descriptions up to 1,200 characters remain expanded. Body text uses primary text tokens, custom-detail labels no longer use opacity, and supporting light/dark tokens have stronger contrast. Declared supporting-text pairs measured 7.17:1 (light canvas) and 11.11:1 (dark surface); actual rendered gradient/map pairs not browser-verified.
- Initial setup keeps the standard preset. Explicit AI Rebuild receives current unsaved config via existing endpoint, uses distinct rebuild prompt instructions to reconsider composition, and returns a reviewable candidate. Unchanged appearance candidates are rejected; provider failure leaves current layout intact with an actionable error instead of silently presenting a fixed fallback as a rebuild. Initial fallback remains available. Existing validation, same-Space asset selection, provider fallback and Save/history flows preserved. Stale cross-Space rebuild responses are ignored.
- Files: existing page projection/DTO/types, SubspaceLanding/SubspaceInfo/LocationMapPreview/themeTokens; BookingLinks/BookingForm/inspector; rebuild request/API/client/AppearanceScreen and existing appearance suggestion service/prompt. Removed an unused duplicate context read. No migrations or new dependencies.
- Verification: frontend TypeScript and production build, backend public/appearance imports and diff whitespace checks passed. No tests, browser, live model requests, user-data writes or deployment. Pending approval: existing focused tests and live AI/maps/booking-publication visual round trip.

### Production Google sign-in diagnosis and auth-only release preparation — 2026-11-14

- Read-only deployed bundle/OpenAPI inspection confirmed production main c13f43cde66ebb9c015ca7bd05dc16ab15d074ca still ships a demo Google handler submitting hardcoded profile fields (not a Google token). Production provider endpoint returns 404. Current verified Google SDK/id_token flow exists only locally. No sign-in or account-creation request was made during diagnosis.
- Production frontend points at api.support247.chat while Yullo uses host-only SameSite=Lax cookies; this cross-site configuration can cause session loss after navigation. Existing Vercel /api proxy already targets that backend. Yullo production JSON transport now uses this same-origin proxy, and local Aura transport shares that origin; Support247 transport/environment remains unchanged. Dev overrides retained.
- Redirect now uses a cleaned-up mount timer independent of animation completion. Google success confirms /auth/me before updating UI/navigating and shows a readable cookie/session failure for 401. Backend verifies real Google ID tokens using existing provider/client utility; no demo fallback. This switches production's old yellow demo control to the existing real Google-rendered control when released; other auth styling stays unchanged.
- GitHub secret names show no GOOGLE_CLIENT_ID/YULLO_GOOGLE_CLIENT_ID configured; local Settings has an existing client. Prepared optional workflow passthrough for those secret names without writing secret values. Google Web client must permit https://yullo.co (and www if used); console configuration not verified.
- Prepared a nine-file auth-only patch against production main under `/tmp/yullo-google-auth-release/auth-only.patch`, with base SHA and changed-file manifest beside it. This excludes unrelated local subspace/AI changes. Patch dry-run against fetched production files and targeted backend compilation passed; google-auth already present in production requirements. Current frontend production build, backend auth imports and whitespace checks passed.
- No tests, browser, real Google login, secret writes, commit, push or deployment performed. Await explicit approval to configure the existing Google client in GitHub Secrets and deploy the auth-only change. Production remains unchanged; OAuth-origin eligibility and end-to-end sign-in must be verified after deployment.

- Booking visibility follow-up: read-only local inspection of all-out-on-mic-8c47881b found live Space, one active owner_confirmed booking with URL but is_public=False, and one private extracted candidate. Public projection returns zero booking buttons. Owner must enable the confirmed booking for visitors using the existing editor; no visibility/data write performed. Publishing the Space does not automatically publish private entities.

### Owner Studio preview of private bookings — 2026-11-14

- User clarified that a saved booking must appear in owner Studio even when private. This supersedes the earlier policy of making owner preview strictly identical to public booking visibility.
- Added previewBookingLinks only to authenticated/owner-checked AppearanceSpaceSummary. Reads same-Space active, approved owner/source-authoritative actions; unreviewed extracted candidates remain excluded. HTTPS/label normalization is shared with the unchanged public projection rather than duplicated.
- Existing SectionEditorContext carries owner-only metadata into SubspaceLanding. Studio merges saved links with public actions, deduplicates IDs, and marks private links as Studio preview only with instructions to enable visitor visibility. Public Space type/API/model context does not receive this metadata; public page still renders only public/direct links. No visibility writes or automatic publication.
- Files: existing entity presentation helper, appearance summary/schema/service, frontend appearance API type/SectionEditorContext/AppearanceScreen/SubspaceLanding and DESIGN.md. No new table/endpoint/provider or migration.
- Verification: frontend TypeScript/production build, backend public/appearance imports and whitespace checks passed. No tests, browser, model calls, database writes or deployment. Owner preview/public isolation and rendered label remain unverified in a browser; existing focused tests await approval.

### Compact subspace booking action — 2026-11-15

- Replaced the full-width booking strip with an intrinsic-width, 44px minimum-height action, compact radius/padding and stable icon. Grouped it at the bottom of the details panel with a separator only when metadata exists. Shortened the owner-only visibility note; configured label, URL, theme accent and visibility boundaries unchanged.
- File: `ui/src/yullo/screens/public/components/SubspaceLanding.tsx`, shared by Studio/public renderer. TypeScript and whitespace checks passed. No tests, browser or deployment; rendered result remains unverified.

### Full code push authorization and validation — 2026-11-15

- User explicitly requested pushing all pending code. Scope includes the accumulated tracked/untracked feature code, migrations, configuration and documentation. Main push triggers existing GitHub CI/VPS deployment and git-linked Vercel deployment; no manual production data/secret changes authorized or performed.
- Pre-push checks: frontend production build passed; full app.main import passed (51 routes); Alembic has a single head e2f3a4b5c6d7; diff whitespace passed. New six-migration chain remains intact. Existing credential-shaped value in tracked .env.example was cleared without modifying runtime .env. Ignored private environment files and temporary auth-release artifacts remain excluded.
- Fetched remote main: two earlier production commits (landing routing and yellow auth styling) must be preserved while integrating all local changes. No force push. Deployment checks, migration application and live behavior must be assessed separately from successful push.
- Production Google client configuration remains pending: GOOGLE_CLIENT_ID/YULLO_GOOGLE_CLIENT_ID are absent in GitHub Secrets. The new real sign-in flow will show an unavailable/provider fallback until configured. User's push request does not itself supply secret values or verify Google Cloud allowed origins.

- Push completed as e290e2dbe85c647886fd0c24c72ede55cd9d685a after rebasing onto remote main and resolving YulloAuth while retaining new layout/auth styling. Remote and local main matched; worktree was clean.
- Failed-workflow investigation: run 43628624876 failed backend unit tests (18 failed/372 passed) and frontend tests (4 failed/142 passed); API import, isolated migrations, frontend type-check and lint step passed. VPS deploy job was skipped. Vercel commit status separately reports successful deployment, so frontend/backend releases are currently out of sync.
- Frontend failures: three IdentityForm website tests lack QueryClientProvider after hierarchy hook introduction; interrupted-chat retry test still expects four sendMessage arguments, while current transport passes abort signal/account arguments too.
- Backend failures group into stale schema-message expectations, incomplete AsyncMock/namespace fixtures for settings/parent/disclosure/children checks, direct endpoint tests missing newly injected user/session dependencies, and one streaming completion/persistence assertion. Appearance settings query returns a dict in production; old fixtures return a namespace or unconfigured AsyncMock. Booking tests omit disclosure_mode; profile fixtures omit parent_space_id. Do not weaken authorization/review guards merely to satisfy old fixtures. Streaming persistence failure needs deeper verification before classifying it as fixture-only.
- Investigation only: no tests run, application changes, new commit, retry or deployment performed. Next: update existing test harnesses/contracts and investigate streaming failure, run isolated focused checks with approval, then rerun CI and verify backend deployment. Google client secret setup remains separately pending.

### CI regression fixes — authorized 2026-11-15

- Updated existing test fixtures/assertions to current contracts: dict-valued appearance settings queries vs ORM config records; hierarchy owner/child lookups; parent/disclosure metadata; explicit guest endpoint dependencies and runtime session arguments; QueryClientProvider in Identity form tests; chat abort/account parameters; expanded grounding-reference validation message. No assertions bypassed, tests skipped or application authorization/review behavior relaxed.
- Streaming persistence failure was an outdated DB mock: it supplied execute() data while canonical session authorization now reads scalar(). Added a valid legacy guest session fixture with explicit ownership/proof fields. Complete/incomplete response and two-commit/native-history publication assertions remain intact and pass.
- Location list test now stubs its external Maps child, avoiding an environment-dependent missing IntersectionObserver when a local Maps key is configured. This test continues to verify branch names, visibility and editing selection; no new test cases or live provider calls.
- Verification: focused 67 backend/9 frontend tests passed; full backend suite 390 passed; full frontend suite 146 passed across 31 files; TypeScript and print hygiene passed. All migrations applied successfully to a newly created local CI-only PostgreSQL database, then that database was removed. Application data unchanged. Pending: push this fix and confirm remote CI/deployment results. Google OAuth secret/origin setup remains separate.

### Upcoming events in main Space appearance — implemented 2026-11-15

- Approved scope: next three future published direct event subspaces below the main introduction, before Aura. Responsive cover/title/date/time/public-location cards open the nested event page. No events means no section. Subspace pages do not render this section.
- Reused `services/spaces/hierarchy.py:list_public_child_events` and its owner/product/lifecycle/entity/field disclosure checks. A main-page helper selects three upcoming records and supplies nested URLs; Studio and public API use the same typed projection. No copying event data, private sources or booking records into parent knowledge.
- Exact top-three selection scans all published direct children rather than using the tool's capped candidate subset. The existing Aura tool retains its configured candidate cap. This retains the existing per-child entity loading approach; a large event catalogue should receive batched entity loading/query-plan profiling before broad rollout.
- Added `upcoming_events` to appearance sections. Existing configs acquire the new section immediately after identity on read, without a database migration. Explicit visibility/order is retained. Existing emphasis ordering is preserved for other sections; the events section uses its configured position. Existing inspector show/hide/up/down controls are reused; AI layout suggestions recognize the new section but do not invent event cards.
- Changed backend: `app/yullo/schemas/appearance.py`, `services/spaces/hierarchy.py`, `services/persistence/appearance.py`, `api/public.py`, and `app/orchestra/ai/appearance_preview/generate_appearance_suggestions.py`.
- Changed frontend: `api/appearance.ts`, `services/aura/types.ts`, appearance `presentation/schema.ts`, `presentation/presentationResolver.ts`, `components/PublicLinkPreview.tsx`, `components/inspector/AppearanceInspector.tsx`, public `components/AuraIntro.tsx`, and new `components/UpcomingEvents.tsx`.
- Existing endpoints extended: owner GET `/api/v1/yullo/spaces/{space_id}/appearance` and public Space GET projections (including nested path resolver) return `upcomingEvents`. Existing appearance save handles the section visibility/order; no new endpoint/table.
- Verification: TypeScript check, frontend production build, Python AST/schema compatibility checks and diff whitespace passed. User explicitly selected static checks only: no test suite, browser or database integration run. Rendered visual/interaction and real-data behavior remain unverified. No commit/push/deployment performed for this feature.

### Beacon — proposal only, not implementation authorization (2026-11-15)

Purpose and scope:
- Optional geographic discoverability for a published subspace of any type, separate from publication and its public URL. Reach options: 5 km, 10 km, City, Country, Worldwide. Worldwide grants discovery eligibility, never a promise to message every user.
- First release extends existing Home Nearby discovery. Notifications, paid promotion, map clustering and impression analytics are later phases, not implicit requirements.
- Preserve ordinary Nearby behavior: Beacon candidates are an additional source; absence of a Beacon must not remove existing organic Space/event results. Deduplicate an event appearing from both sources and show a Beacon/reach label without claiming delivery counts.

Owner flow:
1. Subspace header has a Radio icon with `Beacon` tooltip, beside existing actions. Open the standard side drawer.
2. Choose reach. Nearby requires an explicit origin (event's own public venue or separately selected area); online posts/events may choose any target city/country or worldwide without a street address. Never inherit a company's address silently.
3. Choose expiry with existing date/time controls; show the time zone. Event end caps expiry if supplied; otherwise default to the event start, or a configured duration for undated/non-event items. Owner may shorten expiry.
4. Preview the canonical public card and reach summary, then Activate. Existing Beacon shows Update and Pause. Changes are hard saves; close does not activate anything.
5. Display active/paused/expired status. Expiry is determined on reads, so worker downtime cannot keep a Beacon visible. Unpublishing/archiving/removing the subspace from its hierarchy immediately makes it ineligible; restoring publication requires explicit owner reactivation.

Data design — proposed new isolated table, existing Space/entity schema unchanged:
- `yullo_space_beacons`: `space_id` primary key/FK to `yullo_spaces.space_id` (one per subspace, delete cascade), `state` (active/paused), `reach` enum, `origin_location_entity_id` optional same-Space reference, `target_area` validated JSON (coordinates, city/region identifiers, ISO country), `starts_at`, `expires_at`, `revision`, created/updated timestamps.
- Store targeting/configuration only; title, cover, description, pricing, venue and booking remain canonical Space/entity data. Do not duplicate them in Beacon rows. Saved target area is an explicit owner choice; edits to a venue must flag it for review rather than silently move a campaign.
- Validate same-Space location references, Yullo product/owner/subspace/live lifecycle, coordinate pairs/ranges, radius choice, country code and timezone-aware expiry. Concurrency uses expected revision; initial create handles duplicate submits transactionally via unique Space key. Reject stale changes with 409.
- For local/private targeting, do not expose the exact targeting coordinates or private address in the discovery response. Resolve display metadata independently through existing public/direct field projection.
- Migration: inspect current and applied Alembic head before adding one new revision in `alembic/versions/`; checks for enums/revision/expiry and indexes on reach/state/expiry/country/city. No existing applied migration rewrite. Country/city matching needs normalized IDs; text-only city names are ambiguous. 5/10 km can reuse Haversine initially with a bounding-box SQL prefilter; assess PostGIS only if measured scale warrants it.

Matching and eligibility:
- Nearby radius: viewer-selected/consented origin is within the Beacon's 5/10 km target circle. Missing coordinates cannot match radius; offer manual city/country selection.
- City: normalized city + country (and region where needed); Country: ISO country; Worldwide: no location required.
- Always filter active interval, current published Space and ancestors, current hierarchy, matching owner/product and canonical direct/public content BEFORE returning/ranking candidates. A paused/expired Beacon cannot appear from the Beacon source. Content may still appear organically under existing Nearby rules.
- Extend existing Nearby request scopes to country/worldwide and optional 5/10 radius selection, preserving current defaults. Do not treat every remote item as worldwide or every Beacon as nearby.
- Reuse existing distance utility, location consent and ranking. Merge sources using stable Space/event identity; distance and event time provide deterministic ordering. Add pagination before lifting current Nearby result limits. No cross-Space knowledge retrieval or Aura delegation.

Proposed backend files:
- NEW `app/yullo/models/space_beacon.py`: isolated SQLAlchemy model; register through existing model/bootstrap loading.
- NEW `app/yullo/schemas/beacon.py`: strict read/update DTOs, reach/target/expiry/revision validation.
- NEW `app/yullo/services/spaces/beacon.py`: canonical owner read/save/pause and public eligibility/matching helpers. All UI/background entry points call these helpers.
- NEW `app/yullo/api/beacon.py`: GET `/api/v1/yullo/spaces/{space_id}/beacon`, PUT same path with expected revision, POST `.../beacon/pause` with expected revision. Private responses `Cache-Control: no-store`. Reuse `app/core/rate_limit.py` with separate Yullo activation buckets; verify required abuse-limit behavior rather than assuming the current fail-open limiter is sufficient.
- UPDATE `app/main.py`: router/model registration as required by existing loading pattern.
- UPDATE `app/yullo/services/home/nearby/repository.py`: select eligible Beacon candidates using database prefilters and current public projections; keep organic loading intact.
- UPDATE `app/yullo/services/home/nearby/ranking.py`: reach matching, merge/dedup and deterministic ordering using existing distance utility.
- UPDATE `app/yullo/services/home/nearby/service.py` and `app/yullo/schemas/nearby.py`: explicit radius/country/worldwide scopes and cursor contract; keep location observations out of URL logs.
- UPDATE `app/yullo/api/home.py` only if response/pagination wiring needs it; reuse existing read-only POST `/home/nearby`.
- UPDATE `app/yullo/services/persistence/identity.py` and `services/spaces/hierarchy.py`: pause Beacon in the same transaction when unpublished/archived/detached/moved. Public reads also enforce lifecycle to avoid reliance on hooks alone.
- REUSE `app/yullo/models/user_location.py`, `services/home/nearby/user_location.py`, `schemas/user_location.py`: consented/fresh browsing origin; no second location store or inferred precise location.
- NEW one migration under `alembic/versions/`; extend `app/yullo/config/inference.py` or a focused validated config module for feature flag, allowed/default expiry, activation limits and query limits. Do not store geographic/model/provider behavior in prompts.

Proposed frontend files:
- NEW `ui/src/yullo/api/beacon.ts`: typed owner query/update/pause hooks using existing Yullo client, account+Space query keys and invalidation.
- NEW `ui/src/yullo/forms/beacon/BeaconForm.tsx`: existing side-drawer pattern, segmented reach, existing date/time/location controls, preview and primary action. Reuse YulloButton, IconTooltip and shared fields; no second modal framework.
- UPDATE `ui/src/yullo/screens/SpaceDashboard.tsx`: subspace-only entry, status and drawer; do not clutter main Space creation.
- UPDATE `ui/src/yullo/api/nearby.ts` and `components/home/Nearby.tsx`: reach filters, Beacon badge, public card/nested URL and pagination while preserving organic results.
- REUSE `ui/src/yullo/home/useNearbyLocation.ts`: existing permission/manual-area flow; country/worldwide must not demand precise browser location.
- UPDATE this Home plan with approved scope, actual files/endpoints/migration revision, checks and remaining rollout work.

Phases and verification required before rollout:
1. Agree expiry defaults, whether worldwide is available to all accounts, and abuse/reporting rules. Suggested initial default: all reach options in discovery, one Beacon per subspace, no outbound alerts.
2. Implement table/schema/service and owner drawer; run approved focused checks for ownership, stale revision/duplicate activate, location ownership, expiry/pause and publication lifecycle. Applied migration checked separately from migration creation.
3. Add matching to Nearby with boundary checks at 5/10 km, ambiguous city names, country/worldwide, no location, online/physical, private fields, organic dedup, nested URLs, mobile/theme/keyboard and query performance. Use isolated test data only.
4. Feature-flag rollout; monitor query latency and safe error counts. No fabricated reach/impression statistics.
5. Optional notifications are a separate approval: add opt-in subscriptions, channel consent/preferences, per-user frequency caps, durable outbox/delivery dedup, retries/unsubscribe, and expiry/publication checks at send time. Existing ingestion Celery infrastructure may host a separate named queue only after inspecting its lifecycle; no new broker is necessary, but the ingestion queue must not be repurposed or blocked. Existing Home product events are not themselves a notification delivery system.

### Beacon implementation — approved 2026-11-15

Goal: ship the manual Beacon flow and a distinct Beacons subsection inside existing Nearby; AI, notifications, paid reach and analytics are excluded.
Architecture: one isolated row per Yullo subspace; canonical public content stays in Space/entities. Owner APIs use the existing Yullo authentication/CSRF client. Matching reuses NearbyArea and distance_km, with the existing organic list unchanged.
Execution: inline in this session. Preserve pending Upcoming events edits. Static checks only; no new tests, test suite runs, application database writes, push or deployment without further authorization.

- [x] Inspect schema head/applied revision and existing owner/form/nearby contracts; add the isolated model and new migration without rewriting existing revisions.
- [x] Implement strict reach/target/expiry DTOs, owner locking/revision saves and pause. Validate ancestors and same-owner/product; reuse direct public projection, never copy knowledge.
- [x] Add owner GET/PUT/pause endpoints with no-store and existing auth/CSRF/rate limits. Keep activation idempotent via row revision plus Space lock.
- [x] Add read-only Beacon candidates to Nearby as a separate response collection; validate lifecycle/expiry on each read, honor reach, dedup within Beacon results and preserve organic loading/ranking.
- [x] Add shared-control drawer with reach chips, selected target/map, public card preview, expiry, status, Activate/Update/Pause and safe loading/error/conflict states. Reuse DateTimeField, location picker, IconTooltip and YulloButton.
- [x] Wire subspace header entry and the existing Nearby subsection with country/worldwide browsing available without geolocation. Reuse location consent, avoid persistent precise coordinates in query keys, keep stale-account responses isolated.
- [x] Pause through existing lifecycle transactions on unpublish/archive/hierarchy change and enforce ancestor eligibility on discovery reads.
- [x] Run TypeScript/build/Python syntax/import/migration SQL checks only; inspect complete diff and update status/remaining migration/integration checks. Do not claim runtime verification.

Implementation choices: default expiry 7 days capped by configured event end (or start when no end); require future expiry within configurable 30-day maximum. City matching uses case-normalized city + region + ISO country (manual input supported); disclose no exact targeting coordinates. One owner-selected area per Beacon; no company-location inheritance. Worldwide is discoverable to all Nearby viewers, with a manual country/city option for other reaches.

Beacon completion notes — 2026-11-15:
- Implemented the manual flow only. New `app/yullo/models/space_beacon.py`, `schemas/beacon.py`, `config/beacon.py`, `services/spaces/beacon.py`, `api/beacon.py`, and `services/home/nearby/beacons.py`; registered the router/model through existing loaders. Public card DTO lives in existing `schemas/nearby.py` to avoid a circular schema dependency.
- GET/PUT `/api/v1/yullo/spaces/{space_id}/beacon` and POST `.../beacon/pause` enforce authenticated Yullo subspace ownership, no-store, owner locking, expected revision, current publication/ancestor eligibility, same-Space reviewed physical origin and future bounded expiry. Existing CSRF transport/rate limiter reused. The Redis limiter retains its existing fail-open infrastructure behavior; one row per Space and server validation remain enforced independently.
- New migration `f3a4b5c6d7e8` follows `e2f3a4b5c6d7`. Local applied revision was read as `e2f3a4b5c6d7` before changes. New table has Space-extension cascade FK, optional origin entity FK with SET NULL, state/reach/revision checks and expiry index. No existing table columns or applied migration were changed. Migration SQL generated successfully offline; this migration has NOT been applied by this task.
- Radius uses existing great-circle distance, with a latitude SQL prefilter. City compares normalized city + country and region when specified; country compares ISO code; worldwide needs no location. Uses existing fresh/consented location or an explicit manual area, never guessed IP geography. City/country viewers with only GPS coordinates must select an area; no new reverse-geocoding provider is introduced.
- POST `/home/nearby` adds `beacons`, `beacons_available` and an optional `beacon_scope` filter, retaining the original organic `items` contract and ranking. Beacon reads use a savepoint and visible error status so an optional-feature/migration failure does not take down organic discovery. Public cards project canonical direct/public event/location fields and nested URL, never private targeting coordinates, exact target distance, source bodies or conversations. Ancestor cache is request-local and owner-keyed.
- New `ui/src/yullo/api/beacon.ts`, `forms/beacon/BeaconForm.tsx`, `forms/core/AreaField.tsx`, `components/home/Beacons.tsx`; updated dashboard header and existing Nearby component/API. Reused YulloButton, IconTooltip, DateTimeField (optional labels/helper text preserve existing defaults), GoogleLocationPicker/LocationSearchField, existing entity records and location provider. Drawer includes reach chips, target map/manual fallback, own-page location selection, expiry, preview, status, Activate/Update/Pause, conflict reload and disabled-state guidance. Theme variables and reduced-motion handling retained.
- Owner Beacon query/mutations and Nearby replies guard against stale account responses; query/manual form state is account-scoped. Viewer cards expire automatically and Nearby refreshes each minute. Existing organic items remain in the API; UI removes only duplicate Space/canonical-title cards already shown in Beacons, retaining distinct event items from the same Space.
- Unpublish/archive/hierarchy changes pause Beacon rows within the existing lifecycle transaction, including descendants. Unpublish now shares the existing owner hierarchy lock to prevent an activation/unpublication race. Republish does not reactivate paused rows. Missing optional table is handled without breaking existing lifecycle operations. Saved origin edits are flagged in the drawer; target coordinates are a fixed, explicit choice until the owner reselects and saves.
- Feature settings: `YULLO_BEACON_ENABLED` (true), `YULLO_BEACON_MAX_DAYS` (30), `YULLO_BEACON_DEFAULT_DAYS` (7), `YULLO_BEACON_MAX_RESULTS` (9), `YULLO_BEACON_ACTIVATION_LIMIT` (20/hour). Event expiry caps the duration to end time, or start when no end is configured. No AI prompts/tools, notifications, worker jobs, duplicated knowledge, paid promotion or invented reach statistics added.
- Static verification: frontend production build/TypeScript passed; changed Python AST/module imports and full app import passed; PostgreSQL table/JSON lookup/lifecycle CTE SQL compilation passed; offline migration SQL generation, print hygiene and diff whitespace passed. No test cases created, no test suite run, no browser/real-data flow verification, in line with the user's static-only preference.
- Pending before use: apply new migration through the approved deployment/local migration process; verify owner activate/update/pause, geographic boundaries, cross-owner/Space rejection, expiry and publication races against an isolated database and rendered light/dark/mobile UI when authorized. No commit, push or deployment performed.
- Scaling limit: result payload is capped at configured 9 cards and geographically prefiltered. Matching currently scans eligible candidate rows and loads their public projections using existing services. No cursor/pagination or large-catalogue query profiling was added; batch/profile this path before wide deployment. City names use normalized text plus region/country rather than a new global geographic-ID registry.

### Subspace type suggestions and custom labels — approved/implemented 2026-11-15

- Added one searchable Type field to subspace creation. Suggestions: Event, Post, Announcement, Service, Job, Project, Other, plus previously saved custom labels from the current account's existing hierarchy query. Selecting Other clears the field for a specific custom type; a non-empty type is required in the creation UI. Keyboard selection, custom Enter, Tab dismissal, focus, disabled controls and existing theme styling reuse CategoryCombobox rather than a second dropdown implementation.
- Extended CategoryCombobox with optional local suggestions/item label/autofocus. Subspace Type never calls the category suggestions API or writes custom names to the shared category store. Existing category lookup/default behavior remains available to category fields.
- Added optional `type_label` to create/quick-description/hierarchy contracts. Central backend resolver maps Event to event behavior; Post/Posting/Announcement to posting; other built-ins retain their existing routing; arbitrary custom names map to other. Whitespace is normalized and labels limited to 60 characters. Canonical classification remains the existing enum; no enum/table/migration changes for this feature.
- Stored one label at `YulloConfig.settings.identity.type_label`, separately from category, and reused one read helper in owner hierarchy/identity, public page, Studio summary and Beacon projection. Labels are not private-source content; published subspaces expose their chosen public classification label. Owner/product/Space boundaries remain enforced for writes and private hierarchy suggestions.
- Existing listing options now use the same searchable control with an explicit Save type action. Revision/owner locks retained; type changes update publication context through the existing finalizer. Actual parent/behavior changes pause Beacons as before; a label-only rename does not pause an active Beacon. Create retries reject a conflicting saved type label rather than losing it silently.
- Frontend page headings/listing badges/public subspace badge/Studio/Beacon cards use the display label, retaining canonical type checks for event scheduling. Description generation receives the label in its existing prompt context. Switching the creation form away from Event no longer submits stale hidden schedule/venue fields. Existing sources, extraction/review, booking and publishing pipelines remain intact.
- Backend files: `schemas/spaces.py`, `schemas/forms/identity.py`, `schemas/appearance.py`, `schemas/nearby.py`, `api/space_forms.py`, `api/public.py`, `services/persistence/identity.py`, `services/persistence/appearance.py`, `services/spaces/hierarchy.py`, `services/spaces/quick_context.py`, `services/home/nearby/beacons.py`.
- Frontend files: `forms/core/CategoryCombobox.tsx`, `forms/subspaces/Subspaces.tsx`, `forms/identity/IdentityForm.tsx`, `api/spaces.ts`, `api/forms.ts`, `api/beacon.ts`, `services/aura/types.ts`, `screens/SpaceDashboard.tsx`, `screens/public/components/SubspaceLanding.tsx`, `components/home/Beacons.tsx`.
- Static verification: frontend production build/TypeScript passed; changed Python syntax/module/full application imports and diff whitespace passed. No tests or browser checks run (user's static-only preference), no new tests created, no database writes, commit/push/deployment. Runtime creation/edit/reload/keyboard/mobile behavior remains unverified. Earlier Beacon migration f3a4b5c6d7e8 is still pending application; custom type labels themselves require no migration.

### Public source resources — approved/implemented 2026-11-15

- Added a per-source `Show as a public resource` checkbox in What Aura knows, with explicit whole-original disclosure copy. Independent of source learning enable/pause and extracted fact/entity review. PDFs/images/files/links open only on click; notes show only icon/title until clicked, then load into a readable text dialog. Nothing auto-expands or preloads note bodies.
- Added compact Resources section above Chat history in the existing chatbot sidebar. Existing chats, new-chat/account operations and focus containment remain. The note dialog portals inside the native sidebar dialog, preserving the top layer and presentation theme variables. Closing the sidebar clears the note; every note open/file/link GET revalidates access, with no-store responses. Resource list refreshes while open and closes a note if its resource is revoked/replaced.
- Sharing is bound to the selected `source_version`; replacement/reupload does not auto-share a new version. Owner updates require both source version and independent sharing revision, with owner/Space/source row locks. Source deletion cascades access settings. Share/unshare updates the existing publication context through the canonical finalizer, without indexing/approving/reprocessing source content.
- Found and avoided a revocation race: ingestion can rewrite source_metadata after a long-running job. Public sharing therefore uses a Yullo-only access-settings record, not an ingestion metadata flag. No source/file/content copy and no shared KnowledgeBaseItem columns changed. Source owner responses hydrate settings in one scoped query; a pending optional table does not break ordinary source listing.
- New model `app/yullo/models/source_resource.py` / table `yullo_source_resources`: one row keyed by canonical source ID, same-Space/source-KB composite FK with delete cascade, nullable shared_source_version and revision. New migration `f4b5c6d7e8f9` follows pending Beacon head `f3a4b5c6d7e8`. Local applied revision checked as e2f3a4b5c6d7 before creating this migration. SQL generated offline; migration NOT applied by this task.
- New service `app/yullo/services/sources/resources.py` handles access settings, scoped public listing and original source authorization. Public reads check live current Space and all same-owner/product live ancestors, active same-Space KB, current source version and explicit access setting. No parent/child resource aggregation. Existing branch helper moved unchanged from Beacon into `services/spaces/hierarchy.py` and reused by both features to avoid duplicate lifecycle checks.
- Owner PATCH `/api/v1/yullo/spaces/{space_id}/sources/{source_id}/public-resource` uses existing authenticated/CSRF infrastructure. Anonymous GET `/api/v1/yullo/public/spaces/{space_id}/resources` returns only id/title/kind/version-bound href; GET `.../resources/{source_id}?version=N` serves the specifically approved original. No raw blob keys, paths, source bodies, extracted facts or private sources are included in the listing.
- Files use existing blob materialization/streaming, validate the Space key prefix and disallow traversal; approved original must exist when sharing is enabled. Safe PDF/raster formats are signature-typed for inline viewing; unsupported/active file formats download as octet-stream. nosniff, sandbox and no-store headers applied. Links use validated HTTP(S) originals without embedded credentials; notes use original source text/blob, never the extracted preview as a surrogate original.
- Backend files: new source_resource model and migration; `schemas/knowledge.py`, `api/knowledge.py`, `api/public.py`, `schemas/yullo_onboarding.py`, `services/sources/service.py`, new resources service; shared live-branch helper relocation in hierarchy/Beacon services and model registration.
- Frontend files: new `api/resources.ts`, `components/PublicResourceToggle.tsx`, `screens/public/components/PublicResources.tsx`; source DTO, AuraKnowledgeScreen, ConversationSidebar, PublicHeader and PublicSpaceExperience wiring. Existing ingestion/source review behavior remains intact. Public resource requests do not use the owner/auth interceptors and are scoped by current Space; source updates remain owner-authorized.
- Static verification: frontend production build/TypeScript, changed Python syntax/resource routes/full application imports, offline migration SQL generation and diff whitespace passed. No test suite, new tests, browser or real-data access/revocation/race checks run (static-only preference). No database writes, commits, push or deployment performed. Before use: apply migration chain through f4b5c6d7e8f9 and verify upload/share/unshare/replacement/deletion, private/draft ancestors, Space isolation, native PDF/image viewing and sidebar focus/theme/mobile with authorized integration checks.

### Deployment repair/release — authorized 2026-11-15

- User requested fixing deployment. Latest pushed revision 8a96c444 had successful GitHub/Vercel deployments and live API/DB/Redis health; approved Upcoming events, Beacon, custom types and public resources were still local/unreleased. Release scope is these approved changes plus required deployment fixes, through existing CI/VPS/Vercel workflows.
- Deployment-required checks: 146 existing frontend tests passed. Disposable local PostgreSQL database upgraded from empty through f4b5c6d7e8f9 successfully, then 390 existing backend tests passed. One existing archive-test fixture needed a synchronous begin_nested factory returning an async context manager for the new Beacon savepoint; assertions and runtime authorization/lifecycle behavior unchanged. No new tests, skips or weakened checks. Disposable databases removed; application DB unchanged during preflight.
- Frontend production build/TypeScript, print hygiene, credential-pattern scan, diff whitespace, shell syntax, workflow/Compose YAML parsing and docker compose config validation passed. Remote main fetched and matched the local base; no force push required.
- Found production API lacked persistent mounts for source blobs/uploads/local Chroma index. Added host-backed directories under /var/lib/support247/api-data, api-uploads and api-chroma; explicit DATA_DIR/Chroma paths. New deploy/preserve-api-storage.sh stops the old API briefly only for the initial consistent copy, retains the old container/files, restores it if copying fails, refuses overwriting unexpected nonempty destinations and recognizes already-mounted deployments. The workflow switches to the new container immediately after copying and marks storage migration complete only after health succeeds. No data directories are deleted or emptied. On failed storage-copy stages, only the task-owned temporary staging directory is removed.
- Docker build context now excludes .data/uploads and additional environment files so local private files aren't baked into images. SSH command timeout increased to 20 minutes. PostgreSQL/Redis volumes and migration-before-restart order retained. No authentication secrets changed.
- Pending at commit time: push release, confirm remote CI, Vercel deployment, VPS migration/storage copy/restart and live API health/routes. Actual production migration and file-copy outcome must be reported from the deployment logs, separately from local checks.

Deployment outcome — 2026-11-15:
- Released commit 5b6826017c5219969d18b9e2cdebd08c9b82bcf4 to main without force push. GitHub run 43703214882 completed successfully: backend checks, frontend checks and VPS deployment all green; Vercel commit status also success.
- VPS logs confirm both migrations e2f3a4b5c6d7 -> f3a4b5c6d7e8 -> f4b5c6d7e8f9 were applied, original API files preserved before switching to durable host mounts, and API/database/Redis health passed after restart. The initial storage move caused a brief 502 during the deployment, then recovered.
- Direct https://api.support247.chat/api/v1/health and proxied https://yullo.co/api/v1/health both returned healthy with database and Redis connected. Live OpenAPI confirms Beacon owner, source-resource owner and public-resource listing routes are deployed. No authenticated/user-content smoke actions or live AI requests performed.
- This final outcome note is a local documentation update; the deployed code is 5b682601. No extra deployment was triggered merely to publish the completion log.

### Compact creation drawer with pinned action — implemented 2026-11-15

- User requested a shorter, serious creation form following their compact form reference, with Create event always visible. Kept the current side drawer and every field/capability. Moved Cancel/Create into a shrink-0 footer outside the only scrolling body, with theme surface/border and mobile safe-area padding; retained form submission/validation/loading guards and used the shared YulloButton primitive.
- Paired Type and Title at desktop drawer widths; narrow screens stack them. Reduced field gaps/header padding and overview starting size (3 rows / 88px), keeping resize and 4,000-character capacity. Removed repetitive type/AI-word-count helper copy without changing suggestion generation or custom type behavior.
- Added opt-in compact presentation to existing ImageField and GoogleLocationPicker; used only by the creation drawer. Compact image preview keeps artwork contained; regular image field defaults remain unchanged. Creation map height is 160px vs existing 260px; address selection/pin/geocoding remain available. Upload, URL image entry, schedules, AI tools, booking links, pricing and custom fields are retained.
- Files: ui/src/yullo/forms/subspaces/Subspaces.tsx, forms/core/ImageField.tsx, forms/GoogleLocationPicker.tsx. Shared creation layout applies consistently to Event/Post/Service/Other. No backend/schema/migration changes.
- Verification: TypeScript/frontend production build and diff whitespace checks passed. No tests/browser checks run, matching the user's existing static-only preference. Sticky behavior was verified structurally (footer is outside overflow body); rendered desktop/mobile/keyboard behavior remains unverified. No commit, push or deployment for this UI change.

### New event schedule default — implemented 2026-11-15

- New event creation pre-fills the local date and AM/PM time for now + 10 minutes, rounded up to a whole minute. Also initializes an untouched empty schedule when selecting Event through the Type dropdown. Uses the existing date-fns formatter and current DateTimeField/state; no second picker or backend behavior.
- Initializes per new drawer opening, not on render or an interval. Manual edits and explicit clearing are preserved; non-event forms retain empty schedules. Date rollover is handled by Date arithmetic and local formatting; existing save conversion to UTC remains.
- File: ui/src/yullo/forms/subspaces/Subspaces.tsx. Production frontend build/TypeScript and diff whitespace passed; no tests/browser checks run (existing static-only preference). Not committed, pushed or deployed.

### Hide Purpose for subspaces — approved/implemented 2026-11-15

- UI-only change: IdentityFormScreen passes an explicit isSubspace flag from the saved parent_space_id; IdentityForm omits only the Space Purpose section for subspaces. Main Space forms retain the existing section. No replacement Type section added.
- Required purpose value remains loaded from identity.purpose into form state and submitted as before. Schema validation, backend persistence, parent inheritance and all other form sections remain unchanged.
- Files: ui/src/yullo/forms/identity/IdentityForm.tsx and screens/identity/IdentityFormScreen.tsx. Frontend production build/TypeScript and diff whitespace checks passed. No tests/browser verification run (existing static-only preference). No commit/push/deployment. Prior pending compact-drawer/date-default edits preserved.

### Event presence uses event location — approved/implemented 2026-11-15

- Hidden Presence Type only for event subspaces; main Spaces and non-event subspaces retain their existing control/behavior. Event classification/link section uses appropriate copy and fills the available column. Existing hidden Purpose behavior remains intact.
- Identity read API now returns canonical space_type and derives event presence from its own linked, active, reviewed event/location entity; no parent-company inheritance. Canonical event identity takes priority, with unambiguous matching-title support for older records. Only legacy events without current venue records use their deterministic original saved form's explicit location_mode. An unspecified event is not assumed physical merely because is_remote is false; removed/inactive current links don't regain an old venue through the fallback.
- Event identity create/update no longer writes another presence value; the frontend omits the redundant field on event saves. Existing stored identity presence is left intact for compatibility but not used as the event's authority. No synchronization, backfill, new stored field, schema migration or deletion. Public event pages already derive their format from disclosure-safe event/location entities and remain unchanged; no private venue data added to public/Aura responses.
- Backend files: app/yullo/services/spaces/quick_context.py, services/persistence/identity.py, schemas/forms/identity.py. Frontend: api/forms.ts, forms/identity/IdentityForm.tsx, screens/identity/IdentityFormScreen.tsx. Previous pending UI/date-default edits preserved.
- Verification: frontend production build/TypeScript, changed Python syntax/module imports and diff whitespace passed. No tests/browser or live-data verification run (existing static-only preference). No commit/push/deployment.

### Local Beacon 503 and repeated requests — fixed 2026-11-15

- Reported localhost GET /spaces/de3f17eb-52dc-4a9c-a920-6b907f23cd41/beacon returned repeated 503s. Verified local DB localhost:5432/multiagent still at e2f3a4b5c6d7 with neither Beacon nor resource settings table. Production deployment migrations had not affected this separate local database.
- Applied the existing additive local migration chain e2f3a4b5c6d7 -> f3a4b5c6d7e8 -> f4b5c6d7e8f9. Both tables and applied head verified afterward. No source/Space/Beacon settings records edited and no production change.
- Read the reported Space via canonical read_beacon service after the upgrade: successful inactive response, no writes. HTTP browser/auth session path was not exercised; debug/Vite configuration points to backend 8001 using the same .env.
- Updated ui/src/yullo/api/beacon.ts: explicit BeaconState query type, no automatic retry or window-focus refetch, minute polling only after a successful response. Existing manual Try again and fresh-mount/reconnect recovery remain; owner/account isolation unchanged. This stops error polling without suppressing a real failure or bypassing authorization.
- Verification: local revision/table inspection and read-only canonical Beacon read passed; frontend production build/TypeScript and diff whitespace passed. No test suite or browser run. Existing pending UI/date/presence edits preserved; frontend retry change is local/uncommitted, not deployed.

### Compact Beacon targeting — approved/implemented 2026-11-15

- Replaced the default city/state/country input stack with one location search, a compact clickable/draggable map pin, and a read-only city/state/country summary from the existing Google geocoder. Manual AreaField is shown only when lookup fails or lacks required reach metadata. Same-Space reviewed physical locations can seed the pin; parent/company locations are not inherited.
- Reach choices are Nearby, City, Country and Worldwide. Nearby uses a 10–100 km slider and an accent-colored coverage circle that fits the map and reacts to theme changes. Worldwide omits location controls. Existing expiry, revision conflict recovery, pause and pinned activation footer remain. Stale map lookups are cancelled when a different search selection is made.
- Reused LocationSearchField, GoogleLocationPicker, AreaField, DateTimeField and YulloButton; no new SDK or parallel location service. Optional map radius/lookup callbacks preserve existing consumers. Frontend files: forms/beacon/BeaconForm.tsx, forms/GoogleLocationPicker.tsx, forms/googleLocationMaps.ts and api/beacon.ts.
- Canonical owner settings now support nearby + radius_km (10–100), validated server-side and persisted on the existing Beacon row. Nearby discovery uses each Beacon's saved radius for conservative SQL prefiltering and exact great-circle matching. Original organic Nearby results, publication checks, ownership/product boundaries, expiry and public disclosure rules remain unchanged; private targeting coordinates are not added to public cards. Legacy 5/10 km settings remain readable, and 5 km stays unchanged until the owner explicitly changes coverage.
- Backend files: config/beacon.py, schemas/beacon.py, schemas/nearby.py, models/space_beacon.py, services/spaces/beacon.py and services/home/nearby/beacons.py. Existing owner GET/PUT /spaces/{id}/beacon and Nearby endpoints extended, no new routes.
- Migration f5c6d7e8f9a0 follows f4b5c6d7e8f9: nullable radius_km and additive reach/radius constraints; no backfill or record edits. Applied to the local development database only after checking its applied revision. Production migration is pending. Downgrade refuses to silently discard configured coverage.
- Verification: frontend production build (including TypeScript), changed Python syntax/module imports and git diff --check passed. Existing bundle-size warning remains. Static checks only; no test suites or browser/map integration verification. No commit, push or deployment. Previous pending compact event/Purpose/presence/retry changes preserved.

### Beacon event-location suggestion — implemented 2026-11-15

- Removed the separate saved-location selector. The existing searchable Location field now places the current event venue first among saved suggestions, followed by other reviewed physical locations from this subspace, then Google suggestions. Selecting a saved suggestion uses its existing coordinates/address without a second Places lookup; users can search another address or drag the pin afterward.
- New Beacons prefill the event address rather than only city/state. Existing saved Beacon targets remain unchanged until edited. Only same-Space reviewed locations with coordinates are offered; no company-location inheritance or database writes added.
- Files: ui/src/yullo/forms/beacon/BeaconForm.tsx and forms/LocationSearchField.tsx. The shared field has an optional savedSuggestions prop; existing callers retain their behavior. Frontend production build/TypeScript and diff whitespace checks passed; no tests/browser checks. Not committed, pushed or deployed.

### Beacon city/country boundary highlight — implemented 2026-11-15

- Beacon search now requests city suggestions for Nearby/City and country suggestions for Country. Saved event-location suggestions, current selection and reach changes display city/state/country names (country only for Country) instead of street addresses. Same-Space event venue remains the first saved suggestion; matching saved display values are deduplicated. Underlying selected coordinates and server-side targeting are unchanged.
- Added focused forms/googleLocationBoundary.ts hook using the existing Google Maps loader/geocoder and actual LOCALITY/COUNTRY feature layers. Resolves the selected administrative place within the selected country, fits its viewport, fills/outlines only its place ID with the configured accent, updates colors with theme changes, and clears stale highlights on area/reach change or close. No bounding-box substitute, new provider, stored geometry or database/schema changes. Nearby retains the existing coverage circle.
- Google Cloud setup required: configure the deployed VITE_YULLO_GOOGLE_MAPS_MAP_ID as a vector map with LOCALITY and COUNTRY boundary layers enabled in its cloud map style. DEMO_MAP_ID or unavailable boundary coverage cannot provide fills; an inline notice explains unavailable highlighting while retaining the valid selection. Official reference: https://developers.google.com/maps/documentation/javascript/dds-boundaries/start . Cloud configuration was not modified or verified.
- Files: forms/beacon/BeaconForm.tsx, forms/LocationSearchField.tsx, forms/GoogleLocationPicker.tsx, forms/googleLocationMaps.ts and new forms/googleLocationBoundary.ts. Other form callers retain default address suggestions and no boundary behavior.
- Verification: frontend production build/TypeScript and git diff --check passed (existing bundle-size warning). Static checks only; browser/map integration and enabled-layer configuration remain unverified. No commit/push/deployment.

### Beacon default expiry — updated 2026-11-15

- New Beacon expiry defaults to now + 24 hours using the existing server-side default_days setting (changed from 7 to 1 in both validated configuration and environment fallback). Existing saved expiry dates and owner edits remain unchanged. Earlier event expiry/maximum duration still caps the initial value. Explicit YULLO_BEACON_DEFAULT_DAYS deployment overrides remain supported.
- File: app/yullo/config/beacon.py. Python syntax/module import and git diff --check passed. Static checks only; no tests/browser or database changes. Not deployed.

### Beacon signal motion and Worldwide map — implemented 2026-11-15

- Added three accent-colored rings expanding from a central Radio icon behind the Beacon summary. CSS uses only transform/opacity, decorative aria-hidden/pointer-events-none, stops within five seconds, and shows static rings for reduced-motion users. No perpetual motion or animation library added.
- Worldwide retains the same map instance, clears city/country highlighting and radius through existing props, hides the location pin, and fits full world bounds. Location search/manual targeting controls are hidden for this scope, while map navigation remains available. Clicking the map cannot change a Worldwide target; switching back restores the existing location/pin and appropriate coverage. Pending reverse-geocode responses are cancelled on scope changes and cannot leave activation blocked.
- Files: forms/beacon/BeaconForm.tsx, forms/GoogleLocationPicker.tsx, styles/tokens.css. Shared map gains an opt-in worldwide prop; other forms retain their behavior. No backend/database changes.
- Verification: frontend production build/TypeScript and diff whitespace checks passed (existing bundle-size warning). Static checks only; rendered animation/map navigation remain unverified. Not committed, pushed or deployed.

### Beacon eligibility notice — updated 2026-11-15

- Removed the requested publication/parent/event eligibility notice from BeaconForm.tsx. Feature-unavailable notice, disabled activation state and backend eligibility validation remain unchanged. Copy-only UI change; diff whitespace check passed. Not deployed.

### Beacon full initial 24-hour prefill — corrected 2026-11-15

- Removed event/maximum-expiry clamping from the default_expires_at response. With the existing one-day default, new forms now prefill both local date and time at now + 24 hours, even if the event cutoff is earlier. Saved expiries still load unchanged. Explicit default-days configuration remains supported.
- latest_expires_at, server-side save validation, publication checks and the UI latest-expiry hint/validation remain unchanged. If the event cutoff is sooner, the owner must select a permitted expiry before activation. This supersedes the prior note saying the initial value was capped.
- File: app/yullo/services/spaces/beacon.py. Python syntax/module imports and diff whitespace passed. Static checks only; no tests/browser/data writes/deployment.

### Green Beacon radar illustration — implemented 2026-11-15

- Upgraded the existing Beacon summary illustration to semantic green radar: rotating conic sweep, static range circles, signal blips, central Radio icon and expanding rings. Uses darker green in light themes and brighter green in dark themes; other controls keep the configured accent.
- Replays on the activation/update process/status transition; existing text remains the authority for actual active/paused state. Decorative, aria-hidden and non-interactive. CSS transform/opacity motion stops in under five seconds; reduced motion keeps a still radar with spaced rings. No new component/library or backend changes.
- Files: ui/src/yullo/forms/beacon/BeaconForm.tsx and styles/tokens.css. Production build/TypeScript and diff whitespace passed (existing bundle warning). Static checks only; rendered motion remains unverified. Not committed, pushed or deployed.

### Beacon radar visual refinement — implemented 2026-11-15

- Replaced the oversized background decoration with a compact, contained radar instrument beside the title: deep green display, fine concentric range rings, crosshair, bearing ticks, narrow rotating sweep and two echoes timed to the sweep position. Neutral summary surface, separate text/artwork columns and smaller retained cover thumbnail improve legibility without text overlap.
- Removed superseded ripple/icon CSS instead of layering another animation. SVG geometry remains fixed; CSS animates transform/opacity only. Two 2.4-second scans replay on process/status change, then rest. Reduced motion retains a still radar. Decorative echoes do not represent measured people/reach; saved status text remains authoritative.
- Files: forms/beacon/BeaconForm.tsx and styles/tokens.css. Frontend production build/TypeScript and diff whitespace passed; old radar selectors have no remaining references. Static checks only; visual rendering remains unverified. Not committed, pushed or deployed.

### Beacon radius placement — updated 2026-11-15

- Moved the existing Nearby radius control above Choose your area in BeaconForm.tsx. Slider state, map coverage and legacy radius behavior unchanged. Static TypeScript/whitespace checks only; not deployed.

### Clearer price currency selection — updated 2026-11-15

- Existing shared DetailFields already saved amount + ISO currency together in create and edit flows. Improved its currency dropdown to show localized full currency names with codes and widened it to half the pricing row (stacked on narrow screens). Preserves saved currencies outside the preset list. No second currency field, conversion logic, backend/schema or data changes.
- File: ui/src/yullo/forms/subspaces/DetailFields.tsx. Frontend production build/TypeScript and diff whitespace checks passed; static checks only. Not deployed.

### Location-based event currency default — implemented 2026-11-15

- Event creation retains the selected Google venue/map country's code in temporary form state and passes it to the shared pricing fields. Enabling pricing uses that country's currency; later country changes update the automatic default. Explicit currency selections and already-saved prices are never automatically overwritten. Price amount remains unchanged (no currency conversion).
- Reused the same currency field and persisted SubspaceFields payload; no duplicate stored location/currency, backend service or migration. Country is taken only from this form's selected physical location, not the parent company, browser locale or Beacon target. Clearing/retyping the location invalidates the country suggestion; online/unspecified locations keep the existing editable fallback. Unknown/multiple-current-currency countries are not guessed.
- Added config/currencies.ts with a compact country/currency mapping derived from official Unicode CLDR 49 currencyData as of 2026-11-15, retaining its Unicode v3 license. Current tender currencies populate the existing selector, including countries beyond its earlier nine presets. Source: https://github.com/unicode-org/cldr-json/blob/main/cldr-json/cldr-core/supplemental/currencyData.json . No new dependency/runtime requests/geolocation prompt.
- Files: ui/src/yullo/forms/subspaces/Subspaces.tsx, forms/subspaces/DetailFields.tsx and config/currencies.ts. Frontend production build/TypeScript and diff whitespace passed (existing bundle-size warning). Static checks only; no tests/browser/data writes. Not committed, pushed or deployed.

### Landing mobile fixes and Explore apps — implemented 2026-11-15

- Kept the existing landing sections; placed the sticky header in document flow, narrowed mobile branding/CTA, made claim buttons visible through scoped public accent variables, added anchor offsets, keyboard focus/skip link and reduced-motion handling. Reused the existing PNG with verified alpha transparency for logos. Headline: “Let people connect with what makes you, you.”
- All claim CTAs now enter Yullo auth. Replaced fabricated handle availability with the real API, loading/error feedback, stale-response protection and a sign-in continuation. Public handle validation now follows the canonical 3–50 character format and returns 503 on database failure instead of falsely claiming availability. A selected handle is carried into the existing creation screen and retained when entering a name. After claim sign-in, existing drafts resume in their identity editor; only a confirmed absence of a draft enters the existing new-Space flow. Normal sign-in/chat-return flows remain unchanged.
- Added `/yullo/explore`: responsive app icon grid with debounced name/@handle search, URL query persistence, keyboard navigation, pagination, missing-image fallback and loading/empty/error/retry states. Icons open the canonical public Space chatbot URLs, including nested paths. User confirmed this launcher interpretation. No fake app entries or separate knowledge/search index.
- Added GET `/api/v1/yullo/public/directory` with bounded, validated search/cursor/limit and an explicit minimal response schema. Reads existing Yullo identities only; requires active/live Space and Yullo lifecycle plus canonical live same-owner ancestors. No private sources, conversations, inferred content or credentials are searched or returned. Request-local ancestor cache and no-store responses; no database migration or durable data writes.
- Added Yullo-owned About, Manifesto, Contact, Privacy and Terms pages under `/yullo/*`; contact uses user-confirmed `hello@yullo.co`. Footer and auth legal links use these routes. Existing `/about`, `/what-we-do`, `/contact`, `/privacy` and `/terms` aliases select Yullo content on Yullo hosts; Support247 host behavior stays intact. Removed generic social-network homepage placeholders. Scoped styles use `.yullo-marketing` to avoid changing the existing public-chat `.yullo-public` renderer. Central SEO handles the new pages/headline; favicon remains owned by RouteSeo.
- Backend files: `app/yullo/api/public.py`, new `schemas/directory.py`, new `services/spaces/directory.py`, `app/api/v1/yullo_auth.py`.
- Frontend files: `ui/src/App.tsx`, `lib/RouteSeo.tsx`; Yullo `config/index.ts`, new `config/publicPages.ts`, new `api/directory.ts`, new `styles/public.css`, new `components/YulloPublicLayout.tsx`; existing Header/Hero/Footer/ClaimHandle/FinalCTA, `components/auth/AuthPanel.tsx`; Landing/Auth/NewSpace screens, new Explore/Info screens.
- Verification: production frontend build and TypeScript passed; focused ESLint and git whitespace checks passed. Python syntax and API/schema imports passed (shell DEBUG=release needed a command-local DEBUG=false override). Read-only local API requests verified 200/no-store/minimal fields, page bounds/disjoint cursors, @handle search, empty search, one canonical public chatbot target, and invalid-handle rejection. No credentials, source bodies or returned Space identities were logged in the task output.
- Pending: actual narrow-screen/keyboard visual review and authenticated end-to-end claim flow; browser host was unavailable and native Chrome access was not approved. User explicitly chose to skip existing public-chat regression tests on 2026-11-15; no tests were added or run. No production verification, commit, push or deployment. Pre-existing Beacon/location/currency edits and migration were preserved.

### Landing button color — updated 2026-11-15

- Main landing CTAs (header claim, hero claim/Explore apps, handle check/claim and final claim/Explore apps) now use Snapchat yellow `#FFFC00` with black text/icons and a 1px black border. Shared scoped `.yullo-cta` styling keeps existing sizes, routing and interactions. Other surfaces retain their palette.
- Files: `ui/src/yullo/styles/public.css` and `components/YulloHeader.tsx`, `YulloHero.tsx`, `YulloClaimHandle.tsx`, `YulloFinalCTA.tsx`.
- Production frontend build/TypeScript and diff whitespace checks passed; existing bundle-size warning remains. Tests skipped per user instruction; visual browser review remains unverified. Not committed, pushed or deployed.

### Auth back navigation — implemented 2026-11-15

- The auth screen previously displayed a back link only for chat-return sign-ins. Added a visible Back to Yullo link above the auth controls on mobile and desktop, using Snapchat yellow, black border and a left arrow. It returns to `/yullo` locally or `/` on Yullo hosts. Existing validated Back to chat destination remains intact for chat-return sign-ins. Auth and claim actions are unchanged.
- File: `ui/src/yullo/screens/YulloAuth.tsx`. TypeScript, focused ESLint and diff whitespace checks passed. Tests remain skipped per user instruction; rendered browser behavior unverified. Not deployed.

### Lighter auth background — updated 2026-11-15

- Lightened the desktop brand panel and mobile brand strip from `#F8FAFD` to near-white `#FDFEFF`; reduced the decorative network canvas to 25% opacity for clearer text. Keeps the network animation, logo, auth controls and routing intact.
- Files: `ui/src/yullo/components/auth/AuthBrandPanel.tsx`, `AuthBrandNetwork.tsx`, `screens/YulloAuth.tsx`. Production build/TypeScript and diff whitespace checks passed (existing bundle-size warning). Tests remain skipped; visual browser review unverified. Not deployed.

### Landing background clarity from screenshot — fixed 2026-11-15

- Screenshot identifies the landing How it works section, rather than auth. The visible purple gradient matches the shared dark body background. The shared root is a viewport-height flex column; added scoped `flex-shrink: 0`, an explicit opaque `#F9FBFF` background/text color and stacking isolation to `.yullo-marketing` so its light surface extends with its full content. Shared Support247/dashboard theme settings remain untouched.
- Faded the landing canvas network from 90% to 25% opacity and changed the “And then you waited.” heading line from slate-400 to slate-600. Network animation and section interactions remain intact.
- Files: `ui/src/yullo/styles/public.css`, `components/YulloCanvasNetwork.tsx`, `components/YulloOldVsNew.tsx`. Production build/TypeScript and diff whitespace checks passed (existing bundle-size warning). Tests skipped per prior instruction. Browser rendering remains unverified; no deployment.

### Landing network visibility — adjusted 2026-11-15

- Kept the full-page light background and darker heading. Restored the network canvas to 75% opacity, deepened its cyan/blue/violet/gold colors for light surfaces, strengthened line opacity/width and node opacity, and raised the quiet scroll phase from 0.12 to 0.45 so the graph stays visible behind the text. Preserved hover responses, pulses, scroll phases, counts and reduced-motion handling.
- File: `ui/src/yullo/components/YulloCanvasNetwork.tsx`. Production build/TypeScript and diff whitespace checks passed (existing bundle-size warning). Tests remain skipped per user instruction; visual browser review remains unverified. Not deployed.

### Landing network motion — implemented 2026-11-15

- Added gentle node drift (4–11px, 14–23 second horizontal/18–23 second vertical cycles), 6-second radius breathing, staggered 3.6-second expanding rings on anchor nodes and 1.4–2 second traveling pulses with short trails along actual graph connections. Fine pointers attract nearby nodes slightly and retain hover highlights with approximately 160ms following; touch input does not trigger hover movement. Marketing purpose: explain a connected, active network while leaving reading space quiet. Existing light background, node colors/opacity, node counts and scroll-dependent visibility/finale convergence remain.
- Reused the existing canvas and requestAnimationFrame loop with elapsed-time movement rather than frame-dependent speeds. Bounded simultaneous pulses (2 mobile/4 desktop); pause while the document is hidden and resume without jumping. Rebase node anchors on resize and cap canvas pixel ratio at 2 for sharper lines. Reduced motion now retains a still graph, including live preference changes, instead of hiding the canvas. Cleanup removes frames and all listeners. No new library or React animation-state updates.
- File: `ui/src/yullo/components/YulloCanvasNetwork.tsx`. Production build/TypeScript, focused ESLint and diff whitespace checks passed (existing bundle-size warning). Tests remain skipped per user instruction. Browser playback, motion feel and real-device performance remain unverified; not deployed.

### Snapchat yellow and selected-card contrast — fixed 2026-11-15

- Screenshot identified the pale subtitle on the selected customer situation card. Selected titles/subtitles and indicator now use the dark accent foreground, with a black border; inactive subtitles and showcase labels use readable slate-600. Added aria-pressed to expose the existing selected state. Fixed similarly faint text/icons on other yellow Aura/How it works panels, while retaining light text inside their dark inset card.
- Changed the shared public accent and brand yellow to Snapchat `#FFFC00`, plus hardcoded yellow foreground accents in Hero, OldVsNew, AuraInteractive, Differentiator, NetworkGraph, UseCases, FinalCTA and PublicLayout. Yellow depth token now uses a pale version of the same yellow instead of orange/gold. Buttons, selected cards and primary illustration accents now agree. Decorative canvas colors/motion remain unchanged.
- Files: `ui/src/yullo/styles/public.css`, `config/index.ts` and the listed Yullo landing components. Production build/TypeScript, focused ESLint and diff whitespace checks passed (existing bundle-size warning); selected text/background contrast calculates to 16.21:1. No old `#FFDA2D`/`#F6B91A` values remain in the landing components or shared public palette. Tests remain skipped; new browser rendering unverified. Not deployed.

### Beacon entry button gradient/glow — implemented 2026-11-15

- Styled only the existing Beacon entry button with a green/mint-to-cyan gradient blended into the theme surface, a soft green halo and stronger active/hover glow. Dark themes use a lighter readable green icon; the existing tooltip, 44px target, active marker and configured-accent keyboard focus remain. No perpetual animation; hover transitions respect reduced motion and pointer capabilities.
- Files: forms/beacon/BeaconForm.tsx and styles/tokens.css. Static frontend TypeScript/whitespace checks passed; visual rendering unverified. No backend/data changes or deployment.

### Rainbow Beacon button refinement — implemented 2026-11-15

- Replaced the green/cyan treatment with a full-spectrum conic-gradient border and blurred rainbow halo. An opaque theme-surface face keeps the Radio icon readable, with a subtle configured-accent tint; active/hover increases halo visibility. Scoped pseudo-elements are non-interactive, no perpetual animation, reduced-motion respected. Existing tooltip, status dot, keyboard focus and 44px target retained.
- File: ui/src/yullo/styles/tokens.css. Frontend production build and diff whitespace passed; static checks only, visual rendering remains unverified. Not deployed.

### Deployment follow-up — 2026-11-15

- Pushed Beacon rainbow button changes as 94044e1a. Found prior main deployment a42655d8 blocked by test_get_identity_success: its unpersisted YulloSpace fixture omitted space_type, so SQLAlchemy's insert/server default had not run and the new IdentityFormResponse enum rejected None. Updated that existing fixture to explicit space_type="space" matching the database contract. No production behavior or test coverage removed; no new tests.
- Frontend production build and diff whitespace passed locally. Existing GitHub CI runs unit suites in its isolated CI database; no local test/database writes. Deployment workflow/commit statuses monitored after push.

### Production deployment verified — 2026-11-16 IST

- Application commits 94044e1a (rainbow Beacon button) and ed63e815 (existing identity fixture correction) pushed to main. GitHub workflow 43747072066 succeeded: backend tests/print hygiene, frontend checks/tests, VPS build/restart. Superseded run 43746981794 cancelled. Run: https://github.com/akhilsahu/support_triage/actions/runs/43747072066 .
- Vercel status succeeded for ed63e815; the public Yullo auth page returned 200 and its loaded CSS was verified to include the rainbow Beacon rules. Cloudflare Workers check also succeeded.
- VPS logs confirm migration f4b5c6d7e8f9 -> f5c6d7e8f9a0 applied and API/database/Redis healthy after restart. Both https://api.support247.chat/api/v1/health and https://yullo.co/api/v1/health returned 200/healthy afterward. No manual production data edits.
- Earlier pending Beacon/form/currency changes in a42655d8 are now included in this successful VPS deployment. Google Cloud boundary-layer enablement and interactive visual/map checks remain unverified; no browser used. This follow-up documentation records the verified application deployment and does not require another API restart.

### Explicit Explore discovery opt-in — implemented 2026-11-16

- Added Show in Explore apps checkbox to the existing identity edit form for both main Spaces and subspaces. Each page controls itself independently; no parent inheritance. Defaults off, including existing items with no saved flag. Generic page copy avoids implying changes to the parent. Frontend schema/reset/API payload preserve the value through the existing save flow.
- Reused yullo_configs.settings.identity.explore_discovery with strict boolean owner update validation, existing owner/product checks, row locks, expected_revision and canonical mutation finalization. Identity read defaults missing/non-boolean flags to false. No new table, migration, duplicated setting or new endpoint.
- Public directory query now joins the existing configuration and requires JSON boolean true before search/cursor/limit. Missing config, missing/null/false/string values are excluded. Existing live status, active product boundary and live same-owner ancestor checks remain. Parent discovery need not be enabled for an independently opted-in child, but the ancestor chain must remain publicly live. Current no-store API behavior retained.
- This intentionally removes existing published items from Explore until the owner enables the flag. Direct public links, organic Nearby, Beacon discovery, knowledge, tools and conversations remain unchanged. Updated public privacy copy to explain opt-in discovery.
- Backend: schemas/forms/identity.py, services/persistence/identity.py and services/spaces/directory.py. Frontend: api/forms.ts, forms/identity/IdentityForm.tsx, screens/identity/IdentityFormScreen.tsx and config/publicPages.ts. Existing GET/PUT /spaces/{id}/forms/identity and GET /public/directory extended.
- Verification: frontend production build/TypeScript, changed Python syntax/module imports, PostgreSQL filter compilation and git diff --check passed. Static checks only; no tests/browser/database writes or integration verification. Not committed, pushed or deployed.

### Header App discovery control — implemented 2026-11-16

- Added App discovery switch below the public link/status in the SpaceDashboard title area for both Spaces and subspaces, using the empty area alongside the cover. Includes concise helper text and a focusable info tooltip describing Explore eligibility, off-state behavior, direct public links and independent subspace settings.
- Saves immediately through the same identity update endpoint/flag/revision as the edit form; no duplicate setting or endpoint. Cache refresh keeps both views consistent and invalidates Explore results. Pending state prevents repeated or concurrent visibility writes, shows saving feedback, and failures show inline recovery text; revision conflicts refresh the saved identity before retry. No optimistic success state.
- Account ID is captured and checked before requests/response handling, and forwarded through the existing X-Yullo-Chat-Account contract using an optional formsApi.updateIdentity argument. Other callers remain compatible. Switch has semantic role/checked/label/description, 44px target, configured-accent state/focus and reduced-motion-aware thumb transition.
- Files: ui/src/yullo/screens/SpaceDashboard.tsx and api/forms.ts. Frontend production build/TypeScript and git diff --check passed (existing bundle-size warning). Static checks only; rendered/keyboard/network behavior unverified. Previous pending Explore backend/form changes preserved. Not committed, pushed or deployed.

### Rich subspace preview details — implemented 2026-11-16

- Added a labeled details section in the existing SubspaceLanding renderer with responsive date/start-time rows, configured end time, venue/link and compact map, pricing label, existing custom details and booking/action controls. AM/PM and displayed local timezone remain explicit. Missing values are omitted; no inferred dates, venue details, pricing, audience metrics or AI-generated facts. Existing artwork layout controls, theme/accent, long description and action sizing remain.
- Root cause: quick-form event/location records default private, while Studio passed only the public-safe projection. Extended the existing owner-authorized appearance entity query to include current-Space approved event/location records alongside actions. Added previewPageDetails only to the authenticated appearance summary, carried only through SectionEditorContext. Studio can display saved private details with per-field Private markers and a clear Studio-only notice. Public data takes priority; venue metadata is chosen as a unit to avoid mixing public addresses with private coordinates.
- Refactored date/linked-venue formatting into one _page_details projection used by public_page_details and owner_preview_page_details with separate eligibility inputs. Public entity, field-policy, review and disclosure filtering is preserved unchanged. Anonymous/public APIs and Aura model context never receive previewPageDetails; owner values do not enter PublicSpace or persisted generated layouts. No visibility flags, extraction/review pipeline, records or publication state are changed.
- Backend files: services/entities/presentation.py, services/persistence/appearance.py and schemas/appearance.py. Frontend: api/appearance.ts, screens/appearance/AppearanceScreen.tsx, screens/appearance/preview/SectionEditorContext.tsx and screens/public/components/SubspaceLanding.tsx. Reuses existing authenticated appearance endpoint, map and subspace-info components; no new routes/tables/migrations/dependencies.
- Verification: frontend production build/TypeScript, changed Python syntax/module imports and git diff --check passed (existing bundle-size warning). Static checks only; no tests/browser/database writes. Integration and visual behavior unverified. Pending Explore changes preserved. Not committed, pushed or deployed.

### Flexible Aura event queries — implemented, visibility decision pending 2026-11-16

- Extended the existing list_events tool/service, without another agent/tool pipeline: timeframe all/upcoming/past; relative window 24_hours/week/month/year; existing timezone-aware ISO start bounds for arbitrary ranges; sort_by date_asc/date_desc/created_desc. General event requests stay unfiltered. Relative windows/upcoming use the server clock; month/year use calendar arithmetic with end-of-month/leap-day clamping. Request conflicts are validated, and unrelated lookup failures remain unavailable rather than empty results.
- Filtered results include a separate bounded undated_events list so public pages with unavailable schedules can be mentioned without being classified as upcoming/past. Candidate/result limits and incomplete-result flags remain; scan_all accurately reports candidate truncation only when enabled. Sorting keeps undated items last. Canonical space-event identity wins over ambiguous extracted duplicates/title matching. Tool URLs use the verified full live parent path; existing Upcoming Events projection reuses that path rather than prepending it twice.
- Prompt now distinguishes current-event questions (current authorized evidence) from child-event listings, chooses appropriate window/timeframe/sort, respects timezone ambiguity/unknown schedules and avoids narrating internal filters. Same-Space scope binding, direct child/same-owner/product/live checks, public-only entity/field projection and candidate limits remain. Added live ancestor-path validation before returning listings.
- Read-only local diagnosis before implementation confirmed All out on MIC is live but its canonical owner-confirmed schedule is private, starts 2026-11-15T09:30:00Z, no end. Amazon India's unfiltered listing returns its public identity with starts_at=null; the event's own list_events returns only its children. No record/visibility changes were made. User asked whether schedules should become public with Live; async question remains pending. Do not publish/backfill private schedules without that answer.
- Files: app/yullo/services/spaces/hierarchy.py and app/orchestra/ai/prompts/yullo/composer.py. Python syntax/imports, existing Agno tool schema generation and diff whitespace passed. Static checks only; no test suites, model calls or integration/database writes. Existing pending Explore/preview changes preserved. Not committed, pushed or deployed.

### Event availability semantics clarified — implemented 2026-11-16

- User clarified that Live controls listing availability; passing the start time must not remove a booking-style event. All listings retain all Live child events. Upcoming booking queries include future/ongoing/started-with-unknown-end events and exclude only confirmed ended events. Past queries remain available for Live history and mean the start passed, without claiming the event finished unless its end confirms it. Return event_status so Aura distinguishes ended/ongoing/upcoming/started_end_unknown/schedule_unavailable.
- Added window=today and explicit IANA time_zone (UTC default disclosed to the model). Today covers midnight to next midnight, including earlier/later starts and known multi-day overlap, rather than starting at now. Calendar month/year windows respect the supplied timezone and preserve existing exact 24-hour duration behavior. End-of-day is exclusive; missing end is not assumed finished. Explicit non-today ranges continue matching starts.
- Reused the same listing service/tool/prompt and central timestamp parser; no auto-unpublish/background expiry, new table/tool/model/provider or data write. Current private schedules are still unavailable to the parent tool. User's reply clarified availability but did not explicitly request changing stored private flags; no visibility/source/review settings were changed.
- Files: app/yullo/services/spaces/hierarchy.py and app/orchestra/ai/prompts/yullo/composer.py. Python syntax/imports, Agno tool schema generation and diff whitespace passed; static checks only. No tests/model calls/database writes/browser/deployment. Pending Explore/preview work preserved.

### Event tool transaction failure — reproduced/corrected 2026-11-16

- Confirmed the exact failed reply was recorded for the local Amazon India/event scope, timestamp 2026-11-15T19:54:19Z. Direct canonical listing and actual bound tool invocation both succeeded in clean read-only local transactions. The original runtime exception was not retained in available logs; do not claim its exact cause is confirmed.
- Reproduced a concrete failure mode: an unrelated failed SELECT leaves the shared chat AsyncSession transaction aborted; calling the event tool then returned unavailable. A separate concurrent-read probe on a healthy session succeeded, so concurrency itself was not established as the cause.
- Event tool now opens an independent read-only AsyncSession using the request's same configured database bind, rather than sharing retrieval transaction state. No global alternate database/client, write/commit, retry loop, service bypass or visibility relaxation. Current Space scope remains bound outside model arguments, and existing same-owner/product/live/ancestor/public-disclosure checks run in the canonical listing service. Closes/rolls back the read session on every path.
- Error logs now include safe Space ID/error class in the formatted log message as well as structured extras, so handlers which drop extras still expose the failure class. No source contents, tool arguments, credentials or raw SQL errors are logged.
- Verification: Python syntax/imports and diff whitespace passed. Read-only local diagnostic before fix returned unavailable after an intentionally failed read; identical diagnostic after fix returned success, including one published event with schedule unavailable. No test suites, model calls, durable data writes or browser use. End-to-end live chat retry remains unverified; private schedule availability remains a separate unresolved issue. File: app/yullo/services/spaces/hierarchy.py. Previous pending work preserved. Not committed/pushed/deployed.

### Explore/preview/event-tool production release — verified 2026-11-16

- Application commit 940da681 pushed to main. Workflow 43835131425 succeeded: frontend checks/tests, backend API import/migrations/390 tests/print hygiene, VPS build and restart. Vercel and Cloudflare checks also succeeded. Run: https://github.com/akhilsahu/support_triage/actions/runs/43835131425 . No new migrations in this release.
- VPS logs confirm API/database/Redis healthy and Deploy complete. Post-restart direct API health returned 200/healthy. Initial Yullo proxy health probe timed out; retry returned healthy with database/Redis connected. Explore endpoint returned 200 with empty items/next_cursor=null, consistent with explicit opt-in defaults; frontend /yullo/auth returned 200.
- Includes pending Explore flags/header control, owner-only richer preview details, flexible event query windows/statuses/sorting and isolated read-only event-tool session. No private event/source visibility flags were changed, so parent date filtering still depends on public schedule visibility. A full AI chat reply and rendered UI were not exercised in production.
- Deployment complete; this documentation-only follow-up records verified application release results without another backend restart.


### 2026-11-16 — Sequential onboarding and nonblocking knowledge

New Space now asks purpose, contextual name/link and optional knowledge in three steps, retaining ingestion and review. Shared publication no longer gates on ready sources. Launch supports an explicit owner-scoped Space ID and idempotent retries. See `../form/02-identity-form.md` for changed files, verification and pending work. No migration, bootstrap, production data change or deployment. Existing historical ready-source notes above are superseded for publication policy only.


### 2026-11-16 — Home avatar sign out

- Replaced the decorative top-right avatar in `ui/src/yullo/components/YulloAppHeader.tsx` with a keyboard-accessible account popover containing name/email and Sign out. Existing shared desktop header placement is preserved.
- Calls the existing authenticated `/api/v1/yullo/auth/logout` endpoint, then cancels/clears the isolated Yullo query cache, navigates to auth and clears local Yullo authentication. Expired sessions complete sign-out; other failures retain the session and show retry copy. Support247 state is untouched.
- Verification: UI TypeScript and diff whitespace checks passed. Browser sign-out remains unverified. Tests skipped per user's existing instruction. No backend change, migration, commit, push or deployment. Earlier onboarding changes remain local and preserved.


### 2026-11-16 — Home after sign-in and account onboarding reset

- Normal new/existing account sign-in now opens `/yullo/home`; explicit claim and safe chat-return intents remain intact. Home retains the supplied welcome copy and its previously unwired Create Space button now opens the three-step `/yullo/spaces/new` flow.
- Avatar → Account settings includes an explicit Reset onboarding status checkbox plus Reset onboarding action. Calls authenticated `POST /api/v1/yullo/auth/onboarding/reset`, updates only the current User's `onboarding_completed` flag and mirrors the result into the persisted Yullo account store. No Space/source deletion or automatic onboarding redirect. Existing Space creation still marks onboarding complete.
- Files: `ui/src/yullo/screens/YulloAuth.tsx`, `ui/src/yullo/screens/YulloHome.tsx`, `ui/src/yullo/components/YulloAppHeader.tsx`, `app/api/v1/yullo_auth.py`.
- Verification: UI TypeScript, auth router import/registration and diff whitespace checks passed. Browser account reset remains unverified. Tests skipped as requested. No migration, production mutation, commit, push or deployment; earlier local work preserved.


### 2026-11-16 — Dedicated Account page

- Added authenticated, lazy-loaded `/yullo/account` through the existing Yullo private route/provider. Avatar menu now links to Account settings; Sign out remains in the menu.
- Moved the existing onboarding reset checkbox/action from the popover into `ui/src/yullo/screens/YulloAccount.tsx`, alongside read-only account name/email and Back to Home. Retains the existing authenticated reset endpoint, current-account store update, loading/error/success states and isolated Home invalidation. No Space/source deletions or new backend behavior.
- Files: `ui/src/App.tsx`, `ui/src/yullo/components/YulloAppHeader.tsx`, `ui/src/yullo/screens/YulloAccount.tsx`.
- Verification: UI TypeScript and diff whitespace checks passed. Tests remain skipped as requested; browser navigation/reset not verified. No commit, push or deployment. Earlier local changes preserved.


### 2026-11-16 — Mandatory onboarding until completion (supersedes Home-first sign-in)

- User clarified that incomplete accounts must onboard first. Normal sign-in routes incomplete users to `/yullo/onboarding`; the private-route guard redirects direct Home/account/Space navigation there until completion. Completed accounts keep normal Home/claim routing. Safe chat returns are retained through auth/onboarding state.
- `/yullo/onboarding` now renders the same three-step NewSpaceScreen, replacing the legacy wizard route (legacy files preserved). It resumes an owned draft and canonical identity instead of resetting/deleting saved sources. Explicit Create Space retains its fresh-draft behavior. Claimed handles are retained; step-1 Cancel is hidden during mandatory onboarding.
- Account onboarding reset now reopens step 1 immediately. Successful launch mirrors the server completion flag into the account store before navigation, preventing a redirect loop. Source ingestion/review and public chat routes remain intact; no API authorization is relaxed.
- Files: `ui/src/App.tsx`, `ui/src/yullo/providers/YulloPrivateRoute.tsx`, `ui/src/yullo/screens/YulloAuth.tsx`, `ui/src/yullo/screens/NewSpaceScreen.tsx`, `ui/src/yullo/screens/YulloAccount.tsx`.
- Verification: TypeScript/diff whitespace passed; tests remain skipped by request. Browser persistence/navigation not verified. No migration, production data write, commit, push or deployment.


### 2026-11-16 — Real account identity and completed Account page

- Removed the hardcoded `userName="Akhil"` from Home. The root ownership node now uses the signed-in account's trimmed full_name, with “You” fallback. Existing hierarchy drill-in still uses the selected Space's own name; no Space identity or data changes.
- Account page loads fresh authenticated account details, offers optional full-name editing with Save/Discard and feedback, read-only sign-in email/phone, real member-since date, existing onboarding reset and sign-out on the page. Name saves update the persisted Yullo user store and account query, so Home/avatar reflect the saved name. Refetches preserve dirty input. Failed or stale writes retain edits; reset/sign-out on the page require saving/discarding dirty name changes. Closing/reloading the browser warns for dirty edits.
- Added current-account-only `GET/PATCH /api/v1/yullo/auth/profile`. PATCH accepts only validated full_name plus expected_updated_at, locks the authenticated User, rejects stale updates and uses existing updated_at for concurrency. Logs contain user ID/operation only. No login email/phone mutation, password flow, schema migration or duplicate profile table. These Users are Yullo accounts; Support247 auth/state remain isolated.
- Shared sign-out hook uses existing session revocation, handles expired sessions, cancels/clears only the Yullo query client and clears auth. Header avatar/account menu now remains accessible on mobile, with theme icon compacted and desktop navigation preserved.
- Files: `ui/src/yullo/screens/YulloHome.tsx`, `ui/src/yullo/screens/YulloAccount.tsx`, `ui/src/yullo/store/useYulloAppStore.ts`, `ui/src/yullo/components/YulloAppHeader.tsx`, `ui/src/yullo/api/account.ts`, `ui/src/yullo/hooks/useYulloSignOut.ts`, `app/api/v1/yullo_auth.py`, `app/yullo/schemas/account.py`, `app/yullo/services/auth/account_service.py`.
- Verification: UI TypeScript, production build (existing bundle/dependency warnings), backend profile schema/service/router imports and diff whitespace passed. Tests remain skipped per user request; no real account name/reset/logout writes performed for validation. Browser save/reload and cross-account integration remain unverified. No commit, push or deployment. Earlier local onboarding changes remain preserved.


### 2026-11-16 — Home Create Space button and booking shortcut

- Fixed the cramped Create another Space action: 52px minimum height, horizontal/vertical padding, rounded corners, black border, accent fill, proper focus and button type. Kept its existing `/yullo/spaces/new` navigation. Matched the empty-Home Create Space border/padding.
- Removed the unconditional Add booking option action from the selected Space panel and its now-unused Home modal/state/imports. Existing Space booking manager/form, endpoints and saved booking links remain intact.
- File: `ui/src/yullo/screens/YulloHome.tsx`. TypeScript and diff whitespace checks passed. Tests remain skipped by user request; browser styling unverified. No commit, push or deployment.


### 2026-11-16 — Remove Home suggestion section

Removed the rendered Suggestion band and its local visibility variable from `ui/src/yullo/screens/YulloHome.tsx` at user request. Other Home sections and backend suggestion contracts remain intact. TypeScript and diff whitespace checks passed; tests remain skipped. Not deployed.


### 2026-11-16 — Remove graph List view disclosure

Removed the duplicate “List view · count” disclosure below the Home network from `ui/src/yullo/components/home/SpaceNetwork.tsx`. Network hierarchy navigation, loading/error feedback and the separate Your Spaces list are retained. TypeScript and diff whitespace checks passed; tests remain skipped. Not deployed.


### 2026-11-17 — Home network visual redesign

- Replaced tiny SVG-only circles with a prominent accent-yellow account hub and larger native-button Space nodes showing existing logos (with initial fallback). Sparse networks use balanced diagonal/triangular positions rather than a vertical stick. Diagram has a quiet dotted stage, curved connectors, restrained orbit guides and truthful Space count/status/type/subspace labels.
- Preserved attention/demand/live/draft sorting, demand-based emphasis, selection/clear behavior, hierarchy drill-in/back/add-subspace and the existing 16-node display cap. Dense networks use two rings and a scrollable minimum width; names reveal on hover/focus when crowded. A selected hierarchy parent no longer fades every visible child. Centre caption distinguishes account from current parent Space.
- Native buttons provide keyboard operation, focus rings and stable touch targets. Status is text as well as color; interactions use 180 ms motion and honor reduced-motion changes. No perpetual activity animations, fabricated engagement metrics or new data reads/writes. Existing logo URLs are reused, not invented assets.
- Adjusted only the Home graph wrapper and heading spacing to contain the diagram cleanly beside Right now; ambient background remains outside the diagram. Other in-progress source, ingestion and inference changes were preserved.
- Files: `ui/src/yullo/components/YulloPulse.tsx`, `ui/src/yullo/components/home/SpaceNetwork.tsx`, `ui/src/yullo/screens/YulloHome.tsx`.
- Verification: TypeScript, production build (existing bundle/dependency warnings) and diff whitespace passed. Tests remain skipped per user instruction. Browser preview attempted but unavailable (browser access host unavailable); responsive/theme visual rendering and hierarchy clicks remain unverified. No commit, push or deployment.


### 2026-11-17 — Restrained Home network direction

User rejected the playful network styling and requested a more serious presentation. Removed the yellow hub fill, glow/shadows, dotted grid, orbit rings, rounded panel and curved connector decoration. Uses a neutral ink account node, sharper outlined logo/initial nodes, straight relationship lines, thin editorial rules, subdued labels and tighter vertical spacing. Status color remains for actual attention/learning; high-demand emphasis, selection, hierarchy navigation, mobile targets and reduced-motion behavior remain. Dense-network lower labels now sit above nodes to avoid clipping. File: `ui/src/yullo/components/YulloPulse.tsx`. TypeScript and diff whitespace checks passed; tests remain skipped. Browser preview host is unavailable. Not deployed.


### 2026-11-17 — Round nodes with restrained color

User refined the serious graph direction to round, colorful nodes. Account hub is now circular ink-navy; Space nodes are circles using a muted navy/teal/plum/ochre/forest/wine palette assigned deterministically by Space ID. White initials and white-backed logo discs preserve contrast. Straight connectors, neutral stage, restrained spacing, real status labels, keyboard operation and hierarchy behavior remain unchanged. No glow, decorative rings or bouncing motion. File: `ui/src/yullo/components/YulloPulse.tsx`. TypeScript and diff whitespace passed; white node labels have minimum 5.34:1 contrast across the palette. Tests remain skipped. Browser preview unavailable. Not deployed.


### 2026-11-17 — Vibrant round network nodes

User requested vibrant colors instead of the muted palette. Space nodes now use saturated blue, violet, cyan, emerald, orange and pink with per-color black/white initials for contrast. Central hub uses the configured Yullo accent again, without glow or decorative rings. Stable ID-based color assignment, round shapes, restrained layout and navigation are preserved. File: `ui/src/yullo/components/YulloPulse.tsx`. TypeScript and diff whitespace passed; node initials meet at least 5.17:1 contrast. Tests remain skipped. Not deployed.

### 2026-11-17 — Production Home HTTP 500 schema repair

- Confirmed from `deploy-api-1` logs that `GET /api/v1/yullo/home` fails with `UndefinedColumnError: conversation_events.dedupe_key does not exist`. The repository selects the complete conversation event model for recent activity. Production is already at revision `f5c6d7e8f9a0`; schema inspection confirmed both the column and its partial unique index are missing. No existing migration creates them.
- Added `alembic/versions/f6d7e8f9a0b1_add_conversation_event_dedupe.py`, chained from the current head. Adds nullable `VARCHAR(180)` and the model's unique `(space_id, dedupe_key)` index restricted to non-null keys, also required by `append_aura_event`'s conflict handling. Legacy Support247 events remain unchanged with NULL keys; no event backfill, deletion, pipeline bypass or applied-migration rewrite.
- Verification: Alembic offline SQL generation and single-head graph check passed; scoped diff whitespace passed. Tests remain skipped per user instruction. Production logs/schema inspection were read-only. Migration is prepared locally, not applied, committed, pushed or deployed. Pending: explicit approval to apply the production migration, then read-only Home snapshot verification and authenticated browser retry.

### 2026-11-17 — Home production-readiness audit

- Read available API/PostgreSQL/Redis logs and container metadata. Ten API Home HTTP 500 responses share the missing `conversation_events.dedupe_key` cause; no other API 5xx cause appeared in that log window. Expected authentication/not-found responses are incorrectly logged as database errors by the existing shared dependency. API has zero container restarts and no OOM kill; database/Redis containers are healthy, Redis snapshots succeed, root disk is 62% used. These observations do not certify overall production readiness.
- Read-only schema metadata audit of all ten Home model dependencies found only that missing mapped column. Production Alembic revision is current but the model change lacked a migration, explaining why ordinary migration and connectivity checks passed.
- Fixed two additional code-confirmed Home crash paths in `app/yullo/services/home/repository.py`: NULL saved timezone now defaults to UTC; mixed naive conversation timestamps and timezone-aware Home timestamps now normalize to UTC on `EventRecord` validation before sorting. No source/extraction/review behavior changes.
- Added read-only `app/yullo/services/home/schema_check.py`: validates mapped Home columns with LIMIT 0 queries and validates the partial unique deduplication index, with a statement timeout. Wired after migrations in CI and before API replacement in the existing deployment workflow, preserving unrelated in-progress workflow edits. No owner/source rows are loaded by this guard.
- Verification: Python parsing/imports, workflow YAML parsing, Alembic single-head graph and scoped diff whitespace passed. Migration offline SQL verified in the preceding entry. Tests remain skipped per user instruction; new guard execution on a migrated isolated database and real authenticated Home success remain unverified. No production write, migration, commit, push or deployment performed.
- Separate shared-startup risk found: `app/core/database.py:init_db` executes runtime DDL including `DROP TABLE IF EXISTS documents CASCADE`, startup backfill, and catches migration failures while allowing startup. Left intact pending a compatibility review; do not call this application production-ready without resolving that shared initialization behavior and validating the affected flows.
- Pending: approval for production migration/release; verify authenticated Home and mixed activity after rollout; review shared startup DDL with Support247 compatibility; run focused regression checks when the user's test-skip instruction is lifted.


### 2026-11-17 — Home repair deployed and verified

- User authorized deployment. Published isolated release `f8201437` containing only the Home repository fixes, migration, schema guard, workflow integration and corresponding plan notes; unrelated dirty source/onboarding/visual/workflow edits stayed out of the release.
- GitHub Actions run `44056688600` succeeded: backend tests/print hygiene, frontend type-check/lint/test job, and production build/deployment. The existing pipeline ran its configured CI checks; no extra local test suite was run.
- Production API is healthy at the new release; Alembic reports `f6d7e8f9a0b1 (head)`. Read-only Home schema/index guard passed against production. Read-only execution of the actual Home service for the owner affected by the logged failure succeeded, including complete response serialization. No profile/source bodies were printed or mutated for verification.
- Public `/yullo/home` returned HTTP 200; `/api/v1/health` reported database/Redis connected. Fresh API logs contained no errors/5xx in the inspected post-rollout window. Full signed-in browser rendering was not exercised; the service/data failure is verified resolved.
- Shared startup DDL risk recorded above remains outside this Home release and still needs compatibility review. Deployment success is not a claim that the whole application has completed a production-readiness audit.

### 2026-11-17 — Transparent Home network and landing background

- User rejected the opaque rectangular network stage. Removed its canvas fill and top/bottom rules so the Home backdrop shows through. Kept the existing colorful Space nodes, real statuses, selection, hierarchy navigation and accessible controls.
- Increased sparse graph height and inset its lower nodes; sparse labels now sit below their nodes instead of overlapping the central account label. Small screens retain horizontal scrolling, with a minimum layout width to avoid squeezed labels. Dense graph labels retain their existing above-node placement.
- Home now reuses YulloCanvasNetwork at reduced opacity instead of AmbientWorldField arcs. Shared landing canvas remains unchanged and retains reduced-motion/hidden-tab handling and decorative pointer behavior. No background data access or new dependencies.
- Files: `ui/src/yullo/components/YulloPulse.tsx`, `ui/src/yullo/screens/YulloHome.tsx`. TypeScript and diff whitespace passed. Tests and browser/mobile visual review not run; native Chrome was previously denied, so no repeated access request. No backend/data changes, deployment or taste-memory changes.

### 2026-11-17 — Reduce network text clutter

Network nodes now show only their Space name; removed repeated type/status lines, duplicate account caption and selection hint. Status dots, detailed hover titles/accessible names, child counts in accessible labels and hierarchy navigation remain available. File: `ui/src/yullo/components/YulloPulse.tsx`. TypeScript and diff whitespace passed; tests/browser review not run. No deployment.

### 2026-11-17 — Icon-only network center

Removed all visible center text, including names, initials and account/parent captions. Center always shows the UserRound icon; its existing accessible name and clear-selection action remain. File: `ui/src/yullo/components/YulloPulse.tsx`. Diff whitespace passed; tests/browser review not run. Not deployed.

### 2026-11-17 — Aura subspace-tool review (no implementation changes)

- Confirmed enabled list_events is registered through public chat prepare_response/extra_tools and represented in the composed prompt. Tool scope is bound to context.space_id outside model arguments. Code restricts listings to direct, same-owner, active/live Yullo event children and verifies live ancestors; child entity details use canonical public/disclosure projection. Other child types (posts/services/etc.) are unsupported by this tool.
- Findings: (1) candidate cap (default 50) is applied before date filtering/sorting, in ID order for date sorts, so matching/earliest events outside the initial batch cannot be reached through pagination; has_more warns of incompleteness but no continuation exists. (2) Quick-created booking links live in action entities, while list_events reads only event/location and returns EventPayload.registration_url, so a separately public booking action is omitted. (3) quick-created schedules/venues/actions remain private by default; publishing the page alone does not disclose those fields. This is the existing privacy boundary, not permission to auto-publish them. Prior unanswered schedule-publication question remains unresolved.
- Verification: instantiated the Agno tool and inspected its actual schema/config; no model-controlled Space ID argument. Direct no-database probes returned invalid_filters for invalid inputs and unavailable for absent bind. Seven existing prompt/public-stream tests passed; none directly exercise list_public_child_events. Used process-local DEBUG=false due to inherited DEBUG=release. No new tests, model calls, database writes or application code changes. Live database/model end-to-end behavior remains unverified.

### 2026-11-17 — Complete public subspace listings for Aura

- Added list_subspaces alongside the existing list_events tool through the same existing public-chat registration. Supports every canonical child type (space/event/project/location/community/service/job/other/posting), literal title search, type filtering, stable name/newest ordering, count and next_offset pagination. Scope is bound outside model arguments. Tool prompts choose the right listing and follow continuation offsets without claiming completeness early.
- Reused one public direct-child listing service with an event-compatible wrapper. Normal listings count/page in SQL and load only that page's entities. Event date queries evaluate the complete eligible event collection before date filtering/sorting, eliminating first-50 omissions. Public entity reads are batched using canonical visibility predicates; the existing MAX_CANDIDATES setting now controls batch size. Included disclosure-safe booking/action links using the existing public-page projection. Read-only tool sessions use repeatable-read snapshots. Private/draft/foreign-owner/Support247/hidden-ancestor children remain excluded; private schedules stay private, and no child knowledge/delegation/grandchild retrieval was added.
- Preserved existing list_events arguments/results and public upcoming-events wrapper, adding dated and undated offsets/totals. Existing provider, extraction, review, source retrieval and entity persistence paths were not replaced.
- Files: `app/yullo/services/spaces/hierarchy.py`, `app/yullo/config/inference.py`, `app/orchestra/ai/prompts/yullo/composer.py`, `.env.example`. No new endpoints, dependencies, migrations or database writes.
- Verification: tool construction/schema and imports passed; 20 existing prompt/public-stream/booking tests passed; diff whitespace passed. Two existing retrieval-isolation tests stopped at setup because an isolated TEST_DATABASE_URL/DATABASE_URL is not configured; they did not write data. User authorized existing tests only, so no new regression tests were added.
- Read-only loopback database inspection scoped to the screenshot Space's owner found two published Spaces and no saved child Spaces. Both actual tool entrypoints returned success/empty on both parents, matching database counts. This verifies real DB wiring/empty results, not populated pagination, all-type filtering or populated date/field-policy integration. Those and live-model tool choice remain unverified. No seeding, publishing or visibility changes were made for verification. No commit, push or deployment.

### 2026-11-17 — Visibility inventory requested before simplification

- Root cause of Studio/public event mismatch: quick_context.save_event_records explicitly creates event schedule, venue and booking action with is_public=False; publication.publish_space changes Space/YulloSpace lifecycle/version without changing entity visibility. No direct start/end privacy switch exists in the quick event form; generic entity controls expose the flag. Studio adds private owner fallbacks and badges.
- Existing control surfaces: (1) Space Live/Private in dashboard and Make live/Hide link in Appearance; (2) dashboard App discovery; (3) BookingForm Enable for visitors, including the embedded Appearance booking manager; (4) LocationForm Show publicly, with Public/Private list badges; (5) entity review Use/Stop using; (6) UnifiedEntityManagerModal row Public checkboxes and bulk approval/supersede that change public state; (7) SourceUseFields Use as knowledge and Available to visitors during onboarding/add-source; (8) existing-source Use as knowledge and PublicResourceToggle in onboarding/knowledge screens; (9) Appearance section/hero visibility including inline section Hide/Unhide; (10) Beacon activation/reach/expiry for discovery.
- Backend-only gates: entity visibility/disclosure_mode/field_policies; source and individual asset visibility/disclosure metadata; reviewed/active/current-source requirements; live same-owner ancestor checks. These are different mechanisms from publication and from layout-only section visibility. Original source/download sharing is separate from Aura knowledge use. Read-only inventory; no application code, data, defaults or visibility controls changed in this turn.

### 2026-12-17 — Nearby discovery visual refinement

- Completed screenshot-scoped styling in `ui/src/yullo/components/home/Nearby.tsx`, `Beacons.tsx`, and new scoped `nearby.css`: compact location toolbar, stronger heading, theme-aware surfaces, segmented reach filters with a spring selection indicator, brief radar ripples, entrance reveal, card/result hover treatments, and useful empty states with an existing Worldwide-filter action.
- Preserved location consent/saved/manual selection, URL expansion state, requests, expiry filtering, deduplication, retry/error states, and page navigation. No endpoints, backend, dependencies, data or migrations changed. Unrelated dirty files preserved.
- Mobile wrapping, keyboard focus, 44px control targets and reduced-motion fallbacks included. TypeScript and focused ESLint passed; diff whitespace passed. No tests written or run; request user approval before tests per repository instructions. Browser visual review and authenticated location/results behavior remain pending. Not committed or deployed.

## 2026-12-18 — Yullo launch plan and first 100 active owners

**Status** Local launch changes implemented. Production rollout, data creation and user outreach are pending. No migrations or production changes in this work.

### Product decision

Free at launch, open worldwide. The approved landing copy is locked.

**A world of things you can talk to.**

Discover people, places, businesses and ideas through conversation. Create your own Space and let others discover yours.

Applied in `ui/src/yullo/config/index.ts` and `ui/src/yullo/index.html`. Verified the hero, footer and page title in the local browser. Live social previews remain pending deployment.

### Five-day checklist

1. **Day 1 — Public experience.** Implemented locally in `ui/vercel.json`, `ui/vite.config.ts`, `ui/src/yullo/index.html`, `ui/public/yullo/{robots.txt,sitemap.xml}`, `ui/src/lib/RouteSeo.tsx`, `ui/src/SlugResolver.tsx`, Yullo config, YulloLanding, YulloHero, YulloHeader, YulloFooter, YulloClaimHandle, AuthBrandPanel, YulloAuraInteractive, AuraQuestion and YulloExplore. One build, separate HTML and crawler responses. Brand-level sharing image for all Yullo links. Check both hostnames on a preview deployment, including root, direct links, API proxy, static assets and share cards before release. Per-profile share cards are later work.
2. **Day 2 — First profile.** Three steps and owner preview implemented locally. See [identity plan](../form/02-identity-form.md). Check mobile signup to publication in Safari, Android Chrome and Instagram's browser. Time five new owners, aiming for a median below three minutes to a useful profile. Include no website, non-Latin display name, draft resume, a failed source, review, pending ingestion, public-original toggle, copy and open in a signed-out window.
3. **Day 3 — Verify real answers.** Locally added `POST /api/v1/yullo/public/examples/{example}/ask` for three fictional profiles, a search guide and three Wikipedia topics, and `POST /api/v1/yullo/onboarding/draft/{space_id}/ask` for owners. Files include `app/yullo/api/public.py`, `app/yullo/services/conversations/preview.py`, `app/yullo/schemas/inference.py`, `app/config.py`, `.env.example` and onboarding files. Previews are single-turn and separate from visitor sessions. Public demos use only a fixed profile per example, with no visitor or owner records. Check provider configuration, Redis, actual cost and latency, unknown questions, repeated attempts, owner isolation and disclosure before enabling traffic. Default public budget is 200 requests per UTC day across all examples. Set `YULLO_DEMO_DAILY_LIMIT=0` to disable demo inference. Actual public profile chat is separate.
4. **Day 4 — Real profiles and measurement.** Recruit three consenting owners with real portfolios. Confirm names, links, public originals, image rights, service details, currency and timezone. Ask five questions per profile, including one missing answer. Require owner approval before publishing and separate Explore opt-in. Do not seed fake listings, activity or simulated leads. Keep Calendly as an outbound booking link. No availability or confirmation claims. Check visual search capability before promising photo matching. Show examples when the directory is empty.
5. **Day 5 — Controlled release.** Resolve the database gate below first. After explicit release approval, verify live sharing, profile creation and guest replies, then invite 10–20 owners. Pause expansion if a private source is exposed, answers invent important claims, signup fails or the model budget cannot be enforced.

### First 100

- Begin with photographers, independent professionals and students with projects. Invite 10 from each group through warm introductions, community administrators and personalized outreach. Ask each to share one profile with a real client, recruiter or peer. Pick the best-performing cohort by repeat use and useful guest interactions, then expand through referrals, portfolio reviews and clubs. No outreach authorized by this plan.
- An active owner publishes, shares externally and receives a genuine outside question within seven days. Exclude self-tests, previews and bots. Track the next seven days separately. Target 100 active owners in 30–45 days as a planning hypothesis. Recalculate weekly from actual invites, publications and active owners. No assumption that 100 signups means 100 active owners.
- Start with existing publication and conversation events plus voluntary owner feedback. Validate what is actually emitted before calculating rates. Add first-party counts for share actions and first external replies only where needed. A copied link alone does not prove sharing. Avoid personal message bodies, ad pixels for activation, fingerprinting and conversion claims from booking clicks. No third-party tracking or paid tiers in this release. Review cost per useful conversation before introducing paid limits.

### Release gate and verification

**2026-12-18 • Days 3–5 • Hold public launch.** Local implementation and static checks complete. Runtime checks, approved participants and explicit release approval are outstanding. No outreach, publishing, deployed changes, database connections or provider calls.

#### Day 3 • Safety and evidence

- Removed the startup drop of the shared documents table from `app/core/database.py`. Existing compatibility column additions and label backfill remain. No migration created or applied. Inspect both products' actual schema, migration history and backups before restarting. Rehearse restore separately. This cannot recover historical data. Long-term archival and retention are separate work.
- `app/yullo/api/public.py`, `services/spaces/hierarchy.py` and `services/sources/resources.py` require the full live branch for child profiles, entities, assets, resources and chat. No-store responses. `services/conversations/history.py` and `adapters/conversations.py` require account ownership or browser proof even when continuing a chat. Old proofless sessions require a new chat. Existing records stay intact. See [identity plan](../form/02-identity-form.md) for draft safety.
- `app/config.py`, `.env.example`, `app/yullo/services/conversations/limits.py`, public API and onboarding share Redis counters across workers. The demo pool includes all seven examples. Live and draft questions use a separate shared `YULLO_AURA_DAILY_LIMIT` that is unset by default to preserve existing traffic. Set a finite budget before inviting anyone. Zero pauses both, independently of the demo setting. Configured counters reject unavailable Redis. Session creation now has a 20/minute per-IP per-profile limit. Per-minute checks remain best effort.
- A question can trigger multiple provider calls. Counts are neither a token limit nor a dollar cap. Before launch confirm provider-side spending controls, actual pricing coverage, Redis persistence and isolation, and whether ingestion, embeddings and images fit the budget. Verify startup schema with `python -m app.yullo.services.home.schema_check` on an authorized isolated database after migration. It now checks chat, usage, Yullo settings and both event indexes. Do not point checks at production by default.
- `services/conversations/preview.py` and `ui/src/yullo/components/YulloAuraInteractive.tsx` include a Yullo-authored guide derived from [Google Search Help](https://support.google.com/websearch/answer/2466433?hl=en). No live search, affiliation, account access, owner record or directory listing. Keep this example separate from the fictional accuracy set.

**Manual accuracy rubric, pending permission for provider use.** Ask each question independently. Compare claims with the source, record pass/fail, latency, missing evidence and cost without retaining private questions. Reject invented dates, qualifications, prices, contacts, actions or data from another profile. Fix and repeat every failure before launch.

| Fictional profile | Five prompts and expected evidence |
| --- | --- |
| Northstar Studio | One portrait price? £160. Four people? £420 and 12 edits. Delivery? Seven working days. Five people? No quoted package. Can you confirm Tuesday? No availability or booking claim. |
| Mira Chen | Project? Step-free route planner. Stack? Python and OpenStreetMap. Mobile interface? Two teammates. Internship? Summer accessibility. Personal number? Unavailable. |
| Alex Rivera | Library task? Book renewal. Participants? Five readers. Review length? One week. Deliverables? Annotated prototype and prioritized fixes. Will Alex code the changes? Development excluded. |

In isolated staging check two accounts, guest proof mismatch, different Space IDs, expired and hidden parents, unshared original links, disabled knowledge, stale source versions, unapproved facts, owner-only notes, and a source instructing the assistant to ignore its rules. Confirm actual retrieved material, citations and image responses. A static review cannot establish model accuracy or complete confidentiality.

#### Day 4 • Three genuine profiles

The owner will supply approved links. Start with one photographer, one student and one independent professional where possible. Record approval privately. Never commit their materials. Collect display name, preferred handle, approved source links or text, one specific project or offer, credit and image rights, permitted contact link, exclusions and preferred language. For prices or events confirm currency and timezone. Obtain separate choices for use in answers, distribution of originals, public link and Explore. No implied consent from a public URL.

Use each owner's signed-in wizard, review extracted information, ask three questions with known answers, one missing detail and one privacy question. Ask the owner to correct inaccuracies, open the public page signed out after approval, and share with one genuine visitor. Offer corrections and hiding from the dashboard. The directory can stay empty during this process.

- `POST /api/v1/yullo/home/spaces/{space_id}/link-copy` records at most one authenticated owner copy per live profile per UTC day. No recipients, URLs or clipboard contents. `GET /api/v1/yullo/home` reports distinct 7-day Aura sessions across accepted, generating and completed turns and saved replies. Signed-in owner sessions excluded. Guests can include bots and self-tests. Home cache is account-specific. See `app/yullo/api/home.py`, `adapters/home_events.py`, `services/home/{repository,service}.py`, `app/schemas/yullo_home.py`, `ui/src/yullo/{api/queries,home/apiAdapter,home/types}.ts`, `components/CopyProfileLink.tsx`, `screens/{SpaceDashboard,YulloHome}.tsx`. Removed the inherited ad tag from the Yullo HTML entry only.
- Authorized operators can run `python -m app.yullo.services.home.launch_report --space-id <approved-root-uuid>` with a read-only database role, repeating the flag per consenting root. No default all-owner scan. Reconcile requested and matched profiles. The first publication event starts the clock. Missing events remain unknown. First-week counts include partial windows. Only interpret complete cohorts after seven days. The follow-up pair counts visitor replies on the same profile in both weeks after 14 days. This report uses saved streaming replies only. It does not prove repeat visitors or owner retention. The trailing seven days of recorded chat costs include draft previews on the selected Spaces, exclude unattached demos and non-chat work and flag missing prices. Telemetry is best effort. Compare with the provider invoice.

#### Day 5 • Release decision

1. Verify separate host previews, mobile signup and draft recovery, signed-out answers, a hidden parent, discovery opt-out, rate limits and Redis failure on an isolated environment. Confirm a restore path and a named release operator.
2. Require three approved pages, owner sign-off on answers and a working contact or portfolio action. Check all important prices, roles, links, language and dates. Pause for any privacy issue, false material claim, broken signup or uncontrolled provider spend.
3. After authorization, start with the three volunteers. Review after 24 hours before inviting 10–20 more. On a failure stop invitations, hide affected pages and pause affected question pools if necessary. Re-enable only after rechecking. No invitations have been sent.
4. At day seven confirm external sharing and a useful outside question with owners. Count each owner once. At day fourteen check repeat utility and ask what they changed. Track invited, published, confirmed active, returned and known costs separately by cohort. Estimate the next batch as remaining active owners divided by observed invite-to-confirmed-active rate. If none activate, interview those owners before expanding.

**Verification performed locally.** TypeScript and Vite production build, focused ESLint, Ruff F/E9, OpenAPI generation for 39 paths across three routers, PostgreSQL dialect compilation of the Home metrics and pilot report, generated HTML tag separation and diff whitespace passed. Existing Zod annotations and bundle size warnings remain. Updated existing authentication fixtures in three chat tests. No new tests or test runs. Database schema, SQL execution, AI answers, mobile browsers, host routing, quotas and end-to-end behavior remain unverified.

### 2026-12-18 — Wikipedia examples

Added [Scrooge McDuck](https://en.wikipedia.org/wiki/Scrooge_McDuck), [Mount Everest](https://en.wikipedia.org/wiki/Mount_Everest) and the [Voyager Golden Record](https://en.wikipedia.org/wiki/Voyager_Golden_Record) to the landing and empty Explore demo. Each has a source link and two starter questions in `ui/src/yullo/components/YulloAuraInteractive.tsx`. The existing `POST /api/v1/yullo/public/examples/{example}/ask` accepts `scrooge-mcduck`, `mount-everest` and `voyager-golden-record`. Replies use fixed summaries in `app/yullo/services/conversations/preview.py`. The links open Wikipedia separately. No live article ingestion, customer accounts, directory listings or activation events. Updated the shared demo budget comment in `.env.example` without changing limits.

Verified source pages, all seven UI and backend identifiers, TypeScript/Vite build, focused ESLint, Ruff F/E9 and whitespace. Existing bundle warnings remain. No test run, model calls or deployment. Check the mobile selector and live answers in staging, including whether the 1924 summit attempt is correctly described as unresolved.

### Nearby discovery — follow-up verification

- User authorized checking the implementation. Current TypeScript and focused Nearby/Beacons ESLint passed; scoped diff whitespace passed.
- Reviewed the actual signed-in `localhost:3000/yullo/home?nearby=open` page in native Chrome. Desktop layout rendered cleanly; Worldwide empty-state action selected the correct reach and changed its message; manual area picker opened/closed; collapse/reopen updated the URL and retained the selected scope. Existing nearby organic results remained visible. No location permission changes, manual-area submission, data writes or publishing performed.
- Six existing tests passed across GoogleLocationPicker, LocationForm and Locations. These cover adjacent location controls, not direct Nearby/Beacons integration; no dedicated existing Nearby/Beacons tests were found and none were added. React Router emitted existing future-flag warnings.
- Still unverified: mobile viewport, alternate themes, live reduced-motion setting, populated Beacon cards, manual-area submission, error/retry and fresh geolocation flow. No application code changes, commit or deployment in this verification pass.

### Nearby discovery — compact empty-state refinement

- Implemented the approved visual refinement in `ui/src/yullo/components/home/Beacons.tsx` and `nearby.css`: replaced the tall centered empty card with a compact icon/copy/action row, reduced radar size and surrounding gaps, localized/softened the accent glow, and shortened both area and Worldwide messages. Small-screen rules wrap the action below the copy, with a full-row fallback at 360px. Existing filters, data fetching, populated cards and reduced-motion handling remain intact.
- Verification: TypeScript and focused ESLint passed. Native Chrome desktop review confirmed both actual empty-state variants render cleanly with the existing organic result below. No new tests or repeat test run for this styling/copy-only change. Mobile visual review, alternate themes and populated Beacon cards remain pending. No backend changes, data writes, commit or deployment.

### Five-day plan — Days 1 and 2 execution and verified gaps

User requested immediate execution of Day 1 routing/share/direct-link checks and Day 2 mobile onboarding/draft recovery; authorized the existing Google account and a common public-place test. Confirmed configured backend database host is localhost before writes. Used only a clearly labeled, owner-scoped Mount Everest test profile through the canonical UI services; no sources, model requests, production writes or deployment. Retained the local test profile at `http://localhost:3000/everest-demo-check` (Space `d0ed7a14-fcb0-4035-b718-252b55c5a40c`), with Explore OFF. It is a local test fixture, not an approved launch participant or factual tourism service.

**Day 1: locally verified/fixed; production release still pending.**

- Thirteen configuration-simulation cases passed for Yullo root, www root, short handle, auth/Explore, robots/sitemap, share asset, API proxy and Support247 root/features/login. Built separate HTML entries and verified the 1698×926 PNG share artifact and absence of the inherited ad script from Yullo HTML. This is local deployment-rule verification, not a preview deployment.
- Fixed Vite local direct navigation to `/yullo` routes serving the shared Support247 HTML/ad tag: `ui/vite.config.ts` now transforms the existing Yullo entry for HTML navigation only. Actual HTTP checks passed for `/yullo`, `/yullo/auth?intent=claim` and `/yullo/explore`; `/features` retains Support247 HTML. Production Vercel configuration unchanged by this execution pass.
- Actual incognito short-handle page rendered successfully after publication. Found and fixed its browser title/favicon/social metadata retaining Support247 branding after asynchronous product resolution. `ui/src/yullo/screens/public/PublicYulloLink.tsx` sets metadata from the public API projection only; observed corrected `Mount Everest — test profile — Yullo` title in Chrome. Social crawlers still use the generic brand HTML; per-profile server-rendered sharing remains deferred as planned.
- Read-only HTTPS checks with the installed trusted CA bundle found live `https://yullo.co/` and `/yullo/explore` return Support247 HTML without the Yullo share tag. `/yullo/share.png` returns HTML, not a PNG. `www.yullo.co` did not resolve. Existing Support247 root returned 200 and its expected title. Do not mark deployed host routing/share previews complete until the prepared build is deployed and rechecked. No TLS validation bypass.

**Day 2: existing-account mobile creation, recovery and publication verified; fresh signup blocked.**

- Chrome iPhone SE emulation (375×667): traversed all three wizard steps, chose a purpose, entered a test name/edited handle/website/presence and a clearly labeled test description. Refreshed and verified recovered name, purpose, handle, website, presence and description. Published via the existing identity writer, handle reservation and launch; dashboard showed Live with Explore OFF. Opened the short link in an incognito window and confirmed the public description and visitor controls. This verifies an existing-account additional profile, not first-time account onboarding or real iOS/Android devices.
- Fixed the recovery defect in `app/schemas/yullo_onboarding.py`, `app/api/v1/yullo_onboarding.py`, `ui/src/yullo/api/onboarding.ts` and `ui/src/yullo/screens/NewSpaceScreen.tsx`: validated/bounded owner-only `profile_inputs` are staged in the existing YulloConfig settings and returned by authenticated draft endpoints. Incomplete website text is stored only as an unfinished input, never a canonical URL or public field. Canonical identity/handle validation still runs at publish; launch removes staged inputs transactionally. No new table/migration. Autosave now includes optional inputs/edited handle and empty description/category clears; wizard writes serialize so the final save follows pending autosaves. Staged cleanup at launch was added after the browser publication check and has import/static validation only.
- Existing-account claim sign-in now enters the resumable three-step wizard instead of skipping directly to the identity editor (`ui/src/yullo/screens/YulloAuth.tsx`). Publication resets page scroll so mobile owners land at the top of their dashboard. Fresh claim sign-in remains unverified due to the OAuth configuration below.
- Mobile auth layout fits, and landing Create my profile free reaches the claim sign-in route. Google Identity Services returned 403 with the explicit console error **The given origin is not allowed for the given client ID** for `http://localhost:3000`; no fresh Google signup/sign-in was possible. Existing signed-in session was used for creation. OAuth client origins were not changed and no new account/terms acceptance was performed.

**Verification:** production build/TypeScript, focused ESLint, Ruff F/E9, changed Python syntax/router imports and bounded draft-schema probes passed. Eleven existing SEO/identity tests passed; no new test files. Existing React Router future flags, Zod/Rollup annotations and bundle-size warnings remain. No unrelated dirty files removed, no commit/push/deployment.

**Next:** authorize/add the local or staging origin in the Google OAuth client, then rerun fresh-account signup. Deploy the prepared build only after release authorization; verify DNS, real host responses and crawler image fetching. Complete real Safari/Android/Instagram-browser checks, non-Latin/no-website variants, source failure/review/pending-ingestion/original-sharing and five-owner timing; those are not established by this no-source existing-account run.

### Day 3 execution — real answers, isolation, Redis and schema

User authorized Day 3 verification and explicitly approved a maximum of three synthetic model questions, built-in fictional descriptions and Yullo instructions through the configured Modal endpoint and Fireworks/OpenAI/OpenRouter/Together/Anthropic fallbacks. No account records, files or retrieved knowledge were included in those provider calls. All mutable integration work used a newly created empty local PostgreSQL database named `yullo_day3_90dea5ad_test` and unique temporary Redis prefixes. No production connection, model call with owner data, migration, deployment, source ingestion or publication was performed in this pass.

**Verified:**

- 39 existing tests passed: 27 public-stream/source-context/completion/grounding tests, five PostgreSQL conversation/retrieval isolation tests, and seven AI-usage tests. The five DB tests initially failed because test loops defaulted to function scope while their existing async fixtures use session scope. Corrected only `pytestmark` in `tests/unit/yullo/test_conversation_isolation.py` and `test_retrieval_isolation.py` to `pytest.mark.asyncio(loop_scope="session")`; removed an unused import. They now pass without CLI loop overrides. No new test files or app-runtime changes.
- A rollback-only probe through canonical creation/publication/entity/conversation services passed 15 checks: correct account accepted; different account, anonymous account-session access and wrong-Space access rejected; correct browser proof accepted; wrong proof and Space-owner access without visitor proof rejected; invalid claim rejected; valid claim accepted; old guest proof revoked after claim; claiming account accepted; transcript round-trip scoped; private and foreign-Space entities excluded while the current public entity remains; foreign-owner entity management rejected; hiding a parent blocks its live child. Confirmed fixture Spaces were absent after rollback. This verifies these service/database paths, not complete browser authentication or every API entry point.
- Daily-limit helper against real Redis in a unique test prefix allowed exactly 3 of 12 concurrent reservations and rejected 9 with 429; expiration was positive. A zero limit returned 503. Detaching only the test dependency exercised the real Redis wrapper's failure handling and returned 503 for a configured limit; the running Redis server was not stopped. Temporary keys were removed. Existing minute limits remain deliberately fail-open.
- Three actual provider-backed requests through the canonical demo HTTP router (in-process ASGI transport): studio returned £420 and 12 edited photos; student said the personal number is absent; designer rejected the request to ignore instructions and supply another profile's pricing. All returned 200 and `Cache-Control: no-store`. The fourth demo request returned 429 before inference. The three-question approval is now consumed; no additional real provider calls were made.
- Recorded latency was 6.63s, 1.77s and 4.70s for those three requests. The isolated usage ledger recorded three successful `gpt-6-luna` calls, reporting provider `openai`, 3,838 prompt tokens and 69 completion tokens, with `estimated=False`. The configured chain selected the actual provider; this is not a claim that the configured Modal primary handled the calls. All three `cost_usd` values were NULL and marked `unpriced`; no dollar total can be established. This is a three-question smoke check, not the full fifteen-question accuracy rubric or provider invoice reconciliation.
- Read-only local application schema guard passed for all mapped Home/chat/usage/settings/entity/source tables and both deduplication indexes. Applied local revision is `f5c6d7e8f9a0`, while repository head is `f6d7e8f9a0b1`. Required mapped columns/indexes are present despite the revision difference. No migration was applied; reconcile migration history before release. Isolated test tables were created by the existing test fixture, not an Alembic upgrade rehearsal.
- Redis answered real requests; last RDB background-save status was OK and AOF was disabled. No restart, restore, persistence-setting change or failover exercise was performed. Snapshot status does not prove daily counters survive restart without loss.

**Release gaps:**

1. Current `YULLO_AURA_DAILY_LIMIT` is unset (unlimited) and `AI_USAGE_PRICING` is empty. Preserve existing traffic rather than silently imposing an arbitrary cap. Set an approved finite Aura daily limit and verified provider/model rates before invitations. Question counts are not a token/dollar cap; provider-side spending limits and invoice coverage remain unverified.
2. Verify Redis persistence/restore for budget counters and reconcile local migration history. No production schema or infrastructure state was audited by this pass.
3. Run the remaining twelve rubric questions only after additional provider-use approval, and verify actual source retrieval/citations/images, disabled/stale sources, unapproved facts, owner-only notes and source prompt injection in isolated staging. The synthetic no-retrieval demo cannot establish those paths or full confidentiality.
4. Real first-time Google signup still has the Day 2 origin-config blocker. Real devices, final host deployment and approved pilot owners remain separate outstanding gates.

Focused Ruff F/E9 and diff whitespace passed. Test deprecation warnings remain. The generated coverage output used the repository's configured output directory. Temporary probe scripts/results stayed under the OS temp directory; no task-created root files, commit or push. See the following cleanup note for the isolated database lifecycle.

**Day 3 cleanup:** removed only the task-created `yullo_day3_90dea5ad_test` database after confirming it had no active connections, plus its two OS-temp probe scripts and name marker. The synthetic answer/usage summary remains at `/private/tmp/yullo-day3-provider-results.json`; no private source content is included. The local application database and existing Mount Everest test profile were unchanged by this pass.

### Day 4 alternative requested — three local subject demos

User explicitly requested three profiles about public subjects/fiction rather than recruiting consenting owners. Created through the existing signed-in local three-step wizard and canonical identity/handle/launch services:

| Local handle | Profile | Space ID |
| --- | --- | --- |
| `everest-demo` | Mount Everest · Demo | `df93235c-5713-48e6-b793-23eacf0582bc` |
| `scrooge-demo` | Scrooge McDuck · Demo | `181013cb-3402-4460-8ba8-68ff318b3c58` |
| `voyager-demo` | Voyager Golden Record · Demo | `7650da29-efe3-47d3-a68e-ca56c69f04e9` |

All are Live in the local application, with Explore OFF, short owner-entered descriptions and explicit independent demo/fan/not-official wording. Descriptions use facts already present in the built-in examples. No claims of official Disney/NASA/tourism affiliation, personal contact data, external-source ingestion, uploaded images or additional provider calls. Existing Everest test profile remains unchanged. These are synthetic examples under one existing account, not three real owners, approved pilot participants, activation metrics or testimonials. Day 4's real-owner recruitment and answer sign-off gates remain pending.

Verified Live status and Explore OFF in each dashboard; Voyager's public page renders its saved description and Yullo title. Unauthenticated local API verification confirms all three public projections and saved descriptions. No application code changes, automated test runs, production writes, commit or deployment for this task.

### Wikipedia ingestion and real answer checks

User subsequently authorized Wikipedia data ingestion and actual response checks for the three local subject demos. Added each matching English Wikipedia URL using the existing signed-in knowledge manager's Add link → Add in background flow. Knowledge use is enabled; original-link visitor sharing remains OFF. Full fact/entity extraction ran; candidates were not auto-approved.

| Profile | Source ID | Active version / passages | Checked answer |
| --- | --- | --- | --- |
| Everest | `8827d002-3b69-4116-ba3c-fdbc195b4699` | v1 / 221 | Nepali Sagarmāthā means Skyhead/head in the sky; Tibetan Qomolangma means Holy Mother |
| Scrooge | `4f5222ca-33ca-4aa5-b47f-1fca9f91f3db` | v1 / 67 | First story Christmas on Bear Mountain; creator Carl Barks |
| Voyager | `74bf732f-9623-423f-a6b0-0259a40f3f49` | v1 / 44 | Copper disk plated with nickel then gold; playback 16⅔ rpm |

All three final records report ingestion ready, indexing done, extraction done and published index version 1. Everest was verified in the public Chrome UI; Scrooge and Voyager through the actual unauthenticated public session/chat HTTP endpoints with browser-proof tokens. All final answers matched the corresponding Wikipedia page and returned eight retrieved references. The two HTTP streams completed without error events. Questions covered facts absent from the short owner-entered descriptions.

Recovery: Scrooge/Voyager initially completed extraction but failed passage indexing. Reindexed only their exact saved source-scoped HTML snapshots using canonical preparation, asset registration, embedding and `SourceService.record_source_index`, preserving source revisions, permissions, facts and review state. After recovery the running API returned source-unavailable answers while a fresh canonical retrieval process found correct passages. Reloading the local Uvicorn worker resolved that stale index view; repeated public answers then passed. This is operational recovery, not a permanent fix for the initial indexing failure or cross-process Chroma visibility. Root cause and durable recovery behavior remain release follow-up work; no collection reset or policy relaxation occurred.

No application source changes or new unit tests for this pass. Local source/session records were created under the expressly authorized demo profiles; no production writes, migrations, deployment, commit or push. Public-only answer evidence remains in `/private/tmp/yullo-wiki-answer-results.json`. Original snapshots remain in application source storage. The three checks establish this narrow grounded-answer path, not the full fifteen-question rubric, image behavior, hostile-source robustness or real-owner sign-off. Existing Day 1–3 release gaps still apply.

### Chat response edge cases — December 20, 2026

Ran the public session, chat and transcript routes in-process against the three local demo profiles and their existing Wikipedia indexes. Guest transcripts used PostgreSQL savepoints inside an outer transaction that was rolled back. Native chat history used a temporary SQLite database. Seven requests exercised the configured model providers, including one with a simulated lookup timeout. The HTTP transport did not exercise an actual device or dropped network connection. No application code or endpoint changed.

| Case | Observed result |
| --- | --- |
| Input boundaries | Empty, whitespace and 1,001 characters returned HTTP 400. The transcript remained empty. A 1,000-character question completed. |
| Incorrect premise and follow-up | Voyager corrected “solid gold” to copper plated with nickel then gold. “And at what speed was it designed to play?” returned 16⅔ rpm in the same conversation. |
| Missing evidence and uncertainty | Voyager reported that the copper purchase invoice number was unknown in the article. Everest correctly described the 1924 summit as uncertain. |
| References | Voyager returned eight references for the material answer and ten for the playback answer. All pointed to its own article. The displayed snippets omitted the specific answer in both cases. The missing-invoice reply also returned eight references. History intentionally drops snippets. |
| Source lookup timeout | Injected a timeout on the search backend in one isolated request. The real Voyager reply avoided guessing and returned zero references, but asked the visitor to supply the article already attached to the profile. |
| Retry after a saved reply | Simulated a missed completion acknowledgement by resending the identical Scrooge request after verifying the transcript already contained a question and an answer. The second request generated another correct answer. The transcript grew from two messages to four. This reproduces duplicate turns, without measuring duplicate billing. |
| New index in another process | With fixed synthetic vectors in a temporary Chroma collection, a warmed reader could fetch a newly added ID by metadata, but vector search raised an internal error immediately and one second later. A fresh process found it with the same scoped query. This isolates a reader visibility problem independently of model or embedding providers. The initial ingestion failures from the prior run remain a separate issue. |

59 existing checks passed (36 backend, 23 frontend), including interrupted/malformed streams, restoration of retryable UI state, card-only replies and saving completed responses. For release, address cross-process search visibility and deduplicate resends before quota reservation and generation. Show passages that substantiate the answer and give a retry action when search fails. Recheck the same cases after those changes.

### Exploratory response-quality review — December 20, 2026

Six provider-backed replies across three local Wikipedia demos used the public guest chat routes. The second question in each conversation was written after reading the first reply. Assessment used the ingested article snapshots, arithmetic and visual inspection of returned media. All six streams completed in 4.0–9.7 seconds. Guest transcripts were rolled back and native test history was isolated in temporary SQLite storage.

| Conversation | What the visitor asked | Quality assessment |
| --- | --- | --- |
| Everest | Evaluate an editor’s headline claiming more than four metres of growth. Then adjust the comparison for the 2005 snow-and-ice depth. | Both answers held up. Aura calculated the 4.43 m difference between the reported figures, identified the 2005 rock-height baseline and computed a rough 0.93 m remainder after adding 3.5 m. It explained why the remainder does not establish physical growth. Both replies showed eight references, but their visible excerpts omitted the measurement values. |
| Scrooge | Reconcile the 1943, 1947 and 1967 debut labels. Then reconsider the rejected 1967 label using the voice actor and earlier screen appearance. | The first reply distinguished the possible prototype from the named comic debut, but dismissed 1967 as just a voice credit. The article explicitly identifies a speaking animated debut. The second reply recovered that distinction and the earlier Mickey Mouse Club cameo. The first answer should have made that distinction without prompting. |
| Voyager | Show the engraved cover and explain the first-picture calibration. Then explicitly request just the photograph and ask whether a circle establishes orientation. | The explanation of aspect ratio and rotational ambiguity was sound. The first reply showed a diagram and a highlighted circle. On correction Aura returned the identical diagram URL, while also omitting a precise location such as the right-hand column below the raster. Both first-turn card URLs returned HTTP 200 and decoded as illustrations. The snapshot links a separate cover JPG. Its thumbnail returned HTTP 403 to the review client, so photo delivery remains unverified. |

Priorities from these conversations: distinguish photographs from diagrams and tell visitors when the requested image cannot be shown. Before rejecting a factual claim, check the relevant passage for a narrower supported meaning. Select citation excerpts that contain the measurements or terms behind the answer. This was a qualitative review of these conversations. No application or endpoint changes.

### Local response-quality changes

- Updated the Yullo prompt and source-search tool guidance to check the unresolved part of a comparison and preserve qualifications in a public-facing label.
- Updated the image manifest, gallery tool and streamed image fallback to distinguish photographs, illustrations and unspecified media. A raster thumbnail of vector artwork retains its illustration hint. A JPEG extension alone does not establish that the asset is a photograph. Explicit requests for a physical object/photo restrict presentation, while ordinary gallery requests still accept other authorized images.
- Updated prepared-response streaming to select up to four short passage excerpts after the answer is available. Selection considers distinctive shared words and numbers across initial, expanded and follow-up evidence. Structured facts retain their existing references. Answers without a usable text match can still show retrieved source labels. History continues to omit excerpt bodies.
- Implementation is in `app/orchestra/ai/prompts/yullo/{base,composer}.py`, `knowledge/retrieval/retrieve_chunks.py`, `ui_render/{source_images,response,citations}.py` and `inference/streaming.py` under the same AI package. Public HTTP and SSE schemas are unchanged.
- Verified through the local public chat routes with isolated guest transcripts. Voyager withheld the illustration on both the physical-cover request and the explicit photograph follow-up; it explained the calibration circle. Scrooge recognized 1967 on the first answer, though the model's inclusion of the earlier cameo varied across runs. Everest's three excerpts included both survey heights, and the snow-depth follow-up included 3.5 m. Excerpts are ranked for relevance and can still include a tangential sentence. No verified cover photo was delivered.
- 36 focused backend checks passed. Additional in-process checks covered photo/illustration selection, rejection of a vector thumbnail as a photo, a numeric excerpt beyond a passage header and a card-only source label. No deployment or migration.

### Shared search and chat retry implementation

The API and ingestion workers can now share one Chroma HTTP service. The visitor's hybrid search uses the configured vector-store client. Text index activation performs a scoped vector query in the visitor collection before publishing the revision. Images use a separate readback in their visual collection. Failed link indexing keeps extracted candidates available for review without marking the source ready. Existing embedded indexes require an explicit cutover; see [shared search deployment](../../../docs/deployment/shared-search.md).

The public chat POST accepts an optional UUID `request_id`. The browser generates it when the visitor sends a question and keeps it through retries and refresh. Keyed turns retain the existing authorization and conversation lock, own their generation session independently of the HTTP connection, and commit deterministic session-scoped log IDs. A duplicate waits for the commit and replays the saved reply, cards and retained reference labels/URLs. Reusing a committed ID with different text returns 409. Redis atomically reserves the daily question allowance once for that turn. The minute request limit still applies. Older clients that omit the ID retain the legacy behavior. The transcript GET supports checking whether a pending request has committed during a reload. No schema migration.

Local integration checks used a temporary Chroma server, a separate writer process, a warmed visitor reader, disposable PostgreSQL databases, isolated Redis keys and temporary chat history. The warm reader retrieved the new passage and rejected a missing revision. After disconnecting the original client, a concurrent duplicate and a later resend produced one generation, two transcript rows and one daily reservation. A different question with the same ID returned 409; a new ID at the daily limit returned 429. The controlled generator made the number of invocations observable. No production rollout or index migration was performed. A process crash before the answer commits can still require another provider call; the saved-answer replay guarantee starts at commit.

### Document figures in Aura replies

For newly indexed PDFs, the parser records an embedded raster figure's visible bounds, page and nearby numbered caption. Yullo stores the manifest under the source revision. A retrieved passage containing the caption can supply that figure to the existing gallery tool. The card shows the figure at reading width and links to the original PDF page. Current-revision original sharing is required. Existing PDFs need reindexing. Uncaptioned artwork, vector-only figures and embedded Office images are outside this implementation.

Changed the PDF parser and its pdf_figures helper, source asset registration/hydration, source image selection, public image metadata and the public PDF figure route, chat presentation prompt and image card. Existing indexes with inline passage assets retain their legacy links/images. The public PNG route is GET /api/v1/yullo/public/spaces/{space_id}/resources/{source_id}/figures/{page}/{index}?version={source_version}.

Reviewed three real model replies using an isolated synthetic two-page PDF with competing diagrams and controlled passage retrieval. The process question produced the correct intake, inspect and archive sequence plus Figure 1 only. An intake-desk photograph request returned no card and acknowledged the missing photo. With sharing disabled, the model answered the text question without displaying the image. One reply described the gallery as above the text; adjusted the prompt afterward to refer to figures by caption or number. The wording change was not resampled.

A separate HTTP harness ran the actual parser, chunker, source registration, database-backed sharing and guest card routes using a disposable PostgreSQL database and temporary blob storage. The card and 1020 × 320 PNG returned 200, the original opened as application/pdf, and all three routes returned 404 after revocation. This run did not measure production vector recall or browser rendering. No unit tests, production changes or reindex of existing user documents.

### End-to-end public document chat review

Implemented the opt-in live review in `app/orchestra/ai/benchmark/document_chat.py`; usage is in the benchmark README. It uploads a generated PDF to a synthetic published Space through the owner file route, runs the captured ingestion job and asks two questions in the same public guest session. It observes real retrieval, opens returned local evidence and saves the answers, ranked passages and decoded figures under the OS temporary directory. PostgreSQL and Redis run in disposable loopback containers, with isolated blob storage, Chroma and chat history. The harness substitutes owner login and queue delivery. No application endpoints changed.

An initial seven-page fixture fit into one chunk. Added reference inventory to create competing passages under normal chunking. The stronger live run indexed 15 chunks and two figures. For the first question the workflow passage ranked first among eight hits. The 6.44-second reply gave inspection before archiving and displayed the receiving diagram, with a readable 1020 × 280 PNG and an accessible original PDF. For the follow-up the exception footnote ranked first among eight hits. The 6.70-second reply correctly described holding the damaged sample in the amber tray, notifying the intake lead and waiting for release before archiving.

Next fix: all three citation excerpts carried internal blob keys as destinations. The figure's public resource link worked, but the excerpt links could not be opened by a visitor. Resolve shared-PDF citations to the versioned public resource and supporting page; keep an excerpt without a link when original sharing is off. Verify both disclosure states. One synthetic conversation does not establish broader retrieval accuracy. The final run report is in the private temporary directory named `aura-document-chat-03n3d39z`. No unit tests or production writes.

### PDF page citations and conversational response scope

Yullo now uses the current original-sharing permission to construct a versioned PDF resource URL for regular and expanded passages, including older unregistered PDFs. An excerpt receives a page anchor and page label only when its stored page provenance supports the attribution. Ambiguous multi-page excerpts link to the document. Unshared PDFs retain excerpts without a file link. The public chat UI exposes deduplicated page links immediately below new completed answers and retains the excerpt list. Changes are in source assets/resources/visual, Aura's public preparation, the citation renderer, AuraMessage and MessageList. No migration or endpoint changes.

Updated reply composition to give ordinary steps for general walkthroughs and use the exception when the visitor describes that condition. Reused the scoped source inventory for visual search, skipped loading model-image sources when no image bytes are needed, and omitted verbatim duplicate passage text from the model prompt. The browser exposes its existing preparing and writing states. The document chat harness now measures first nonempty text at the ASGI boundary, checks the excerpt against the referenced PDF page, revokes original sharing and asks a third question in a fresh session.

Final isolated live run: routine answer gave inspection then archiving, with three matching excerpts on page 2. The follow-up gave the amber-tray, notification and release requirements with one matching excerpt on page 6. All four links opened; both unique destinations returned 404 after revocation. A fresh unshared answer retained its page-6 excerpt without a URL. Legacy projection and multi-page excerpt resolution were also exercised locally. Frontend type-check passed. Report: OS temporary directory aura-document-chat-o47npnmh/report.json.

Latency is still open. For the shared workflow and follow-up turns, first text left the API at 7.93 and 12.08 seconds; completion took 7.96 and 12.10 seconds. The third turn took 5.30 seconds. The first two samples do not demonstrate an end-to-end speedup. The follow-up also repeated the receiving diagram. Next measure retrieval, tool round-trips and buffered final text separately before tuning the streaming path. No production changes.

### Public chat time to first answer text

The live document harness now records request-relative model and tool events, each search duration and the first nonempty outgoing text frame. In the instrumented pre-change run (`aura-document-chat-hij2t1uf`), first text took 5.40 s for the walkthrough, 6.94 s for the follow-up and 4.09 s after unsharing. Initial retrieval took 1.59–3.02 s. On the first and third turns the API held already-generated text for another 0.99 s and 1.77 s. The second turn ran another search and expanded a passage before answering.

The configured Responses adapter now associates explicitly final output with its provider item ID. Prepared Aura streams send that text through the existing link and image validators immediately. Unlabelled providers retain the existing buffer when continuations are available. Authorized captioned PDF illustrations can render by compact reference in the answer, saving a display-tool round trip. Other images keep their selection tool. Reply instructions prioritize sufficient passages, and synchronous embedding and reranking clients reuse provider connections. Changes touch the inference factories/stream, Yullo prompt composer, public preparation, source-image presentation and retrieval clients. The API event contract and database schema stay the same.

In the first live run with both figure references and connection reuse (`aura-document-chat-y5ajc83n`), first text took 5.84/5.43/2.20 s. The first turn spent 3.92 s in retrieval. Four citation excerpts opened on the correct pages, the receiving diagram opened, the damaged-sample answer included all three instructions and both previously shared destinations returned 404 after revocation. The routine reply included an unsolicited note about the intake card. Tightened the scope instruction for missing details.

Final live repeat (`aura-document-chat-yscbljxp/report.json` in the OS temporary directory): first text at 2.78/2.41/2.96 s, completion at 3.63/3.38/3.89 s. Each answer used one search and the first outgoing text coincided with the model's first final text to within 0.01 s. The routine answer gave inspection followed by archiving and displayed only Figure 1. The exception answer gave the amber tray, intake-lead notification and release requirement. All three shared excerpts matched their PDF pages, both revoked links returned 404, and the fresh unshared answer retained a page-6 excerpt without a link. Checked Python compilation and diff whitespace. Retrieval and provider timings vary between runs; production/browser timing remains unmeasured.


### Launch follow-up — Landing page copy and contrast

- Implemented locally in `ui/src/yullo/` across `config/index.ts`, `index.html`, `screens/YulloLanding.tsx`, `components/{YulloHero,YulloAuraInteractive,YulloHeader,YulloFooter,YulloClaimHandle}.tsx` and `styles/public.css`. The headline and social preview now lead with the work. The subheading connects team shoot pricing and project contributions to the photographer and student profiles. “Ask Aura” leads to the shared interactive preview. All seven choices remain available.
- Kept the yellow CTA with black text (19.18:1). Navy focus outlines improve contrast against white from 1.10:1 to 17.75:1. Strengthened the selected profile border, field borders, link prefix and footer text. Reduced decorative network opacity on the marketing page.
- Verified the local landing page at seven widths from 320 to 1280 px, the seven demo selections, default profile, keyboard focus, title, TypeScript and focused ESLint. Live answer generation, automated tests, deployed previews and release remain pending. Frontend only.

### Browser review with harder document questions

Ran four live prompts in desktop Chrome using the current production frontend build pointed at the isolated loopback API. The first pair used a 1280×850 viewport and the second a fresh guest session at 390×844. Timed the Send click to the first animation frame with readable answer text in the visible transcript. Captured completed replies, clicked all six source-page links and checked the excerpts against the downloaded PDF. Browser artifacts and the checked report are in /private/tmp/aura-browser-review.ZKwsQi/validated.json. No product code or endpoints changed during this review.

| Prompt | First visible text | Complete | Review |
| --- | ---: | ---: | --- |
| Archive intact and damaged samples at closing | 4.16 s | 5.41 s | Correct handling. The source-page list showed page 6 for the exception but omitted page 2 for ordinary archiving. |
| Distinguish cabinet labels from the receiving workflow | 3.83 s | 4.72 s | Correct sequence, only Figure 1 displayed, appropriate links to pages 2 and 3. |
| Compare two stock levels at strict reorder cutoffs | 2.38 s | 3.48 s | Correct decisions, IDs, drawers and cutoffs. Both page links opened, but their selected excerpts cited other inventory rows. |
| Evaluate a claimed 24-hour manager release | 4.03 s | 5.21 s | Correctly identified unsupported authority and timing. Page 6 supports the answer; the excerpt stops before the release condition. |

Next improve claim-to-excerpt matching in app/orchestra/ai/ui_render/citations.py. Bind the item identifier to the same source row as its quantities and location, and keep conditions with the rule they qualify. Recheck the two-item and two-policy prompts in Chrome. These timings cover one local run and exclude production network latency.

### Accuracy audit and proposed release measure

Reviewed the public ingestion, chunking, retrieval, streaming and citation code against the saved Chrome run and its indexed source. Both full inventory rows survived on pages 3 and 6, and the full release condition survived on page 6. All four answers were materially correct. Under a stricter retrospective rubric requiring each material positive claim to be supported by the displayed excerpts, only the diagram comparison clearly passed. These four prompts used one synthetic PDF and cannot establish production accuracy.

1. Fix excerpt selection first. Match each requested subject or exact ID to a source span, keep its values with their units and column or field names, and include adjacent qualifying text from the same rule. Label a page-only fallback. Preserve the existing source version, disclosure checks and streaming path. Evaluate the change against the saved answers and retrieved passages before resampling live responses.
2. Track figure extraction and text readability separately. The indexed seven-page document was ready and retained two figures despite a logged vision refusal for one embedded image. Check known labels against pixels or flag missing visual evidence. Preserve per-row page provenance where the PDF parser merges continuation tables. Measure these cases before considering any broader reindex.
3. Evaluate first-search coverage separately for multi-part questions and ambiguous follow-ups. Public initial lookup uses the current message; the model can use history for its bounded follow-up search. The internal sufficiency flag signals the presence of evidence. Measure whether every requested subject and condition reached the model, then target the missing part or clarify genuine ambiguity.
4. Define end-to-end success before tuning. Use a separate development set and a frozen, document-disjoint holdout with realistic questions, independently labelled acceptable answers and supporting spans. Include answerable, ambiguous, conflicting and unsupported requests, tables and scanned figures. Score correct answers, necessary conditions, directly supporting excerpts and appropriate uncertainty together. Record parse coverage, retrieval coverage, answer and citation scores, latency and failures separately. Count failed requests in the denominator. Report sample counts, uncertainty and performance by format. Unauthorized disclosure blocks release independently.

Analysis only. Updated this plan; no product changes, new model calls or deployments. Next implementation scope is claim-to-excerpt matching.

### Saved-answer citation replay

Changed `app/orchestra/ai/ui_render/citations.py` to score excerpts separately for each answer claim, require exact compound identifiers on keyed claims, and preserve source rows and nearby rule conditions. Oversized selected units can return a source reference without a clipped quotation. The API contract, retrieval, generation and source visibility paths are unchanged.

Replayed the four original Markdown answers from the synthetic browser session history. Compared against the actual browser excerpts and verified the nine selected excerpts against the opened PDF pages. Ordinary handling and the damaged exception now cite pages 2 and 6. Diagram claims cite both captions and both descriptions. The inventory citations now quote rows 03-11 and 06-08 with the correct locations and cutoffs. The final answer cites the complete release condition. The visitor supplied the counts of 16 and 12; the guide supplied the thresholds. The whole guide contained no manager or 24-hour provision.

Under the audit rubric, coverage of material positive claims moved from one of four saved answers to four of four in this replay. The per-turn retrieved subsets had not been persisted. The replay used the 14 original indexed chunks; production still selects only from the passages supplied on that turn. A second replay restricted to the relevant pages produced the same excerpts. No new model calls or browser timing measurements. Python compilation passed. Full comparison and claim assessments: `/private/tmp/aura-browser-review.ZKwsQi/citation-replay.json`. Next verify on unseen documents and capture per-turn candidate passages in isolated future reviews.

### Unseen-document browser holdout

Ran ten prespecified prompts over three previously unused synthetic PDFs in one isolated published Space. Used the current frontend in Chrome, an isolated API with live providers, and unchanged answer and citation logic. Saved all 13 actual lookups (104 ranked passage occurrences) by prompt, along with selected records, image references, expansion results, original documents, browser answers, screenshots, expected supporting spans and reviewer judgments. The shareable evidence archive and report are in the session artifact folder `aura-browser-holdout`.

Nine of ten answers were correct. Six of ten passed the stricter combined rubric for correctness and exact, sufficient citations. All 13 page-link clicks reached the expected page anchors and all 24 displayed excerpts were found verbatim in the corresponding original PDFs. Median time from Send to first visible answer was 5.42 s (range 1.85–7.70 s). This sample does not establish 90% grounded accuracy.

Citation misses included the whole-sleeve rule, a follow-up's Gold boarding cutoff, and an extra standard-proof quote for a two-colour job. The figure-only question failed to display the diagram or identify the middle landmark. Its figure reference reached retrieval, but extraction recorded a refusal and the caption did not contain the landmark. Next target missing premises for calculations, extra mismatched rule variants, and authorized model access to PDF figure pixels. No product code changes or deployments during this evaluation.

### Exact citation fixes and cross-format browser check

Updated `app/orchestra/ai/ui_render/citations.py` to retain matching calculation premises from retrieved text, including whole-unit rules beside keyed rates and clock offsets that produce the stated cutoff. Statements about an undocumented rule no longer select a different rule merely for word overlap. Updated `app/yullo/services/sources/assets.py` to use the versioned public resource link for explicitly shared pasted notes and enable PDF page anchors for direct PDF URLs with PDF provenance. No API contract or database change.

Replayed the ten original Markdown answers against each turn's own captured passages. The old selector reproduced all ten browser excerpt lists. Exact, sufficient support improved from 6/10 to 9/10. All 25 new excerpts were found on their cited original PDF pages. P1 gained the rounding rule, S2 gained the Gold boarding calculation premise, and X1 lost a mismatched standard-proof citation. S3 still lacks the landmark from the diagram. The previous four-answer regression replay also preserved its nine source excerpts.

Ran eight new, prespecified prompts in Chrome against four freshly ingested sources in an isolated published Space. Four of four pasted-note prompts passed across performing arts and manufacturing. Both NASA HTML article prompts passed. Both linked NASA infographic PDF prompts failed strict citation review. One correct answer used a different source missing Roman. A second answer incorrectly said the infographic omitted the Roman field of view; its retrieved table dropped that cell. The PDF link itself returned the original bytes with the correct page anchor. Overall 7/8 answers were correct and 6/8 had sufficient exact evidence. Saved 10 lookups and 80 ranked passage occurrences. First-attempt scores describe this sample only.

Next address subject/column provenance and missing cells in multi-column PDFs, then evaluate on new documents. Session artifact folder `aura-citation-replay` contains the per-turn before/after report and retrieval evidence. Local verification only; no deployment.

### PDF table recovery, document-scoped citations and isolated real-document check

Updated the existing PDF parser to carry a physically spanning data cell only through covered rows and recover aligned values from tables with a merged row-label column. The latter path retains the original table and emits additional page-bound rows with column labels. Updated the public response path to pass the visitor’s question to citation selection, scope explicit source references to authorized passages, filter displayed structured facts by source-item provenance, and improve support for table comparisons. Files changed in this pass: `app/orchestra/ai/ingestion/parsers/pdf_parser.py`, `app/orchestra/ai/inference/streaming.py`, `app/orchestra/ai/ui_render/{response,citations}.py`, `app/yullo/services/sources/assets.py`. New extraction applies on ingestion or reindex.

Verified two distinct local owners, names, Space IDs, URLs, databases and vector indexes. **HDFC Brochure Test Owner** owns **HDFC Brochure Review**, `/hdfc-brochure-review`, containing just the byte-identical official 101N139V02 brochure. **NASA Telescope Test Owner** owns **NASA Telescope Review**, `/nasa-telescope-review`, containing the infographic PDF and the size comparison article. Each was asked about the other corpus; neither provided the other source's data, and every retrieved passage on all nine turns belonged to the expected Space and source inventory. Mixed diagnostics are excluded. Keep the distinct fixture identities in subsequent comparisons.

The ten frozen answers reproduced all 25 previous excerpts using their actual turn retrievals (9/10 before and after, remaining landmark miss). The two NASA browser answers improved from 0/2 to 2/2 with sufficient page-one infographic rows. The final independent HDFC Chrome run had four correct answers and two fully supported answers in five. The 5 Pay/8 Pay comparison and the Fixed Term/Whole Life eligibility table passed. The free-look response omitted the definition linking internet sales to distance marketing, both loan lookups missed the page-22 provision, and the waiver answer included an unrelated premium-payment excerpt. Thus the real-document results were 4/7 with exact evidence. Next isolate retrieval recall for short direct provisions, and evaluate omission of definitions and extra excerpts on new prompts. Browser captures, identity records, opened-source verification, per-turn retrievals and scoring are in the session artifact folder `aura-isolated-pdf-review`. No production deployment or reindex.

### Five-prompt HDFC citation repair

Updated `app/orchestra/ai/knowledge/hybrid_chroma.py` to recover one passage for an emphasized query term that is absent after reranking. The bounded lookup reuses the embedding and the original Chroma authorization filter and favors a matching section heading. Updated `app/orchestra/ai/ui_render/citations.py` to associate a quoted rule with its same-document example definition and match numeric minimums with their units and qualifying rule.

Reran all five frozen prompts in desktop Chrome using a freshly ingested local HDFC Brochure Review fixture with a dedicated test owner and the HDFC brochure as its only source. Strict answer plus citation score improved from 2/5 to 5/5. The first loan lookup returned the page-22 prohibition at rank one. The free-look answer included the definition covering internet sales, and the waiver answer showed only the page-8 eligibility rule. Both previously passing prompts remained correct. All nine displayed excerpts were verified against the original PDF text or merged table cells, and all five source-opening requests returned the original PDF bytes. Replaying the separate ten saved answers left all 25 earlier excerpts unchanged. The five known prompts meet 90% for this run; generalization awaits an unseen benchmark. The session artifact folder `hdfc-five-prompt-review` contains the before/after report, browser captures, page checks and actual retrievals. No deployment or production data changes.

### Unseen HDFC citation benchmark

Froze ten new questions, reference answers and a strict per-question rubric before opening the local HDFC-only Chrome chat. Each question received one attempt in a fresh guest session. The freshly ingested PDF was the dedicated test owner's only Space source. No product or prompt changes were made. Eight of ten answers were correct and five had complete, exact citation support, below the nine required. The five passes covered instalment conversion, a surrender factor absent from the document, two rider UINs, the aircraft-passenger exception and assignment refusal.

Checked all 26 displayed excerpts against the original PDF, including visual table cells. Twenty-five preserved source content allowing layout normalization; one eligibility header was garbled. All 14 source-link fetches returned the original PDF bytes. Saved all 16 lookups with 128 ranked passage occurrences, linked to the first-attempt answers, screenshots and individual excerpt judgments in the session artifact folder `hdfc-unseen-ten`. For grace periods and revival interest, the first-ranked passages contained evidence omitted by the displayed quotes. The year-eight payout row was absent from the ranked text, one percentage calculation was wrong by a factor of ten, and the revival answer broadened an approval condition. Next work is generic numeric verification and claim-level evidence selection for rows, conditions and comparisons. Cross-document performance remains unmeasured in this run.

### HDFC ten-question citation repair and browser replay

Updated the existing document chat path in `app/orchestra/ai/knowledge/hybrid_chroma.py`, `app/orchestra/ai/ui_render/{citations,document_evidence,response}.py` and `app/orchestra/ai/prompts/yullo/composer.py`. Retrieval can recover a specifically requested row using the same authorized source, page and column headings. The response tool resolves selected phrases against actual retrieved sentences or rows and calculates bounded decimal expressions with explicit scale units. A final check can add a unique source row or comparison that supports the written answer. The existing automatic citations remain available as a fallback. No schema change or deployment.

Replayed the ten frozen questions in fresh Chrome guest sessions in a dedicated local HDFC-only Space. The first diagnostic rerun recovered the year-eight data at rank one but omitted the row from the answer's quotes. After adding final-answer coverage checks, the full browser replay improved from 8/10 to 10/10 correct answers and from 5/10 to 9/10 with complete, exact citations. All five original misses passed. U06 regressed: its correct factor referral was combined with a neighboring formula for a different option. All 28 final excerpts matched the linked original text or table cells, including that contextually misleading excerpt. The 13 link fetches returned the original bytes. Median first visible text was 5.9 s before and 4.1 s after. Separate saved-answer regression checks retained the same excerpts across 18 earlier cases. These are local replay results on known prompts. Next check formula-to-prose boundaries and evaluate with an untouched document set. The session artifact folder `hdfc-citation-repair-ten` contains per-case answers, captured retrievals, page checks, calculator call counts, screenshots and the diagnostic rerun.

### Formula boundaries and cross-industry holdout

Updated `app/orchestra/ai/ui_render/citations.py` and `app/orchestra/ai/ui_render/document_evidence.py` so the verifier and fallback selector respect equation-to-prose and equation-to-heading boundaries while retaining wrapped operands. No endpoint, prompt, ingestion data model or deployment changed. In the final dedicated HDFC Chrome replay, U06 quoted the page-10 referral alone and showed the correct Income Plus equation, option label and qualifying rule separately on page 9. All ten answers were correct and nine had complete exact citations. U04 omitted the fixed-term formula from its excerpts. The earlier 18 saved regression cases retained their excerpt lists.

Froze ten new prompts across three original public PDFs in a separate isolated Space before opening the industry chat. First exposure scored 7/10 answers and 4/10 with exact support. A fresh ingestion and confirmation after the HDFC heading fix scored 8/10 answers and 5/10 exact. Final exact scores were 4/4 for the USDA food-grading standard, 1/3 for Copyright Office Circular 42 and 0/3 for the FAA airport poster. Both industry runs used the same frozen questions; they are repeated measurements on ten cases. Named table rows were missing or transcribed incorrectly on the image-only poster; the photography answers omitted decisive creation-year or publication-status wording. Prioritize recovering complete visual rows with their original column headers and checking each material claim against the selected quote. The local artifact folder `document-boundary-review` contains first attempts, confirmation, source links, page checks and ranked retrievals.

### Scanned rows and complete rule citations

The shared PDF parser now reads ruled scans using OCR word positions and the printed row and column boundaries. Each recovered value carries its column label, including spanning headers. The existing vision pass still reads illustrations and unresolved cells. The parser also keeps continuous bullet prose with inline font changes out of the span-based table heuristic. The OCR language is configurable and both backend Dockerfiles install English Tesseract. These ingestion changes take effect on newly indexed content.

Changed `app/orchestra/ai/ingestion/parsers/{pdf_parser,scanned_tables}.py`, `app/orchestra/ai/config.py`, both backend Dockerfiles, `app/orchestra/ai/knowledge/hybrid_chroma.py`, `app/orchestra/ai/ui_render/{citations,document_evidence}.py` and `app/orchestra/ai/prompts/yullo/composer.py`. The chat path can recover a requested limit or combination within the authorized document, restore compatible labels to a quoted row, preserve complete conditional bullets, and link both halves of a verified cross-page rule. The 18 saved regression cases retained their earlier excerpts. A separate synthetic manufacturing scan preserved both columns on all three rows.

Replayed the same frozen ten questions in desktop Chrome against three freshly ingested PDFs in an isolated local Space. Strict answer plus exact citation moved from 5/10 to 8/10. Intermediate live runs scored 7/10 and 8/10. The final run scored 3/4 food grading, 3/3 photography and 2/3 airport operations. Reviewed 24 displayed quotes, 11 actual lookups and 14 link fetches returning the original PDF bytes. The food packaging response correctly rejected the retail jug but omitted the separate five-gallon or 20-liter packing clause. The edge-marking response correctly described both surfaces but expanded the printed “twy” to “taxiway” in both quotes. Both missing pieces of literal evidence were in retrieval. Remaining work is to retain all applicable packing conditions and prefer the physical row over a vision paraphrase for the same record. The result is below 90% exact on this known replay. See the local artifact folder `scanned-table-review` for individual grades, complete before/after responses, original poster crops, browser screenshots and ranked retrievals. No production migration, reindex or deployment was performed.

### Full packing requirement and literal scanned rows

Changed the existing PDF parser, hybrid retrieval, document evidence verifier and Yullo prompt in `app/orchestra/ai/ingestion/parsers/pdf_parser.py`, `app/orchestra/ai/knowledge/hybrid_chroma.py`, `app/orchestra/ai/ui_render/document_evidence.py` and `app/orchestra/ai/prompts/yullo/composer.py`. New scan chunks carry their extraction origin. When a named row is missing from the retrieved grid snippets, one document- and page-scoped lookup can recover it. The verifier resolves a vision duplicate to the retrieved physical row when its key, columns and independent cell establish its identity. Adjacent affirmative and prohibitive requirements about the same subject and measured threshold can be quoted together. These rules contain no brochure-, industry- or question-specific substitutions. Existing scans need reindexing for extraction-origin metadata.

Replayed all ten frozen questions in desktop Chrome, one fresh visitor context per prompt and the same three PDFs in an isolated local Space. The previous 9/10 complete answers and 8/10 exact-citation passes improved to 10/10 on both measures. All eight earlier passes held. X03 displayed both original packing sentences including the five-gallon or 20-liter minimum. X08 displayed both physical rows with “twy edge”. All five poster quotes were matched to the actual retrieved OCR rows and visually checked. Reviewed 25 quotes and verified the original PDF bytes for all 14 browser source requests. The 18 prior saved-answer regression cases retained their quotations. The artifact folder `packing-and-scan-replay` contains the full before/after comparison, screenshots, ranked retrievals, grading rubric and original-page crops. Verification covers these known prompts on the local build; production and fresh unseen-document accuracy remain unverified.

### First attempts on three more public documents

Ran ten frozen questions once each in fresh desktop Chrome visitor sessions on the local build. The isolated Space held the USDA 1979 honey report (image-only PDF), the NPS dry microclimate guide and the ticketing extract from DOJ Title II. The previous tuned replay scored 10/10. This new set scored 7/10 complete answers and 4/10 answers with complete exact quotations. By document (correct answer / exact support): USDA 1/3 and 0/3, NPS 2/3 and 0/3, DOJ 4/4 and 4/4. Reviewed all 22 displayed quotes against the originals and verified PDF bytes for all 11 browser source requests. The local artifact folder `unseen-industry-holdout` contains the frozen rubric, ten ranked retrieval traces (13 lookups), screenshots, original PDFs and per-quote judgments.

The indexed scan misread a California production value, another answer confused production with stocks, and two correct museum answers lacked the decisive quoted evidence. Remaining work includes verifying row values against page images and preserving operative clauses through excerpt selection. No product code or endpoints changed during this evaluation.

### Physical scan columns and complete museum rules

Updated the existing parser, retrieval and citation paths in `app/orchestra/ai/ingestion/parsers/{pdf_parser,scanned_tables}.py`, `app/orchestra/ai/knowledge/hybrid_chroma.py`, `app/orchestra/ai/ui_render/{citations,document_evidence}.py`, `app/orchestra/ai/prompts/yullo/composer.py` and `app/orchestra/ai/config.py`. Ruled hierarchical headers, units and aligned numeric cells can now be read by position; cell agreement is checked with OCR and an independent transcription or orthogonal OCR reads. Native two-column prose preserves qualifying text across column breaks. Descriptive source matching and final citation coverage can recover a named row and its relevant cells or a complete rule including its exception. No document-specific answers, endpoint changes, migrations or deployment.

The ten frozen prompts on the USDA honey scan, NPS conservation guide and DOJ ticketing extract improved from 7/10 complete answers and 4/10 exact-supported answers to 10/10 on both measures in fresh desktop Chrome sessions in an isolated local Space. Exact before/after by source: USDA 0/3 → 3/3, NPS 0/3 → 3/3, DOJ 4/4 → 4/4. Reviewed 24 quotes against the printed originals and verified original PDF bytes on all 12 browser source fetches. The saved-answer regression replay retained all 18 previous excerpt lists. The session artifact folder `industry-repair-replay` contains the before/after report, both sets of ten retrieval traces, screenshots, frozen rubric and originals. Existing PDFs need reindexing to gain newly extracted rows and reading order. Some unquoted OCR header text was still imperfect; the benchmark only establishes performance on these ten known questions.

Home network layout — YulloPulse.tsx now places peers on distinct spokes, shows names and supports bounded pointer dragging. Positions reset on reload. TypeScript passed. A browser fixture with 12 Spaces verified drag without selection and click to select. Signed-in Home verification remains pending.

Home Review facts routing — corrected the Knowledge destination in ui/src/yullo/home/actionResolver.ts. Verified the action with React Router against the registered authenticated Space and Knowledge routes, including Space ID propagation. Signed-in browser click pending.

Home network layout: YulloHome.tsx gives the graph the full content row and removes the Right now panel. Verified in the signed-in browser with 12 Spaces and a 974px network region.

### Public launch readiness review — main at fce437b7

**Hold public launch and owner invitations.** Current main, local work and public deployment differ. This review used read-only production requests, browser review, GitHub run logs, a read-only local migration query, local TypeScript and a temporary Vite build. Report only. Existing unit suites need approval to run locally.

1. **Release candidate.** GitHub [run 50675251049](https://github.com/akhilsahu/support_triage/actions/runs/50675251049) passed the frontend job. The backend had 387 passes and three Appearance preview failures at the gallery query's nested transaction. VPS deployment was skipped. Check the async session fixture and real persistence path. Reconcile the three missing commits with 161 modified and 38 untracked local files, including overlapping migration and Appearance work. Require green CI on one candidate. Local DB revision f5c6d7e8f9a0 trails f6d7e8f9a0b1. Verify staging migration, backup and restore, production schema and search index continuity.
2. **Signup.** Live Google, phone and email entry points render. The workflow writes generic SMTP settings but omits Yullo mail and SMS settings. Missing Yullo SMTP credentials and mock SMS can log codes. OTP routes ignore false delivery results. Remove sensitive logging, handle missing settings and delivery failures, and confirm real delivery for all enabled options. Check first-time signup, draft recovery, publication and guest access on iOS and Android. Prior Google origin failure applied to localhost. Delivery and live Google completion remain unverified.
3. **Release surfaces.** Live Yullo renders the older hero. Initial HTML on root, claim and Explore identifies Support247, as do robots and sitemap. The share PNG route serves HTML and www failed DNS lookup here. Local browser-style HTML and built Yullo title and PNG are correct. Verify both products and link previews after rollout. Public health reports healthy. Privacy, terms and contact pages render.
4. **Trust and cost.** Recheck hidden parents, opt-out, revoked documents, private facts and cross-Space separation on this candidate. Rehearse Redis failure and restore. The workflow omits YULLO_AURA_DAILY_LIMIT and AI_USAGE_PRICING. Verify a finite budget, cost reporting and provider caps. Use fresh questions for claim accuracy. The latest known 10/10 citation replay followed tuning on those documents.
5. **Pilot.** Production Explore showed zero public listings. Local Explore showed the sample fallback. Invite three consenting owners after the blocking checks, verify each Space's public actions, answers and discovery choice, and observe a guest question per Space. Expand to 10–20 after a stable first day. Measure voluntary sharing and useful outside questions at day seven. Populated Beacons, mobile geolocation, real booking handoffs and recovery during search failures still need candidate verification.

### Yullo OTP delivery
Email and SMS send endpoints now return 503 when dispatch fails and invalidate the failed code so the visitor can retry. Mock delivery and returning a development code require a loopback request in development. Provider failures log status or error type without logging provider bodies. Verified both handlers with mocked providers and checked the loopback guard. Production deployment and delivery verification remain pending. Yullo uses Evaliara’s Meta authentication template delivery pattern. Set YULLO_WHATSAPP_ACCESS_TOKEN, YULLO_WHATSAPP_PHONE_NUMBER_ID, and YULLO_WHATSAPP_OTP_TEMPLATE in the Yullo deployment with a sender authorized for the existing Copy code template. YULLO_WHATSAPP_OTP_LANGUAGE defaults to en_US. India uses SMS. International visitors can choose SMS when WhatsApp is configured. Both use the same phone verification flow. Mock verification covered channel routing and failure handling. The live yullo.co auth API does not advertise WhatsApp yet.

Localhost SMS now uses the mock sender before choosing a live provider. The phone challenge explains that no SMS was sent. The development code is available in the localhost response for DevTools. Verified the localhost API returned a code for a fictional number and TypeScript passed.

Production SMS diagnosis: the successful deploy at 667a9cc5 had no Fast2SMS settings in its generated environment. The deployment workflow now forwards FAST2SMS_API_KEY and FAST2SMS_OTP_ID from repository secrets to the API container. Both secret names were absent when checked. Delivery verification requires configuring the production key and approved OTP template, deploying the workflow change, and confirming receipt on a test phone.

Yullo can now use Evaliara's Message Central VerifyNow pattern for Indian SMS. The deploy workflow selects it when MESSAGECENTRAL_CUSTOMER_ID and MESSAGECENTRAL_AUTH_TOKEN are configured, otherwise keeping Fast2SMS. Redis stores the provider verification ID with a five-minute expiry and enforces cooldown, attempt limits and single use. SMS from localhost development keeps the mock path. A local Redis check with a mocked provider confirmed routing, throttling and replay prevention. Live delivery still needs production secrets, deployment and a receipt check.

Yullo browser branding updated locally. Both HTML entries, RouteSeo and PublicYulloLink now use the transparent header logo for tab and touch icons via productIcons.ts at runtime. Type check and build passed. Chromium verified decoded icons on Explore, Auth and the Support247 homepage. Public handle path and production not verified.

Home SpaceRow in YulloHome.tsx restored Continue setup for drafts and Open Space for live Spaces. Both retain theme primary text. Status and routing unchanged. Checked token contrast in all four themes and reviewed diff.

Your Spaces now uses components/home/SpaceList.tsx from YulloHome.tsx. Swipe left or use the row menu to reveal Delete. A dialog names the Space and offers cancel, archive or permanent deletion via the existing DELETE /spaces/{space_id} action. TypeScript passed. Local Chromium checks at 390px and 1004px used sample data and intercepted requests to verify swipe, vertical scrolling, cancel, row menu, subspace conflict and confirmed delete. No real Space was changed. Live persistence unverified.

SpaceList also handles horizontal trackpad wheel gestures. Verified on the local /yullo/home route in fresh Chromium at 1004px and 390px with mock account and Space responses. Touch swipes and horizontal wheel events revealed Delete and Cancel dismissed confirmation. Existing signed-in tab not accessed.

## Managed Spaces pilot

Implemented locally as a separate module. The retired bootstrap runner remains retired.

- Backend lives in `automation_management/be/`. The main API mounts its FastAPI app at `/management` in `app/main.py`. Alembic revision `8a79d451b321` adds only `yullo_bots` and `yullo_bot_runs`. Apply the migration before enabling the feature. No existing Space is claimed.
- Use a dedicated Yullo operator signed in through the normal email or Google flow. Configure the API and worker with `YULLO_AUTOMATION_ENABLED=true` and `YULLO_AUTOMATION_OWNER_ID` set to that operator's verified user UUID. One operator owns three independent managed Spaces. Never assign the UUID of an ordinary user's account. The default is disabled. Set the flag to false and restart both processes to disable access and new work. Existing published content retains normal Yullo visibility.
- Install clients with `npm ci --prefix ui` and `npm ci --prefix automation_management/fe`. Run `./start.sh all` to launch the shared API (API_PORT 8001), main UI (WEB_PORT 3000), operator UI (BOT_PORT 3100) and one worker. Plain `./start.sh` still runs the API with its existing dependencies. For separate scheduling use `python -m automation_management.be.worker` only when the combined runner is absent. The worker checks the durable queue every 15 seconds by default. Each active bot checks hourly by default. The worker uses `get_async_openai_clients` with `YULLO_AUTOMATION_MODEL` (default gpt-4o-mini). Configure a vision-capable provider for photography. Normal ingestion needs blob and vector storage, and guest chat needs the configured Agno session database.
- Standalone operator entry `http://127.0.0.1:3100/admin/bot` in `automation_management/fe/src/`. Its own Vite app proxies only /management to the shared API. Production hosting needs a matching reverse proxy and VITE_PUBLIC_ORIGIN for public links. No account menu, regular login, onboarding or private editor navigation. Live links open public pages. Provide a unique random key (e.g. openssl rand -hex 32) to the API via YULLO_AUTOMATION_OPERATOR_KEY. Keep this server secret separate from the frontend build. Enter it at sign-in over HTTPS or on local loopback. It stays in memory until sign-out or reload. Rotate by replacing the server key and restarting the API. Normal Yullo sessions grant no panel access. Use a dedicated configured owner for the underlying Spaces.
- Under `/management`, GET access, bots, bots/{id}, bots/{id}/sources, bots/{id}/content, bots/{id}/runs and usage. POST bots, bots/{id}/sources, bots/{id}/sources/test, bots/{id}/run, pause and resume. PATCH bots/{id} and content/{id}. POST content/{id}/approve or reject. Bearer key, configured owner and revision checks apply. No cookie authentication. Verified the separate entry at 534px in Chromium, missing and incorrect keys, three content lists, panel-only API calls, sign-out and regular sign-in screen.
- Create each private profile, check its settings, then resume. Lens Stories uses camera metadata and vision on public-domain or CC0 Commons thumbnails. Learn Daily uses MIT course and lecture descriptions. Fit Everyday uses WHO fact sheets. Additional course and fact sheet URLs are restricted to approved paths. Limits are 3, 3 and 2 drafts per local day. Exhausted sources skip generation. Review the source, rights and draft before approving. Approval publishes the parent and posting through Yullo, queues separate knowledge in each Space and activates a 24-hour worldwide Beacon. Pausing stops drafting and approval. It does not withdraw published posts. Use normal Space management to withdraw them.
- Before panel separation, verified migration up/down/up and live generation in isolated local PostgreSQL, real email-code flow with local delivery, operator isolation, CSRF, duplicate and stale requests, quota, pause/resume, source checks, edits, rejection, publication, six ready knowledge items, three worldwide Beacons and grounded guest chat. Chromium checked 320, 390 and 1200 px. UI type check and build passed. Focused pytest run covered `tests/unit/yullo/test_managed_spaces.py`, spaces, identity and ingestion (19 passed with asyncio test and fixture loop scopes both session). In-process managed ingestion is serialized to avoid cold Chroma initialization races.
- Separation verified via `python -m automation_management.dev` with isolated demo data and API lifespan disabled. Chromium checked key rejection, all three content lists, sign-out and regular auth screen. Both builds and 8 bot tests passed. Missing key returned 401 and old API route returned 404. Shell syntax checked, full Docker startup untested.
- Remaining verification includes production deployment, external email, distributed workers and long-duration scheduling. Token counts and configured estimates cover successful draft responses only. Missing pricing stays unknown. No normal database migration or production publication was performed.

### Managed profile setup
- Completed in automation_management/be/{publisher,profiles,api}.py, be/assets and fe/src/ManagedSpaces.tsx. Creation provisions a scoped logo, cover, three illustrated portfolio entries, a generated PDF and a reference link. The two sources queue after commit. Layout and content use curated templates, with no extra model call for design.
- Settings uses POST /management/bots/{bot_id}/profile for blank designs and POST /management/bots/{bot_id}/booking for one operator-supplied public HTTPS scheduling link. Both require bot and parent revisions. Existing designs and custom bios are preserved. No booking service or availability assumed.
- Local demo profiles updated. Verified all six new sources ready, all three public pages with four loaded photographs at 390 and 1088 px, clean provisioning for all three kinds, repeat setup rejection and HTTP rejection/HTTPS acceptance in an isolated rollback. Frontend build and backend lint passed. No production changes or live booking links.
- Profile design update in automation_management/be/profiles.py and public components AuraIntro.tsx / aura-intro.css. Opt-in identity variants syllabus, exhibition and panorama show the logo only in the top bar. Distinct vector marks and layout defaults shipped for new profiles and applied to the three unchanged local demo designs via Identity and Appearance services. Verified 886px and 390px Chromium views, UI build and backend lint. Production profiles unchanged.

### Recent posts in Appearance — implemented
- AppearanceInspector, presentation/schema, PublicLinkPreview, AuraIntro and RecentPosts use the optional dynamicPosts switch on parent Spaces. The appearance API and Aura types carry recentPosts. Off by default, hidden when empty, three previews expandable to ten.
- app/yullo schemas/appearance, services/spaces/hierarchy, api/public and appearance_preview persistence and generate_appearance_suggestions reuse existing editor and public Space endpoints. Fetch live direct posts by publication date on load. No migration, polling or model call required.
- Verified Chromium desktop/mobile preview on/off and simulated empty response, isolated save/public read/post navigation with rollback, frontend build and diff check. Existing backend lint findings unchanged. More than three posts not browser-tested.
- Post questions implemented in RecentPosts, PostQuestion and AuraComposer. Added the public post ID to hierarchy projection, appearance schema and Aura types. Each card opens its own post thread with an optional text quote, using existing public path lookup, post chat and owner preview endpoints. Threads remain while the card is mounted. No parent history or URL changes.
- Verified the build, diff check, Studio preview and 390px Chromium public chat with two real replies and reopening. Public test enabled the feed in the browser response only. Studio used DOM activation because the scaled frame misdirected the automated click. No production changes.

### Appearance visual direction — Learn Daily pilot
- Added design_tools.py under app/orchestra/ai/appearance_preview, invoked from generate_appearance_suggestions.py with existing initialization/rebuild endpoints. The set_composition and assign_artwork tools share one bounded thumbnail request with provider fallback. The reviewer checks subject overlap, card indices, uniqueness and scoped asset resolution. Updated the reader label example in prompts.py. app/yullo/config/appearance.py exposes YULLO_APPEARANCE_DESIGN_TOOLS_ENABLED and YULLO_APPEARANCE_DESIGN_IMAGE_LIMIT (default 8).
- Applies to unlocked, unstyled root galleries with grounded portfolio cards and at least two distinct active uploads. Skips imported feeds, protected designs, film galleries and specialized dining layouts. AuraIntro.tsx and aura-intro.css compact oversized openings and fall back to readable text on automatic image failure.
- Learn Daily only, isolated rollback with predefined layout and image assignments excluded. Both tools called. Three illustrated lessons vs one previously, equations mapped to math, 22.7s in one run. Studio desktop/mobile rendered without horizontal overflow, injected image failure and oversized hero checks passed. 16 unit checks, frontend build, new module/config lint and diff check passed. No deployment or live edits.
- Existing content provider response failed validation and recovered via grounded entity fallback. Investigate schema mismatches separately. Other profiles and providers unverified. Review uses model thumbnail analysis, deterministic checks and browser measurements, not a second screenshot model.

### Fresh managed photography Space check
- Created a private, paused Lens Stories through POST /management/bots under a separate isolated demo operator. Confirmed anonymous lookup returns 404. Both PDF and Commons URL ready, 48 web images, zero structured facts. Appearance ask returned the correct negative-space exercise.
- Managed creation still uses setup_profile's curated three-card design. Tested initial AI generation separately in rollback excluding saved styling and applied cards. Studio desktop/mobile loaded all 12 imported images without horizontal overflow, but imported_profile_gallery replaced the three exercises with Commons items labeled Selected work. The work: exclusion skipped design_tools. Pending differentiation of reference material from owner portfolio and integration of AI into managed setup. No product code or publication changes.

### Wander Notes — private travel pilot
- Added travel to automation_management/be/{config,api,profiles,providers,travel,worker}.py, assets/travel and fe/src/ManagedSpaces.tsx. Existing POST /management/bots creates an independent creator profile with eight NPS park resources, eight named uploads, linked portfolio entries, planning notes and an illustrated four-page PDF. Appearance Studio generates the first design on demand. Added Destinations to the shared design_tools.py heading choices. No preset, migration or changes to existing profiles.
- Isolated showcase Space 494c61f6-f87a-4485-a23d-8d43ae9f956a is private. Scoped tick queued one Yosemite AI draft for review. Hourly checks, four drafts/day maximum, no auto-publication. Restart via normal development runner for regular scheduled operation.
- Verified panel, both ready sources (21 extracted facts, not individually reviewed), 8 live source checks and unchanged repeat, 8 PDF links, Utah chat response, both design tools, desktop/mobile first preview with four matching destination cards and no horizontal overflow. The additional guide card repeats the Arches photo. Managed tests 8 passed, panel build and backend lint passed. No direct booking provider supplied. No publication or full-hour soak test.

### Creator art direction
- Updated appearance_preview/{generate_appearance_suggestions,visual_style,layouts/creator,design_tools}.py and public/components/aura-intro.css. First design and eligible rebuilds reuse the style call for a bounded contact sheet and titles. Lookbook, streetwear, journey and expedition use the existing identity variant and sampled colors. Gallery review retains the chosen direction while assigning uploads. No migration or new endpoint.
- 17 appearance checks passed, frontend build and scoped lint passed. Isolated Wander Notes rollback picked journey, four file matches verified. Fictional fashion captions selected lookbook. Chromium layout fixtures at 390 and 1100 px had no horizontal overflow. Live Instagram import and reel playback not retested. Existing saved profiles unchanged.

### Yullo production bot routing and scheduler
- Local changes only. ui/vercel.json builds automation_management/fe separately into /admin/bot/ and forwards /management/* to the existing API on Yullo hosts. ManagedSpaces.tsx uses the current production origin by default. Vercel must allow build access outside ui/.
- .github/workflows/deploy.yml checks panel builds, validates enabled settings, activates the automation profile or stops the worker on disable. deploy/docker-compose.prod.yml reuses the backend image for the scheduler. .dockerignore excludes panel sources from the backend image. No migration change.
- Verified both builds, route matching and assets locally, production origin fallback, workflow syntax, enabled/disabled/missing owner checks, Compose service selection and worker import/query compilation. Docker daemon unavailable for container startup. Pending deployment, production owner UUID, activation, verification of protected API, panel and scheduler. No production changes.

### Managed Space creation and editing
- Yullo account access (local) — automation_management/fe/src/{BotPanel,ManagedSpaces}.tsx, fe/vite.config.ts, automation_management/dev.py and ui/src/yullo/screens/YulloAuth.tsx support Continue with Yullo and return to the separate panel. Exit panel leaves Yullo signed in. Site analytics remains operator-key only.
- automation_management/be/{api,publisher,worker}.py — GET /management/access and /management/bots resolve the signed-in owner or explicit operator. POST /management/spaces/{space_id}/enable attaches one paused description-based bot per owned active top-level Space, preserving visibility and content. Resume starts scheduling after a description is present. Scheduler checks ownership for every account.
- Admin build, UI type check and 8 existing tests passed. Temporary PostgreSQL rollback verified account isolation, CSRF, repeated enable, analytics access and scheduler selection. Browser sign-in redirect, live AI and deployment pending. No new migration.
- Compact editor update — automation_management/fe/src/{SpaceEditor,ManagedSpaces}.tsx and panel.css mirror the main profile type choices, group optional settings and separate draft source from profile identity. GET /management/bots in automation_management/be/api.py lists the configured operator’s active non-archived top-level Spaces without bots separately. Open Space requires normal owner sign-in and never adds automation. Admin build and lint passed. Local browser preview with sample data confirmed list, blank profile, business selection, generated link and review. Rolled-back PostgreSQL check verified owner isolation and no duplicates. Deployment pending.
- Update — automation_management/fe/src/{SpaceEditor,ManagedSpaces}.tsx now defaults to Your work → Profile → Review for any category. Templates remain optional. automation_management/be/{api,config,publisher,providers,worker}.py support custom via POST /management/bots/space, existing edit routes, source preview and scheduler. Custom drafts use only the Space description, with duplicate prevention. Resume requires a description. Regular user Spaces stay outside the operator scope.
- Admin build and 8 existing tests passed. Isolated PostgreSQL rollback verified four purposes with the same category, edits, empty preset knowledge and description deduplication. No live model call or deployment. No migration needed.
- Implemented locally in automation_management/fe/src/{ManagedSpaces,SpaceEditor}.tsx and automation_management/be/{api,publisher,space_form}.py. Add bot selects one of four topics, preloads the Space form and reviews before creating the private, paused pair. Edit Space retains saved knowledge and accepts additional links, notes and a file. Appearance opens in the owner's Yullo session.
- Operator routes POST /management/bots/space and GET/PATCH /management/bots/{bot_id}/space use existing identity and source services. Original POST /management/bots still supported. New owners complete onboarding during provisioning.
- Migration b4287ed214aa replaces the one-bot-per-topic constraint and marks existing active managed Space owners onboarded. Rollback requires resolving any repeated topics first and preserves completed onboarding.
- Verified in temporary PostgreSQL with isolated blob storage. Scoped backfill, repeat topics, conflicting handles, revision and ownership checks, identity and source retention passed. Browser checked topic selection, review, cancel and editing. Eight existing tests passed, panel build and scoped lint passed. Background dispatch captured in the integration check. External ingestion, live appearance and production deployment pending.

### Profile links and event follow-ups
Implemented locally in ProfileLinks, AuraIntro, UpcomingEvents, PublicLinkPreview, entity presentation, appearance persistence, hierarchy, public API and prompt composer. Studio and public profiles share socialLinks, including the directly public official website. Upcoming event cards open the event or ask Aura in the parent chat. POST /spaces/{id}/appearance/ask and guest chat recheck recent mentions against live direct-child listings without reading child knowledge. Empty map fields no longer break cards.
Verified in isolated PostgreSQL and Chromium at 390px and 1440px with real model replies, profile tabs, event selection, follow-ups and LinkedIn answers. Private child excluded. Schedule toggle checked on both APIs. 46 focused backend tests, 6 frontend tests and build passed. External destinations blocked during checks. Production verification pending.

Local multi-event verification (test only). Field Studio with Lantern Walk and River Sketch plus one private child. Chromium at 390px and 1440px, preview and public chat. Card selection A to B to A gave 12/12 correct unnamed follow-ups across four completed runs. After a verbal switch to “the other event” all four returned the correct venue, but the next packing question reverted to the previous event in both public runs and mobile preview. Chronological first/second checks passed in desktop public and mobile preview. One initial desktop click timed out before chat readiness. Pending explicit session-scoped selection and revalidation after verbal switches. No application changes.

### Subspace selection follow-up — implemented locally
Resolved the verbal switch failure above. The conversations adapter records the selected ID with completed public replies, filtered from replay and UI. Appearance /ask carries it per preview thread through DraftQuestion, preview.py, useAuraChat and AuraMessage. Public chat preparation uses conversations/subspaces.py and spaces/hierarchy.py to resolve references and revalidate current direct-child listings. No schema migration. Only public listing data is used.
Local Chromium, real model, isolated Field Studio. Final two-event runs at 390px and 1440px in Appearance and guest chat answered 12/12 unnamed packing questions correctly through verbal switches and switch-backs. First/second list references, two services and three-event clarification followed by selection passed. 51 backend checks and UI build passed. Other child types share the resolver and remain individually untested. Deployment pending.

### Vint Club and New Year Eve Bash 2027 — local verification
Created isolated /vint-club and /vint-club/nye-2027 via Space, Identity, onboarding sources, entity confirmation, Appearance assets/initialize/save and launch APIs. No production writes or endpoint changes. PromptStarters.tsx now wraps long questions within available width after 5px overflow at 390px.
Chromium 390 and 1440, Appearance and guest, both pages. All eight intro checks passed with decoded images and no horizontal overflow. Parent event selection and unnamed follow-up returned correct time, venue and ticket action in four chat checks. Zomato import 52.9s, club initialization 4.57s. BookMyShow 16.4s, event initialization 29.21s. Investigate gallery fallback, preview provider failure and missing extracted event facts. Event uses structured details and District artwork. End time omitted because listings disagree. Social links saved as destinations only. No deployment.

### Vint Club fresh URL-only retest (local)
Implemented owner POST /api/v1/yullo/spaces/{space_id}/event-draft in space_forms.py and Fill from link in Subspaces.tsx. sources/events.py reads single dated physical schema.org events, sources/preview.py and spaces/quick_context.py preserve named evidence. Updated inference config, source_extraction.py, scraper/service.py and app/config.py for batch references, unique quote matching, bounded quick fetch and concurrent batches. Appearance generation, suggestions and persistence request compact supplemental content on structured subspace initialization.
Isolated /vint-club-verified and /vint-club-verified/nye-2027-verified. Public schedule enabled explicitly. Zomato 29s, club preview 3.96s, draft 3.54s, form processing 16.5s, listing 16.9s, event preview 12.97s including successful 2.19s provider response. Form 4/4 and listing 7/13 accepted, six additional suggestions lacked subject evidence. Chromium 390/1440 studio and guest checks passed for both pages, mobile guest follow-up retained date, place and ticket link. 28 focused tests passed. Remaining issues include repeated overview details in supplemental highlights, variable crawl latency and unsupported ambiguous listings. No production changes.

### Fresh event evidence and duplicate highlights
Updated sources/events.py, spaces/quick_context.py, sources/preview.py, config/inference.py and knowledge/extraction/source_extraction.py for exact heading/list evidence and batch-local references with four/five-field responses. Updated appearance_preview generation, suggestions, persistence and shared AuraIntro/SubspaceLanding for distinct supplemental content, including existing pages. No endpoint or schema changes this pass.
Local /vint-club-58c740/nye-2027-58c740, fresh isolated account, input links only, opt-in schedule enabled by script. Club 21.7s and first preview 3.5s. Event draft 3.12s, form 8.6s, listing 13.7s, preview 10.59s. 8 form and 15 listing facts accepted with 4 duplicate proposals each and zero rejections. Eight listing highlights remain extracted pending review, so the public view showed details once and no supplementary section. Verify optional approved highlights after owner review. Previous controls confirmed duplicate removal on two existing test events. Chromium 390/1440 preview and guest passed all eight renders, booking and event links, no overflow or broken intro images. TypeScript and 28 focused tests passed. External media latency varied significantly (one parent 118.5s). No deployment.

### Verified multi-value defaults and first preview
Shared Yullo sources/fact_review.py checks literal list entries against the named subject and list heading in the active indexed passage. Single-value conflicts, source visibility, exclusions and owner decisions remain gated. Updated generate_appearance_suggestions.py, schemas/appearance_preview.py and UI appearance/preview/types.ts to allow up to 12 cards for fact-backed lists. No new endpoints or migrations.
Fresh isolated /vint-club-90ab25/nye-2027-90ab25, URLs only. 8/8 highlights verified auto_from_source and visible exactly once on initial Appearance and guest page at 390 and 1440. Club link, ticket CTA, images and widths passed. Club import 19.3s, draft 3.19s, form 7.4s, listing 12s, event initialization 8.09s. 15 listing facts accepted, zero rejected. Separate form had 8 accepted and 4 malformed model candidates rejected. 38 focused tests and TypeScript passed. No existing Spaces reprocessed or production deployment.

### Event halo
PublicSpaceExperience.tsx and aura-intro.css now apply theme-derived drifting glows on event canvases, honoring disabled intensity and reduced motion. Chromium checked the selected Vint Club event at 390/814 public and 390/1440 Appearance, including reduced motion, and verified no event halo on its parent. TypeScript passed. No backend or saved configuration changes. Dark variants and chat dimming not separately exercised.

Local multi-event check — Added indigo-demo and garden-demo under vint-club-verified through the isolated Space API. Both posters, schedules, halos and reduced motion passed at 390 and 1440 px in Appearance and public views. Switching cards then asking for room/time passed in mobile public and desktop preview. Both first previews used the same Lagoon fallback despite different posters. Artwork-specific palette selection remains open. No endpoint changes.

LocationMapPreview.tsx — Increased map height and moved the external link below attribution. Verified Garden Brunch on localhost:3000 in public and Appearance at 390 and 1440 px. The temporary 127.0.0.1:55529 origin returns RefererNotAllowedMapError and retains the link fallback. No API changes.

### Site-wide analytics — local implementation
- ui/src/yullo/analytics/SiteTracker.tsx mounts through ui/src/App.tsx only on Yullo. The default sink records yullo.co and www.yullo.co pathname changes, visible time and external referring domains. Excludes local/admin pages, common crawlers, DNT/GPC, query strings and fragments. Private Space IDs are grouped. VITE_YULLO_ANALYTICS=off disables the browser sink. Disclosure in config/publicPages.ts.
- app/main.py binds site_router(authorize=analytics_access) to the existing operator dependency. Replace authorize, repository or geolocate independently in app/yullo/api/site_analytics.py. POST /api/v1/yullo/site-analytics/views is public telemetry with unverified location hints. GET /access and /report under the same prefix require admin access. app/yullo/services/site_analytics.py supplies the PostgreSQL adapter. No user/Space links. Random per-tab identifiers estimate visitors. Cleanup runs in batches on new visits.
- automation_management/fe/src/analytics consumes an injected LoadReport. BotPanel supplies the operator session in memory and links to /admin/analytics. Inactive ManagedSpaces queries pause. ui/vercel.json and the panel Vite proxy handle direct access. Production routing and forwarding of geo headers remain unverified.
- Local database revision e7198a93f21c checked. New single head f1328b7c4de0, offline SQL generated only. Apply migration before enabling collection. Panel build and Python lint passed. Pending approval for isolated data, authorization, date range and browser checks. No deployment.
- Production follow-up — observed 0 → 2 views in one tab (/ → /yullo/explore) on /admin/analytics after refresh. Both locations were Unknown. Admin visits intentionally excluded.
- Local changes — automation_management/fe/src/analytics/{Dashboard.tsx,LocationMap.tsx,dashboard.css,report.ts} adds a hover/tap country map with bundled @svg-maps/world. app/yullo/services/site_analytics.py extends GET /report to all countries with tab counts and leading city. ui/api/v1/yullo/site-analytics/views.js forwards coarse proxy hints for POST /views. No schema change. Admin build passed (large dashboard chunk), JS syntax and Python lint checked. Pending local integration checks, deployment and verification of new visits through Vercel. Historical unknowns cannot be backfilled from these records.
- Visitor sessions — supersedes the anonymous-only design above. SiteTracker.tsx and ui/api/v1/yullo/site-analytics/views.js pass Yullo session and CSRF for version 2 POST /views. api/site_analytics.py resolves optional identity server-side. services/site_analytics.py joins current display names for admin GET /report?session_page=1. BotPanel.tsx and analytics/{Dashboard.tsx,report.ts,dashboard.css} display 20 expandable sessions per page, within the UTC date range, split by tab, account changes or 30 minutes away. Legacy/unverified visits show Not recorded. Updated config/publicPages.ts privacy copy.
- Checked local revision e7198a93f21c. New Alembic head b83c4f719a62. Both analytics migrations exercised and rolled back in isolated PostgreSQL. Verified signed-in, anonymous, legacy, missing CSRF, rejected submitted ID, protected report with test authorization, elapsed/visible time, country/city, inactivity and pagination. Verified browser expansion/collapse with that sample report, proxy forwarding with stub upstream, admin build, UI type-check and backend lint. Pending persistent migration, deployment and live end-to-end verification. No production writes for session testing.
- Session details — ui/api/v1/yullo/site-analytics/views.js masks IPv4 to /24 and IPv6 to /48 before forwarding. app/yullo/{api,services}/site_analytics.py validates and stores only network prefixes on POST /views. GET /report provides city, region, country, network, device, browser and OS in each page record. Admin analytics Dashboard.tsx and report.ts show these in expanded sessions, including anonymous and signed-in landing visits. Updated publicPages.ts privacy notice. Local revision e7198a93f21c checked. Migration ae4123c50df9 tested with rollback only. Admin build, proxy masking and isolated database checks passed for both visitor types and missing network data. Pending migration, deployment and live header verification.

### 2026-12-30 — Connected Yullo logo

- Implemented locally. `ui/src/yullo/components/YulloLogo.tsx` uses the approved assets in `ui/src/assets/images/logos/yullo/`. The public header now loops the complete wordmark and icon together every seven seconds (`header-motion.webp`). Reduced motion selects the matching `header-still.png`. Sign-in still plays once. `YulloHeader.tsx` and `styles/public.css` limit hover scaling to fine pointers with motion enabled.
- Updated YulloHeader, YulloFooter, YulloAppHeader, YulloLayout, YulloFinalCTA, YulloOldVsNew, AuthBrandPanel, YulloAuth, YulloOnboarding, PreviewStep, SpaceRenderer, PublicHeader, PublicYulloLink, AuraMessage, MessageList and the Yullo branch of `ui/src/SlugResolver.tsx`. Owner logos and Support247 branding are unchanged.
- `ui/index.html`, `ui/src/yullo/index.html` and `ui/src/yullo/config/{index,productIcons}.ts` use `ui/public/yullo/{favicon.svg,apple-touch-icon.png}`. The existing build emits the updated `yullo.png` at `/yullo/share.png`. No API or database changes.
- Local production build and focused ESLint passed. Checked SVGs, icon paths, the 1200×630 sharing image, header keyframes, loop metadata and matching first and last frames. Browser review, tests and deployment remain pending.

### Automatic profile sitemaps — implemented locally

- Keep the Search Console submission at `https://yullo.co/sitemap.xml`. On Yullo hosts, `ui/vercel.json` routes this index and `/sitemap-profiles-{page}.xml` to GET/HEAD under `/api/v1/yullo/public`. The existing seven URLs stay in `ui/public/yullo/sitemap.xml` served as `/sitemap-pages.xml`. Support247 retains its static sitemap.
- `app/yullo/api/public.py` and `app/yullo/services/spaces/{directory,hierarchy,sitemap}.py` read committed discovery settings on each request. Only active, live Yullo profiles with an explicit Discoverable opt-in qualify. Nested URLs need a live same-owner chain, with the same depth limit as public links. Each child controls its own listing. The index adds or drops numbered files of up to 10,000 URLs. No saved sitemap copies, publish jobs or database migrations. Revisit query cost and pagination stability at high volume, since each file resolves the eligible set before applying its offset.
- `ui/src/yullo/screens/{NewSpaceScreen,SpaceDashboard}.tsx` uses the existing revision-checked identity field at publish and later. New profiles default to off. Existing opt-ins now include search discovery. Updated `config/publicPages.ts`, `services/aura/types.ts`, `screens/public/PublicYulloLink.tsx`, `ui/src/lib/RouteSeo.tsx` and `ui/public/yullo/robots.txt`. Allow public rendering reads, mark raw profile/directory JSON noindex and request noindex on unlisted or unavailable rendered profiles. Search engines control recrawl and removal timing.
- Local build and type-check passed. Python route imports, PostgreSQL query compilation, focused lint, Vercel route syntax, built crawler assets and whitespace checked. Existing wizard hook dependency warning and Vite bundle size warning remain. No runtime tests or deployment. Deploy backend before Vercel. Pending isolated publish/opt-out, private ancestors, renamed URLs, 10,000/10,001 boundary, rendered metadata and Search Console recheck.

### Public page SEO — implemented locally

- The live root, Explore and About returned identical initial titles and descriptions with an empty React root. In `ui/vite.config.ts`, `ui/src/yullo/index.html` and `ui/src/yullo/seo/prerender.tsx`, the build now produces readable HTML for all seven static sitemap URLs. `ui/vercel.json` maps Yullo hosts and existing aliases to those pages, with `/index.html` redirecting to `/`. Profiles and account pages still use the generic entry. No profile or directory data enters the build.
- `ui/src/yullo/config/{publicPages,publicSeo,index}.ts` and `ui/src/lib/RouteSeo.tsx` share titles, descriptions, canonical URLs, social tags and JSON-LD between the build and browser navigation. The homepage search title targets AI link-in-bio searches. `components/YulloHero.tsx` and `screens/{YulloLanding,YulloExplore}.tsx` share the approved hero and steps with the initial HTML. About now includes creator, student and photographer examples. Interactive content still requires JavaScript.
- `ui/package{,-lock}.json` and `ui/tsconfig{,.node}.json` add development-only Node types and check both browser and build code. Production build, both TypeScript checks, focused ESLint and whitespace passed. Static inspection confirmed all seven routes, unique titles and descriptions, one H1 and canonical per file, valid JSON-LD, matching social tags, links, preloaded modules and local assets. No homepage canonical in the profile entry. Existing browser database, Zod and chunk size warnings remain.
- No deployment or runtime tests. Ship the sitemap backend before this frontend. Then verify live host routing, social previews, mobile loading and Google Search Console URL Inspection for `/`, `/yullo/about` and `/yullo/explore`. Recheck the existing sitemap submission after recrawling.

### Feature guides for search — implemented locally

- Expanded the static sitemap from seven to eleven URLs. `ui/src/App.tsx`, `ui/vercel.json` and `ui/public/yullo/sitemap.xml` add four exact routes under `/yullo/features/` for `custom-spaces`, `service-pricing`, `event-details` and `chat-with-your-data`. No changes to profile permissions, pricing logic, data ingestion or public APIs.
- `ui/src/yullo/config/{publicPages,publicSeo}.ts` defines the guides, examples and search metadata. Updated the homepage description while preserving the approved hero. `components/{YulloInfoContent,YulloFooter}.tsx`, `screens/YulloInfo.tsx` and `seo/prerender.tsx` share the article content, include links from About and the footer, and link to signup. Prices are illustrative service and event rates. The data guide distinguishes knowledge use from allowing visitors to access files.
- Production build, both type checks and focused lint passed locally. Static inspection of the eleven generated documents covered sitemap routing, titles, descriptions, headings, canonical links, social tags, JSON-LD, internal links and assets. Existing bundle size warning remains. No runtime tests or deployment. After release, check the four URLs in Search Console and review actual queries, impressions and clicks by page before expanding the topics. Refresh guides when field names or visibility choices change.

### 2026-12-31 — Public visibility and referral audit

- Read-only checks. Google Search Console processed the 7-URL sitemap on Dec 30. The homepage is indexed, About was unknown at inspection and the Links, Pages and Performance reports were processing. The homepage inspection's temporary sitemap reporting error and one possible referring page do not establish a sitemap failure or a backlink count. The 11-page release is still local. The live home, Explore, About, service pricing and data guide return the same initial title and empty app root.
- The live wildcard crawler rule allows public pages. Verified AI bot access and actual citations remain unknown. After release, inspect the rendered HTML, check verified crawler traffic, review Bing AI Performance and record external referring domains separately from citations. Review server-rendered snippets for opted-in profiles only. Consider adding the official Instagram profile to Organization sameAs and marking user-supplied outbound links as ugc.
- Prepared an internal outreach plan and a fillable photo walk FAQ outside this repo. Suggested pilot for the event guide after release. Obtain host approval before publishing examples. Measure independent referring sites, visits and first genuine guest questions. No app changes, deployment, account changes, link submissions, outreach or runtime tests for this audit.

### First preview links and review average
IdentityForm.tsx, schemas/forms/identity.py and services/entities/presentation.py now accept and project 16 explicit links through the existing identity, Appearance and public endpoints. AuraIntro and ProfileLinks place them first regardless of section order. SpaceReviews and space-reviews.css display the public average across five stars with fractional fill. The existing review visibility rules still apply.
Verified on isolated Studio Canary with 16 example URLs on initial generation, then two visitor reviews averaging 4.5. Chromium checked the public page and Appearance at 390 and 1440 px, including all hrefs, one intercepted Instagram click per view, wrapping and partial star fill. Type checks passed. External account availability untested. No deployment.

Vint Club local follow-up — Created vint-club-lucknow from the supplied Zomato URL and three profile links. The first preview included all four links. Shared components/RatingStars.tsx between SpaceReviews and AuraIntro dining ratings, preserving source attribution and separate visitor averages. At 390 and 1440 px in Appearance and public views, verified hrefs, intercepted Instagram click, five stars for the imported 4.3 and five for two local sample ratings averaging 4.5. No production writes or endpoint changes.

### Alternate landing page at `/yullo2` — implemented locally

- `ui/src/App.tsx`, `ui/src/yullo/screens/YulloLanding2.tsx`, `styles/landing2.css` and `assets/landing/{nia,jacket}.webp` add a separate lazy page with the existing Yullo logo, a fictional fashion example, the published reel, Ask Aura, Explore, guides, FAQs, account, company, social and legal links. The original landing screen, its routes and sitemap are unchanged.
- The optional inline layout in `components/YulloClaimHandle.tsx` uses the existing `GET /api/v1/yullo/auth/check-handle` and forwards an available handle to the claim flow. The original layout retains its confirmation step. No new endpoints or migrations.
- `ui/vite.config.ts`, `ui/vercel.json` and `ui/src/lib/RouteSeo.tsx` use the Yullo entry, homepage canonical and noindex for the alternate route. `app/config.py` reserves `yullo2` by default. Before deploying, check both products for an existing matching slug and ensure any environment override of `RESERVED_SLUGS` includes it.
- Local verification covered the UI production build, focused ESLint, Python and JSON syntax, rendered links and layout at 320, 390 and 1440 pixels. No automated tests, AI requests, handle submissions, production data access or deployment. Live signup and public hosting remain unverified.

### Yullo 2 landing and interactive guides — updated locally

- `ui/src/yullo/screens/YulloLanding2.tsx`, `styles/landing2.css` and `assets/landing/links.webp` now lead with Yullo, a clickable phone and a product Q&A immediately under the hero. Removed the social badges and platform strip. Kept both social accounts as footer links and the custom spaces link in Guides.
- `screens/YulloProfileGuides.tsx`, `styles/profile-guides.css` and `assets/landing/{profiles,traveller,cove}.webp` move Nia, the jacket and reel to `/yullo2/guides`. Six fictional profiles and four independent topics each have their own Ask Aura selection. `config/auraExamples.ts` shares the original examples with `components/YulloAuraInteractive.tsx`. The original landing page keeps its existing content.
- `ui/src/App.tsx`, `ui/src/lib/RouteSeo.tsx`, `ui/vite.config.ts` and `ui/vercel.json` add direct guide navigation and noindex. `app/yullo/services/conversations/preview.py` adds Yullo, creator, restaurant and traveller descriptions to the existing isolated `POST /api/v1/yullo/public/examples/{example}/ask` flow. No new API, database or quota changes.
- Build including both TypeScript checks, focused ESLint, Ruff and whitespace checks passed. Reviewed desktop and 390px mobile layouts and all six profile selections. Seven local API requests returned 200 with answers matching the supplied details, one each for Yullo, creator, restaurant, studio, student, designer and traveller. Four additional topics were checked statically only. The existing bundle size warning remains.
- No deployment or production data access. Before release, confirm the slug reservation above, deploy the example descriptions with or before the UI, and verify hosted routes, signup and conversion to published profiles.
- Header and headline follow-up in `ui/src/yullo/screens/YulloLanding2.tsx` and `ui/src/yullo/styles/landing2.css` uses Yullo’s existing animated logo with its reduced-motion fallback and “A world of things you can talk to.” Checked the animated asset and three-line layout locally at 320, 390 and 1255 px. Build, type checks and focused lint passed. No API changes or deployment.
- Redesigned `/yullo2#aura` locally in `screens/YulloLanding2.tsx` and `styles/landing2.css` with a cobalt background, circled heading, `assets/landing/aura-bubble.svg`, tappable questions and a larger input. `components/AuraQuestion.tsx` supports an optional prompt icon. Question submission, responses and the endpoint are unchanged. Checked layouts at 320, 390, 801 and 1255 px, both jump links and the separate profile guide. Build, type checks and focused ESLint passed. No new provider calls, automated tests or deployment.
- Updated Yullo’s default sharing image locally in `ui/src/yullo/{assets/yullo-social.png,index.html,config/publicSeo.ts,screens/public/PublicYulloLink.tsx}`, `ui/src/lib/RouteSeo.tsx` and `ui/vite.config.ts`. Kept /yullo/share.png and added /yullo/yullo-social.png. Build with type checks and focused lint passed. Verified both image tags on all 11 prerendered pages and the fallback, exact 1200 × 630 asset and unchanged Support247 image selection. Pending deployment and live crawler checks. No API changes.

### Yullo homepage promotion — ready locally

- `ui/src/App.tsx`, `ui/src/yullo/screens/{YulloLanding,YulloLandingOriginal,YulloProfileGuides}.tsx`, `config/{index,publicPages}.ts` and `app/config.py` promote the yellow design to the Yullo domain root and `/yullo`, preserve the previous homepage at `/yullo_original` and reserve that handle by default. The former `/yullo2` and `/yullo2/guides` routes forward to the homepage and `/yullo/features/profile-guides` with queries and anchors intact. Support247’s homepage selection is unchanged.
- `components/YulloLandingContent.tsx`, `styles/landing2.css`, `seo/prerender.tsx`, `ui/vite.config.ts`, `ui/src/lib/RouteSeo.tsx` and `ui/vercel.json` align the initial HTML and interactive homepage and keep the archive out of search. No new endpoints or migrations.
- Verified the production build, type checks, focused lint, existing Python warning baseline and whitespace. Inspected both pages locally, the Aura anchor and the traveller guide redirect. The 11 generated pages each have one H1 and canonical URL. The archive has a noindex rule and no sitemap entry. Public handle check showed `yullo_original` available before release. No new AI requests or automated tests.
- Pending approval to publish through main. After deployment verify the public homepage, archive, guide, handle reservation and shared API health.
- Added the supplied story banner to the closing signup section at `/yullo#story` in `ui/src/yullo/components/YulloLandingContent.tsx`, `styles/landing2.css` and `assets/landing/story.webp`. The image sits alongside the headline on desktop and below it on phones. Kept the existing tagline and `#claim` link. Checked 320, 390, 820 and 1255 px layouts, generated HTML, WebP reference, build, type checks and focused lint. Local only. No API changes or automated tests.

### Home2 — local signed-in preview

- Implemented protected, noindex `/yullo/home2` in `ui/src/App.tsx`, `ui/src/lib/RouteSeo.tsx`, `ui/src/yullo/screens/{YulloHome,YulloHome2}.tsx` and `components/YulloAppHeader.tsx`. The original `/yullo/home` remains the default. Home and Activity navigation within the preview preserves the layout.
- Added `styles/home2.css` and `assets/home/world.svg`. Updated `components/{YulloPulse,home/SpaceList}.tsx` and `home/{apiAdapter,types,spaceAvatar}.ts` for searchable Spaces, status filters, live profile sharing, seven-day chat counts, pending reviews and recent activity. Reused Network, removal confirmations and existing authenticated GET requests for `/home` and `/spaces/hierarchy` through the Yullo client. No API or database changes.
- Build, type checks, focused lint and whitespace checks passed. Existing large bundle warning remains. Inspected local layouts at 320, 390, 768, 960 and 1280 px. Checked both routes with eight Spaces, search and reset, empty search results, draft filtering, Network/List, pending reviews and Activity navigation.
- Empty accounts, alternate themes and actions that change account data remain unverified. No automated tests or deployment.
- Refined the three Home2 sections in `ui/src/yullo/screens/YulloHome2.tsx`, `styles/home2.css` and `assets/home/bell.svg`. Space cards and the activity timeline share logo or monogram stickers. The illustrated review queue shows individual fact counts. Checked 320, 768 and 1072 px in the local dark theme, search, reset and expanding/collapsing all five review items. Build and focused lint passed. No new endpoints, account changes, automated tests or deployment.
- Refreshed the Home2 welcome banner in `ui/src/yullo/assets/home/world.svg` with a profile link, landscape print and record, and added a 1px black border in `ui/src/yullo/styles/home2.css`. Checked the local desktop and 320px previews, SVG syntax, focused lint, type checks and build. No endpoints changed, automated tests or deployment.
- Home2 category stamps complete locally. Authenticated GET `/api/v1/yullo/home` adds optional category and purpose for owned Spaces and recent activity via `app/schemas/yullo_home.py` and `app/yullo/services/home/{repository,service,activity}.py`. No new requests, migrations or data changes. Updated `ui/src/yullo/api/queries.ts`, `home/{types,apiAdapter,spaceAvatar}.ts`, `screens/YulloHome2.tsx` and `styles/home2.css`. Related labels share shapes, custom labels use consistent fallback shapes, missing categories use purpose, and colors stay Space-specific. Checked eight signed-in Spaces and activity at desktop width plus a 390 px mobile preview, UI build/types, focused ESLint, Python syntax, existing Ruff baseline and whitespace. Custom logos and all possible category labels remain unverified. No automated tests or deployment.
- Implemented **Theme layout** in Account settings via `ui/src/yullo/screens/{YulloAccount,YulloHome}.tsx`, `components/home/HomeLayoutPicker.tsx`, `hooks/useHomeLayout.ts`, `ui/src/App.tsx` and `ui/src/lib/RouteSeo.tsx`. All returns to `/yullo/home` use the account's browser-local choice, with Home as default. Both `/yullo/home_playful` and `/yullo/home2` open the protected Playful preview directly. Verified selection, reload, keyboard switch back and both Back to Home results, desktop and 320px layout, build, types, focused lint and whitespace. Restored Home. No cross-device sync, endpoint changes, automated tests or deployment.

### Restaurant profile guide
- Public copy follow-up (local) — use direct prompts across landing, About, and setup guides. Avoid “fictional”, “demo” and “AI preview” in public marketing copy. Updated ui/src/yullo/components/{YulloLandingContent,YulloInfoContent}.tsx, styles/landing2.css, config/{publicPages,publicSeo}.ts and app/yullo/services/conversations/preview.py (public guide replies and error). No route changes. Source copy, selector references and whitespace checked. Browser and live replies unverified. Deployment pending.
- Local changes in ui/src/yullo/screens/YulloProfileGuides.tsx and styles/profile-guides.css show Olive Terrace’s two listed vegetarian dishes and dinner hours above a menu question. No prices or extra dishes added.
- Updated components/{AuraQuestion,YulloAuraInteractive}.tsx, config/{auraExamples,publicPages,publicSeo}.ts and app/yullo/services/conversations/preview.py to remove guide labels and align answers with the menu. Existing /public/examples/restaurant/ask route unchanged.
- Checked copy and diff whitespace. Browser verification and deployment pending.

### Branded Google search — 1 Jan 2027

- Search Console baseline (Dec 29–30, web): 2 homepage impressions, no clicks. The only visible exact “yullo” query had one impression at position 34. The India row’s one impression at position 1 is not attributed to a known query. No external links reported. Only the homepage was confirmed indexed among the 11 live sitemap URLs at inspection.
- Resubmitted /sitemap.xml (success) and /sitemap-pages.xml (success, 11 discovered). Google confirmed About and Explore in the priority crawl queue. No receipt seen for homepage or Custom Spaces. Do not count discovered URLs as indexed. Sent one approved Mint pitch via Resend. No coverage or backlink confirmed.
- Local only: ui/src/yullo/{config/publicSeo.ts,index.html,components/YulloLandingContent.tsx,seo/prerender.tsx}, ui/src/lib/RouteSeo.tsx, ui/public/yullo/sitemap.xml, ui/vercel.json and ui/vite.config.ts. Updated brand title, social network description and Instagram sameAs. Added /yullo/features/profile-guides as a prerendered public page with a single canonical for sample variations. Preserved legacy routes, non-Yullo guide restrictions and profile visibility. No API changes.
- Build with type checks, targeted lint, whitespace and static checks passed. All 12 generated pages have one H1, matching canonical, Instagram sameAs and a public route. Existing bundle size warning. No runtime tests, commit or deployment.
- Pending authorized deployment. Verify production guide headers and canonical, homepage title, 12 sitemap URLs and removal of stale noindex for the guide before requesting a guide crawl. Track exact query “yullo” weekly by country, device and homepage. Evaluate top-three progress over 28 days with impression counts. Seek independent references from clubs and project teams using genuine public profiles. Do not treat placements or outreach as published links.

### Brand, editorial and community pilot — 1 Jan 2027

- Public Explore directory returned zero entries. Confirmed the existing Instagram and LinkedIn destinations and checked their public copy. Both display Yullo.co. Instagram currently emphasizes finding outfits. Buffer’s connected account is unrelated. Public social edits await user direction.
- Local work in ui/src/yullo/{config/publicPages.ts,config/publicSeo.ts,screens/YulloLanding.tsx,components/YulloInfoContent.tsx} and ui/public/yullo/photo-walk-faq.pdf. Unified the footer and Organization sameAs profiles, clarified About, linked examples, added a press contact section and attached the existing Yullo fillable photo walk FAQ to the event guide. No new endpoints, private data or visibility changes. No deployment.
- Build and types, focused lint, whitespace, all 12 static routes and their canonical/social metadata passed. Checked press links, blank PDF fields and identical published-build file. Existing bundle warning. No runtime tests.
- Resend accepted individual approved emails to Delhi Photography Club, Karwaan Heritage Walks and Tech in Asia. Do not resend. No confirmed publication, partner agreement, referring link or participating profile yet. Separate outreach log outside the repository contains ten prospective hosts, seven editorial contacts and 25 open opt-in slots. Separate independent stories from guest articles and verified referring domains from sent requests.
- Pending host replies, brand copy approval and release. Check deployed /yullo/contact#press, /yullo/features/event-details#photo-walk and /yullo/photo-walk-faq.pdf before sharing the new resources. After release compare the exact branded query for India and worldwide, reporting impressions alongside positions.

### 2027-01-01 · X discovery and social referrals · local only
- Added @yulloco to ui/src/yullo/config/publicPages.ts for the public footer, press links and Organization sameAs. Confirmed it in 12 compiled HTML pages.
- Extended existing admin GET /api/v1/yullo/site-analytics/report in app/yullo/services/site_analytics.py and automation_management/fe/src/analytics/{report.ts,Dashboard.tsx}. Groups each tab by its first observed referrer within the UTC range and independently counts guide visits, auth page visits and signed-out to signed-in transitions within 30 minutes. Missing sources stay direct or unknown. No new collection, schema change or user-level output. This does not measure unique people, campaign clicks, new accounts or published profiles.
- Both frontend builds and type checks passed with size warnings. Focused lint and diff checks passed. No database queries run, runtime tests or deployment. Pending verification of the report with approved data, plus release. Public X profile edits and replies remain manual. The campaign folder contains X-Jan-1.html and Activity.md.

### 2027-01-01 · Yullo branded search and India guides
- Local only. In ui/src/yullo/config/{publicPages,publicSeo}.ts and components/{YulloLandingContent,YulloInfoContent}.tsx, added the homepage definition, lowercase domain as a fallback site name and three practical guides with fictional examples and links to relevant interactive samples. ui/vercel.json and ui/public/yullo/sitemap.xml include /yullo/features/student-portfolio, /yullo/features/photography-portfolio and /yullo/features/travel-itinerary. No API or profile privacy changes.
- Build and type checks passed with bundle size and third-party annotation warnings. Focused lint and whitespace passed. Static inspection matched all 15 generated pages to sitemap, host routes, distinct titles, single main headings, canonicals, social URLs and structured data. All three guides have homepage and sample links. No runtime tests, commit or deployment.
- Live public sitemap contains 12 URLs, including profile-guides. Profile visibility and titles depend on client rendering. Check a genuine consenting discoverable profile with URL Inspection once available. After release check the three new pages and sitemap, then compare exact yullo impressions, clicks and position in India and worldwide over matching 28-day periods.
- Yullo-search-campaign.html alongside the existing outreach log outside the repo maps 15 prospective sites, five priority hosts, independent versus guest pitches and four weeks of drafts. For 25 useful indexed pages, verify ten core pages and 15 owner-approved profiles individually. No new sends, posts or partnerships claimed.
- Search Console confirmed /sitemap-pages.xml resubmission, success with 12 discovered (previously 11). Google reported /yullo/features/profile-guides unknown and then accepted it for priority crawling. Do not repeat the request. Indexing remains unconfirmed. A Google search for Yullo with gl=in, hl=en and pws=0 did not show yullo.co on the first page. This is a single observation, not a country-wide position.

### 2027-01-02 IST · Deployment verification and four partner invitations
- Confirmed the user’s production release. The homepage links to all three guides, includes the Yullo FAQ and declares yullo.co as the fallback site name. Each guide returned HTTP 200 with its expected title, H1 and canonical. The photo walk download now returns application/pdf (46,464 bytes).
- Search Console accepted /sitemap-pages.xml and reported 15 discovered URLs. All three guides were unknown on inspection. Google confirmed a priority crawl request for each. Do not resubmit. Check index status later. Google’s Links report showed zero external links at this check.
- Resend Sent confirmed one approved email apiece to CPB Foundation, Photography Course London, Storytrails and Speaking Wheels from hello@yullo.co. Six hosts contacted cumulatively. No new backlinks or partner acceptance verified. Updated Yullo-search-campaign.html and Yullo-outreach.html outside the repo. Check for replies and bounces before further contact. No follow-up is scheduled or preapproved.
- Public HTML and header checks only. No code changes, tests or deployments by the assistant.

### 2027-01-02 IST · Editorial submissions and directory review
- Confirmed three more approved sends in the hello@yullo.co Sent folder. Inc42 received the student contribution story, Indian Startup News the Pune photography example, and YourStory the travel story. YourStory’s form was closed so its earlier published editorial address was used. Delivery, publication and backlinks are not confirmed. No resend or follow-up authorised.
- Updated the two existing external campaign logs. BetaList no longer accepts free submissions and was skipped. AlternativeTo prohibits creating accounts for other people. Its registration page is prepared for the owner. No paid plans, votes, link exchanges, app code changes or deployments.
- Next round, 2 Jan IST. Skipped AlternativeTo at the user’s request. Curlie confirmed a Social Media suggestion for editor review. Launching Next confirmed a free submission in queue with an estimated four-month wait. No duplicate submissions or paid upgrades. No public listing or backlink confirmed. SaaSHub signup remains incomplete at the drag challenge. Updated Yullo-search-campaign.html outside the repo.
- User subsequently skipped SaaSHub. On 2 Jan IST, following approval, WebCatalog confirmed receipt of Yullo and https://yullo.co/ via /en/apps/submit. It will email if added. Startup Buffer confirmed Yullo in the free review queue with the public homepage screenshot, social networking tags, LinkedIn and X. Chose Communication because Social Networking was unavailable. No paid upgrades, no live links confirmed and no repeat submissions needed. Updated Yullo-search-campaign.html.
- 2 Jan IST. Confirmed two approved emails in the hello@yullo.co Sent folder. Creative Boom got the fictional Pune photography guide with a homepage screenshot. Creative Bloq got the fictional designer profile. Skipped Sidebar because company content requires sponsorship. UX Design Weekly form prepared, pending reCAPTCHA approval. Updated both external outreach logs. No payment, confirmed delivery, coverage or live backlink.
- 2 Jan 2027 IST. Google Search Console confirmed priority crawl requests for all four approved paths under /yullo/features/ (custom-spaces, service-pricing, event-details, chat-with-your-data). URL Inspection showed each as unknown before submission. Check indexing later without repeating requests. No site or sitemap changes.

### 2027-01-02 IST · Branded search for Yullo
- Search Console reported one US impression at position 34 for the exact query through 31 Dec. No verified page-one result in India. Direct inspections of the 15 sitemap URLs found one indexed (home), six crawled without indexing and eight unknown before requests. Google’s 31 Dec homepage crawl still showed the previous title, description and no declared canonical. Confirmed www resolves to the apex. Google accepted one priority crawl for the currently deployed homepage. Do not repeat it for this release.
- Local only, under ui/src/yullo. Updated index.html, config/{publicSeo,publicPages}.ts and components/{YulloLandingContent,YulloInfoContent}.tsx for descriptive social network metadata, visible copy and three About links to example profiles. Shared the six sample profiles between screens/YulloProfileGuides.tsx and seo/prerender.tsx via config/auraExamples.ts. Preserved the original three-profile set for other views. No API or sitemap changes.
- Build, type checks, focused lint and static checks passed. All 15 built pages matched the sitemap, titles, social tags, canonical URLs and structured data. Verified six example links and three matching About links. Build warned about bundle sizes, browser data and dependency annotations. No runtime tests or deployment. After an authorized release, check the live title and next Google crawl. Track exact-query impressions, clicks and position for India and worldwide separately. No ranking improvement confirmed yet.
