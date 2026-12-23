# Events — UI and backend implementation plan

Date: 2026-09-22. Self-contained form plan. Shared requirements are embedded below; sibling plans are optional references. All paths/functions below are implementation targets unless marked existing.

## Placement and interaction

Details → Events manager; one event Quick Editor.

Open **Events** as `/yullo/spaces/:spaceId/events`, a dedicated manager. Separate Upcoming and Past with typography and one horizontal rule; each event is a ruled row with date block, large title, location/online metadata and one action. Avoid calendar-dashboard cards unless a real calendar view is later required. Add/Edit opens a right sheet ordered Title, date/time/timezone, location, description, registration and media. Conditional online/location fields reveal in place. Mobile uses fullscreen editing with date/time controls large enough for touch and keeps upcoming events first.

## Fields and canonical storage

`settings` means `yullo_configs.settings`. `payload` means the selected entity's validated `payload_json`. New does not mean already accepted by current strict schemas.

| Field | UI, requirement and validation | Storage / compatibility |
|---|---|---|
| Title | Required <=200 | event.payload.title existing |
| Description | Optional <=4000 | payload.description new |
| Start/end/timezone | Start and IANA zone required; end optional strictly later | existing starts_at/ends_at, new timezone |
| Location | Optional same-Space location picker OR online URL | existing location_entity_id; online_url new |
| Registration | Optional HTTPS | existing registration_url |
| Image | Optional owned media + alt | new media |
| Visibility/order/status | Explicit scope, scheduled/cancelled | entity policies/order; payload.event_status new |

## API, authorization and writer functions

Common entity CRUD filtered event. Server parses aware datetimes, validates IANA zone and daylight-saving ambiguity; require explicit offset choice for ambiguous local times and reject nonexistent times. Store UTC instants plus IANA zone. Resolve location via same-Space typed lookup. Cancel status changes public wording and blocks obsolete registration action; archive removes item. Registration is an external link, not ticket checkout.

All owner routes use the embedded owner guard and revision checks. Client cannot set origin/review status/source authority. Server validates on every entry path including bootstrap and extraction. API success returns canonical saved values; field errors remain beside fields; stale revisions never silently overwrite another edit. Public responses use the embedded visibility projection, not owner DTOs.

## Files to implement or extend

- Create `ui/src/yullo/forms/events/EventForm.tsx` and `schema.ts`; manager components beside them where this plan specifies collections.
- Extend `ui/src/yullo/api/spaceForms.ts` with typed hooks for the above endpoints; route via SpaceOverview registry.
- Extend `app/yullo/services/persistence/entities.py`; keep event payload validation with entity persistence. Register thin routes in `app/yullo/api/space_data.py`.
- Extend existing entities/payloads.py and entities/service.py; use owner entities router as specified in this file. Do not introduce another entity repository.
- Update public serializer, runtime reader and existing relevant UI renderer to consume the same published, policy-filtered contract.

## Compatibility and migration work

Current event dates are strings and timezone-awareness is not enforced consistently; migrate contract to aware datetime serialization in v2. Entity ID should be UUID, not unchecked string. Description/online/media/status fields absent. Space-hosted event does not automatically become Nearby/Orbit event: only a provider with explicit discovery permission may expose it there.

Preserve version1 reads when introducing version2 payloads. Conversion is deterministic and lossless where possible; unsupported old content stays owner-visible for review. Store payload version2 only after every writer/reader supports it. Never loosen `extra=forbid` merely to accept UI fields. Missing backing fields disable that control until its schema and save path ship together.

## UI, motion and libraries

Start/end paired on desktop, stacked mobile; timezone always readable. Location selector allows manual skip, not forced autocomplete. Date controls use labelled native inputs or existing accessible primitives, no new calendar library required initially. Extra details reveal220ms; save retains form on conflict.

Use React Hook Form + Zod, Yullo-owned fields, TanStack Query, Radix primitives and `motion/react` as specified in this file; semantic theme tokens and 52–56px controls. Blur validation and Save revalidation. Save progress follows actual server response. Reduced motion disables movement. No Support247 UI component reuse.

## Data flow and implementation steps

- [ ] Add field schemas and explicit storage mapping above; add only required forward migrations from compatibility section.
- [ ] Implement/readapt named backend functions with ownership, same-Space references, concurrency, policy and canonical save DTO.
- [ ] Implement GET loading and one create/edit form, progressive optional groups, dirty tracking and visible field errors.
- [ ] Wire Save to the exact endpoint; commit data and approved event atomically; run canonical context/publication finalizer and invalidate affected owner/public/Home caches.
- [ ] Wire list/update/archive/reorder only where specified. Check references before archive; retain evidence/audit information, schedule unused blob cleanup after commit.
- [ ] Integrate Aura suggestions as private review candidates; owner acceptance uses the same save function. Suggestions cannot override owner-authored values.
- [ ] Update bootstrap input adapter to call the same service where this form is supported; do not insert form data directly into DB to demonstrate success.

## Acceptance checks

Save -> reload -> reopen must return identical normalized fields. Exercise create/edit with two Spaces and a foreign owner denial; rejected writes leave no partial public changes. Check required/conditional fields and removed values, policy projection in page and chat, keyboard/mobile/reduced motion, retry behavior and one stale revision. Verify public rendering only after canonical publication, with no synthetic timestamps or guessed content. Collections preserve order; empty optional forms do not block launch.

## Standalone session contract — revision 2026-09-22.2

This file contains the requirements needed to implement this form without conversation history or reading sibling plans. Sibling links are optional background. Inspect the repository files named here; existing-code compatibility cannot be established from a document alone. This is a form-scoped task, not authorization to implement all Space forms.

### Start here

1. Read applicable AGENTS.md, inspect git status and this form's existing UI/schema/API/service files. Preserve unrelated and uncommitted work. Paths below are relative to repository root `/Users/aks/Projects/support247_bobathon`.
2. Check existing shared form components, policy functions, router registration, database revision and installed package versions. Proposed interfaces may already have been implemented by another session; extend their current contracts compatibly rather than replacing them.
3. Report a short gap list for this form, then implement the smallest complete create/edit/read slice. Build only its required shared primitives. No need to read or execute the whole plan directory.
4. Resolve dependency gaps using the local dependency instructions below. Ask only for a genuine product conflict or a destructive choice; do not invent provider availability, schema fields or approvals.

### Product and entry context

Home -> Your Spaces -> Open Space -> `/yullo/spaces/:spaceId`. The owner overview has Identity, What Aura knows, Details, Aura and Appearance summary rows. Edit opens a focused editor; Manage opens a collection. Keep Home and public chat design intact. Wrap owner routes in existing `YulloPrivateRoute` and derive session through existing Yullo API client. If the overview is absent, add this form's smallest working overview entry using the shared route; do not rebuild unrelated sections.

Types are business/creator/person/organization; capability registry controls modules without creating four products. Owner can add supported modules. Only type/name/valid handle block launch; knowledge readiness is separate. A source-empty public Space cannot claim Aura is trained. There is one isolated Aura per Space; no cross-Space delegation. Backend shared infrastructure may be reused; frontend components must stay under `ui/src/yullo/`, never import Support247 UI.

### Exact visual and interaction contract

Use the installed React Hook Form + Zod/resolvers for local form state and validation, TanStack Query for server state, Radix Dialog for sheets/confirmations, Radix Popover/Select only where appropriate, and `motion/react` for restrained transitions. Reuse installed dropzone, date-fns and Lucide where this form needs them. Optional cmdk is limited to genuinely searchable pickers. A Popover alone is not a combobox: provide listbox semantics and complete keyboard behavior. Do not add or use MUI, Ant Design, Chakra, a second broad primitive system, Support247 components, Support247 CSS, or Support247 layout wrappers.

Shared components live in `ui/src/yullo/forms/core/`; form state is local and saved state is server-authoritative. Extend the existing Yullo theme provider under `ui/src/yullo/theme/`; do not create a competing provider. Owner editors always use the app theme (`light|dark|system`). A public Space presentation theme is allowed only inside an isolated preview subtree and must never recolor the editor shell.

Exact owner-app tokens:
- Light: canvas `#F6F7F8`, surface `#FFFFFF`, surfaceRaised `#FCFCFD`, surfaceSoft `#EEF1F4`, text `#151B27`, textMuted `#667085`, border `rgba(21,27,39,.12)`, borderHover `rgba(21,27,39,.24)`, focus `#4EA6CF`, focusSoft `rgba(78,166,207,.18)`, accent `#E4CC32`, danger `#C94343`.
- Dark: canvas `#11151C`, surface `#171C24`, surfaceRaised `#1D232C`, surfaceSoft `#202731`, text `#F5F7FA`, textMuted `#A7B0BD`, border `rgba(245,247,250,.12)`, borderHover `rgba(245,247,250,.24)`, focus `#73CBE8`, focusSoft `rgba(115,203,232,.18)`, accent `#E8D84E`, danger `#FF8585`.
Map these through semantic CSS variables; do not hardcode them in individual components. Yellow is a small identity/accent/status mark, never body text on white and never the default large button fill. Primary action is text-colored in light mode with white label and the inverse in dark mode; secondary actions are quiet/transparent; destructive actions use danger only.

The visual language is editorial, calm and spacious. It must not resemble Support247, a generic admin dashboard, or a SaaS card grid. Prohibited defaults: boxed card per section, icon tile beside every heading, dashboard KPI cards, thick shadows, glass panels, saturated gradients, pill badges for ordinary metadata, floating rounded containers around every row, and copied Support247 spacing/colors. Use the app canvas as the page background, typography and whitespace for hierarchy, thin full-width rules between major bands, and raised surfaces only where interaction or preview containment needs one. Manager collections are borderless groups of 72–88px rows with a single bottom rule, clear primary text, restrained metadata and a right-aligned action; do not wrap every row in a card.

Use Satoshi for display headings and Instrument Sans for body where already loaded. Page titles are 32–36px/1.1, sheet titles 24px/1.2, section titles 12–13px uppercase with .08em tracking, body and input text 16px, helper/error text 14px. Labels remain visible above inputs; never use floating labels. A field is full width, at least 52px high (56px for touch-heavy controls), padding 14px 16px, radius 12px, surface background and 1px border. Hover changes only border color. Focus uses the cool focus border plus a 4px focusSoft ring. Textarea minimum height is 120px. Keep 12px label-to-control spacing, 8px control-to-helper spacing, 20px between related fields, 32px between groups and 48px between major sections. Untouched fields remain neutral; errors appear beside the field without shaking or shifting the whole page.

Desktop Quick Editor (>=768px) is a right sheet: `width:clamp(420px,38vw,560px)`, maximum `calc(100vw - 32px)`, surface background, 1px left border, no decorative gradient, and a light-mode backdrop equivalent to `rgba(11,18,32,.08)`. Keep the Space overview visible below it. Structure it as fixed header, independently scrolling body and sticky action footer. Below 768px it becomes a full-viewport editor with 16px minimum input font, Back/title header, one Save action, safe-area padding and a sticky footer. Dedicated managers remain pages: max-width 1100px, margin auto, padding `32px 24px 80px`; use `16px` horizontal padding below 768px. At 768–1199px collapse secondary columns before reducing field widths. Appearance uses a split editor at >=1024px and stacked controls/preview below; phones use Edit/Preview tabs only if the stacked preview becomes too tall. Confirmations alone use centered dialogs, max-width 420px. Review at 360, 768, 1024 and 1440px.

Motion tokens are fast140/base220/sheet260ms with easing `[0.22,1,0.36,1]`. Sheet entry is opacity0/x20 to opacity1/x0 in220ms; exit x12/opacity0 in180ms. Page content enters opacity0/y4 to opacity1/y0 in180–220ms. Errors enter opacity0/y-4 in160ms. Optional fields reveal height0-to-auto/y-4-to0 in220ms; new rows enter opacity0/y6 in200ms. Status changes crossfade in140–180ms; Appearance preview theme changes crossfade180ms. Convert milliseconds to seconds for Motion APIs. Reduced motion removes translation, height animation, sequencing and travelling effects while preserving immediate state changes. No bounce, shake, shimmer, overshoot, perpetual pulse, glow or dramatic full-page slide.

Validate touched fields on blur and the complete form on Save. Keep drafts on request failure/refetch. Dirty close asks Keep editing/Discard; untouched close does not. Trap and restore sheet/modal focus, lock background scroll, support Escape through the dirty check, connect errors with aria-describedby, announce save/error politely and focus the first invalid field after Save. Reorder has Move up/down buttons even when drag is offered. A successful sheet shows Saved for300ms, then closes and restores trigger focus; persistent manager/Aura/Appearance pages stay open and update their saved state. Aura-suggested values lose the AI badge once accepted, while optional provenance remains available.

### API and database contract

`B` means `/api/v1/yullo/owner/spaces/{space_id}`. Every endpoint derives owner from authenticated session, checks product=yullo and owned Yullo extension, and validates all referenced records in the same Space. Enforce existing cookie/CSRF/origin protections. Never trust user_id/review authority in the body. Errors: unavailable owned resource404, validation422, stale revision409, oversized upload413, rate limit429; DTO error shape `{code,message,field_errors,current_revision}`.

Entity CRUD: GET/POST `B/entities`; GET/PATCH/DELETE `B/entities/{id}`; POST `B/entities/reorder`; POST `B/entities/{id}/confirm`. Filter by allowlisted entity_type/kind, cursor and limit<=100. Use `app/yullo/services/persistence/entities.py` as the canonical validation and persistence interface. It may call the existing `app/yullo/services/entities/service.py` internally during migration, but routes, bootstrap code and new form work must import the persistence entry points. Move or adapt create_owner_entity/update_entity/confirm_entity/archive_entity there and add list_owner_entities/get_owner_entity/reorder_entities without duplicating rules. Identity is UUID primary ID plus immutable identity_key String(200), unique(space_id,entity_type,identity_key). Generate client create key once and reuse retries. Same identity/same normalized command returns prior object; conflicting payload requires explicit update.

Entity DTO: id,space_id,identity_key,entity_type,schema_version,payload_json,visibility,disclosure_mode,field_policies,revision,sort_order,updated_at. These are target fields, not proof they all exist. Add missing migrations safely. PATCH includes expected_revision; merge specified fields, validate complete result; null clears optional, arrays replace. DELETE archives under revision check. Reorder checks complete collection IDs and collection revision atomically. Config endpoints guard `yullo_configs.revision` and update only their typed namespace using a fresh JSON dict. Existing schema versions remain readable; extended payloads use version2 only after consumers understand it. Never disable extra=forbid.

Caller owns transaction. Save canonical record and registered event using append_domain_event atomically. Implement `finalize_space_mutation(db,user_id,space_id,public_content_changed,operation_key)` in `app/yullo/services/persistence/common.py`; it locks YulloSpace, advances context_version, and publishes only reviewed authorized changes for already-live Spaces. Drafts remain draft; private changes do not become public. Invalidate affected owner/Space queries, preview/public/Home/runtime after commit. Query keys include owner+Space; clear on logout. Do not optimistically expose public sensitive data.

### Visibility, provenance and output rules

Scopes: public=static Link+public Aura; public_aura=public chat only; owner_aura=authenticated selected-Space owner Aura only; private=no Aura responses. Owner editor can read all owned data. If owner Aura is absent, owner_aura stays stored and unavailable to inference. Disclosure: direct=eligible normal use; on_request=server-approved explicit relevant request; action_only=allowlisted action instead of raw prose. Restrictive disclosure suppresses raw static values too. Action URLs can expose their target; do not promise secrecy for mailto/tel/WhatsApp.

Persist missing entity visibility/disclosure/field_policies columns through forward migration; is_public alone is insufficient. Field policies narrow, never widen record policy. Sensitive input defaults private; public choice explicit. Owner confirmed fields cannot be overwritten by inferred updates. Extracted candidates are private/extracted with source item+KB+version+verified locator evidence; confidence is not authority. Recheck source/version on confirmation. Eligible public records must be active, reviewed and in a published Space. Public DTOs/tools/cards and retrieval must project approved fields BEFORE giving them to the model/browser. Mixed restricted source chunks cannot enter public context; invalidate stale projections after policy changes. Never implement privacy by CSS.

Existing evidence columns: entity_id,space_id,source_item_id,source_kb_id,source_version,locator_metadata. General facts remain kb_facts; KB groups/items/jobs store source material. Reuse existing storage; no per-form tables unless this file identifies a concrete missing requirement. Appearance canonical store is yullo_spaces.appearance_config; settings means yullo_configs.settings. No shared evaluation deletion is needed.

### Session boundaries and handoff

Own only this form's frontend folder, its approved persistence module, and small additive integration changes. Backend validation and persistence belong only in `app/yullo/services/persistence/`; thin authenticated routes belong in `app/yullo/api/space_data.py`. Do not create `services/forms/`, `schemas/forms/`, repository packages, or any additional backend directory without owner approval. Shared hotspots: form core/registry, API hooks, entity payload registry, public serializer, router registration and migrations. Check changes before editing; never overwrite whole shared files. If sessions run concurrently, use isolated branches and coordinate shared contracts/migrations; a self-contained document does not make shared-file writes conflict-free. Sequential small sessions are simplest.

At completion update the checkboxes/status in THIS file with date, actual files/endpoints, migration revision (and whether applied), checks run, remaining gaps and dependency features left unavailable. Report supported field types/schema version and public behavior. A later session should be able to continue from this file plus current code, without this chat. Do not mark mocked/provider-disabled functionality complete.


### Dependencies for this particular form

Location picker uses real same-Space location entities; allow omission/online event if none exist. Do not create fake venue records. Implement UTC/timezone conversion within event form/service. Event registration is an external action, not commerce.

### 2026-11-17 — Structured Markdown overview

- Quick description generation now requests Markdown headings, emphasis and lists, with event highlights/itinerary only when supported by supplied details. Existing grounding, placeholders, owner review and 4,000-character limit remain intact; old saved descriptions are not rewritten.
- Added shared `forms/subspaces/OverviewMarkdown.tsx` using existing react-markdown/remark-gfm, safe links, no raw HTML or remote images. Reused for Subspaces suggestions, child identity suggestions/preview, dashboard child overview and public SubspaceLanding. Long public overviews collapse visually without cutting Markdown source.
- Files: `app/orchestra/ai/prompts/yullo/quick_description.py`, `ui/src/yullo/forms/subspaces/{OverviewMarkdown,Subspaces}.tsx`, `ui/src/yullo/forms/identity/IdentityForm.tsx`, `ui/src/yullo/screens/SpaceDashboard.tsx`, `ui/src/yullo/screens/public/components/SubspaceLanding.tsx`. No API/schema/migration changes.
- Verification: TypeScript and diff whitespace checks passed. Tests, browser rendering and live model output not verified. No deployment.

### 2026-11-17 — Start/end schedule in quick event creation

- Added labeled Start date/time and End date/time using the existing DateTimeField. Initial/default end is one elapsed hour after the start (including date rollover); it follows start edits until an owner edits the end. Owners can select any later date for multi-day events. Invalid/incomplete ranges block creation and generation with inline guidance; blank schedules remain optional.
- Added optional aware `ends_at` to QuickSpaceContext with server validation requiring a start and strictly later end. Existing start-only clients remain accepted. Canonical event creation now saves ends_at; the ordinary child-local source stores/reads both timestamps, and overview generation receives both in the selected time zone. Existing publication/visibility and source ingestion paths are preserved.
- Files: `ui/src/yullo/forms/subspaces/Subspaces.tsx`, `ui/src/yullo/api/spaces.ts`, `app/yullo/schemas/spaces.py`, `app/yullo/services/spaces/quick_context.py`. Existing create-Space/subspace-description endpoints extended additively; no migration required.
- Verification: TypeScript, schema/service imports and diff whitespace passed. Tests, browser date-picker behavior, durable persistence and live model generation not exercised. No production writes or deployment.

### 2026-11-17 — Focused, colorful collection empty state

- Updated the Events, posts & services sheet with a stronger heading/accent marker and a larger accent-tinted empty state. Existing semantic Event/Post/Service colors distinguish three icon markers; a labeled Add to your Space button replaces the empty state's isolated plus. Uses configured theme tokens in light/dark; no new assets/dependencies or global palette overrides.
- Added optional triggerLabel to the existing AddSubspace trigger, preserving its popover, creation/linking flows, permissions and existing icon-only callers. Only `ui/src/yullo/forms/subspaces/Subspaces.tsx` changed for this visual pass.
- Verification: TypeScript and diff whitespace passed. Live visual inspection was attempted but Chrome access was not approved; browser/mobile appearance and interaction remain unverified. Tests not run. No backend changes or deployment. No taste memory files changed.

### 2026-11-17 — Fill the empty panel with starter ideas

Added a lower Ideas for your Space section with three color-coded examples: Host an event, Share a post, Offer a service. These are informational examples shown only for an empty collection; the existing Add action remains the creation entry. File: `ui/src/yullo/forms/subspaces/Subspaces.tsx`. TypeScript and diff whitespace passed; tests/browser review not run. No backend changes, new dependencies, taste memory changes or deployment.


### 2026-11-17 — Investigate Amazonin missing event reply

- Located the reported reply in local Amazonin conversation logs (2026-11-17 10:58 UTC): assistant reported inability to retrieve event listings after “What about events?”. Production has no exact `amazonin` slug, so this observed conversation belongs to the local database.
- Read-only local audit found one Live event child and one draft. Current canonical `list_public_child_events`, the registered `list_events` entrypoint, and Agno's processed `FunctionCall.aexecute` wrapper all succeeded with the Live event “All out on MIC” and its verified `/amazonin/all-out-on-mic-8c47881b` URL. Draft exclusion is correct. No event status, ownership, visibility, source or publication values changed.
- Retrieved-reference counts describe knowledge passages, not successful child-event lookup. The original tool-call arguments/error were not persisted with the conversation; its precise failure remains unconfirmed. Did not modify prompts or listing behavior based on an unproven cause. Existing in-progress hierarchy/pagination changes were preserved.
- No new tests, live model generation, durable diagnostic chat, commit or deployment. Pending: correlate/reproduce the failing request's actual list_events arguments and server error; full end-to-end chat response is not verified merely by successful read-only tool calls.

### 2026-11-17 — Public event venues by default

Quick event venues now default public (physical and online). Public page/listing can show an eligible canonical venue even when the schedule is private, and Studio uses public location data. The user-approved existing Rishikesh venue was made public through the canonical service; page/Aura address and map-link equality was verified. Schedule and booking defaults remain unchanged. See `05-location-hours-forms.md` for full changed-file list, authorization and verification.

### 2026-11-17 — Use space beneath artwork; overlapping details card

- Diagnosed the gap: SubspaceLanding placed artwork/details in one grid row, so the taller details card delayed the full-width overview below both columns. Intrinsic-width artwork left unused horizontal area. A large tinted wrapper, duplicated intro and character-truncated Markdown added a generic/template appearance.
- Moved artwork and long overview into one independent desktop column, with a slightly overlapping details card beside it. Image fills its available column while preserving uncropped content. Mobile stacks image → inset overlapping card → overview; image_right mirrors the desktop composition. Centered/no-artwork states retain single-column flow and details remain usable without artwork. Removed the oversized tinted article wrapper, reduced the card's accent wash and eliminated duplicate/truncated lead text. Existing Markdown, maps, booking actions, private-preview indicators, show-more and accessibility remain.
- Scope: `ui/src/yullo/screens/public/components/SubspaceLanding.tsx`, shared by Studio/public rendering. No publication/visibility/data/model changes. The AI appearance assistant still selects validated predefined settings; it does not generate arbitrary component markup, so rebuilding cannot independently change the underlying event composition. User-facing conclusion: the prior static feel came from the fixed component structure, not proof of content authorship.
- Verification: TypeScript, production frontend build and diff whitespace passed. Existing build/dependency warnings remain. Browser/desktop/mobile visual review unverified because native Chrome access was previously denied. No new tests or assets/dependencies; no commit, push or deployment.

## Event image gallery — implementation plan (2026-11-17)

**Status:** Planned only; no gallery implementation, uploads or data changes in this pass. User requested events accept multiple images and a considered layout for more than two or three. Existing authorization remains existing tests only; do not introduce new test cases without approval.

**Goal:** Add multiple owner-selected event images during creation and editing, with the same ordered gallery in Studio and the visitor page. Keep the overview immediately beneath the gallery and retain the overlapping details/booking card.

**Architecture:** Reuse YulloAppearanceAsset, its canonical upload/archive/alt-text services, blob storage, authenticated owner checks and public asset resolution. Store ordered selection in the existing presentation JSON, not a second media table or copies of source bodies. The current one-image cover/logo_url and hero.assetId continue to work for existing Spaces. No source ingestion, extraction or review steps are replaced.

**Existing constraints:** ImageField currently accepts one file/URL; event creation sends only logo_url. Appearance stores multiple assets but selects one hero.assetId. Existing upload configuration allows 24 stored assets, 10 MiB/file, 40 million pixels; decoded formats are JPEG/PNG/WebP/GIF, while ImageField also advertises SVG. The new gallery must advertise only server-supported decoded formats, reuse byte/pixel validation and never accept SVG merely because the old field did. Upload requests are currently rate-limited to 20/hour; surface that limit honestly, including retries.

### Gallery behavior and composition

| Image count | Desktop | Mobile |
| --- | --- | --- |
| 0 | Text/details layout; no empty media box | Same |
| 1 | Current full-column cover | Cover |
| 2 | One main image plus a compact secondary image | Main image with swipe and 1/2 indicator |
| 3 | Main image with two smaller companion thumbnails | Swipe gallery and 1/3 indicator |
| 4–12 | Cover plus two companions; last thumbnail has View all N photos | Swipe gallery with counter and View all photos |

- Proposed event limit: 12 selected images, configurable and no greater than the existing storage asset limit. Retain lower existing deployment limits if configured. This is a proposed product default, not a statement about current gallery support.
- Keep the media area bounded (no ever-growing grid or stack of full-size photos). The overview follows the media column immediately, independently of details-card height. The existing left/right artwork options mirror the gallery composition; centered layout stacks it above the details card.
- Use thumbnails for the mosaic; clicking opens the full image without cropping. Portrait images and posters must remain readable: use contain/letterboxing for previews where a crop would remove content. No text/CTA overlay on important image content. The details card overlaps only the gallery edge and leaves overview text clear.
- Use an existing accessible dialog primitive for the enlarged viewer, with previous/next controls, position counter, thumbnail navigation, Escape to close, focus restoration and meaningful alt text. Mobile swipe must have equivalent visible buttons; no autoplay or forced slideshow. Respect reduced motion. A failed image falls back without collapsing the gallery; omit failed/unavailable assets from public selection and maintain a valid counter.
- Editor: multi-select/drop files, preview thumbnails, mark Cover, reorder and remove from gallery. Provide keyboard Move earlier/Move later controls alongside drag reordering. Distinguish removing an image from this gallery from deleting the stored asset, which may still be referenced elsewhere.
- Owner-selected gallery images follow Space Draft/Live publication; no new per-image public/private switches. Extracted/source images are never auto-selected and retain existing source authorization/review gates.

### Task 1 — Ordered gallery contract and asset validation

**Modify:** `app/yullo/schemas/appearance.py`, `app/yullo/config/appearance.py`, `app/yullo/services/persistence/appearance.py`, `ui/src/yullo/screens/appearance/presentation/schema.ts`, `ui/src/yullo/api/appearance.ts`.

- [ ] Add optional `hero.galleryAssetIds: UUID[]`, default empty for legacy configurations; an explicit populated list defines the complete ordered asset selection, with its first ID matching `hero.assetId` for compatibility. Existing single-cover configurations render exactly one image. Empty galleries retain the legacy cover/hero behavior; clearing artwork still honors hero.visible.
- [ ] Add validated gallery-count configuration, proposed default 12, bounded by max_assets. Enforce unique IDs, same owner/product/Space, supported image format, active asset status and count limits on every save/entry path. Do not accept arbitrary public URLs as asset IDs or silently promote extracted assets.
- [ ] Preserve gallery configuration when an older client omits galleryAssetIds; treat an explicit empty list as clearing the gallery selection. Apply expectedRevision checks through the existing appearance save service. Canonical removal of an archived selected asset must update its references or reject with a clear conflict; do not leave dangling gallery selections.
- [ ] Store the list in existing appearance configuration JSON; do not introduce a migration unless implementation inspection reveals a real storage requirement. Check current applied revision before any migration proposal.

### Task 2 — Creation and editing with multiple uploads

**Modify:** `ui/src/yullo/forms/subspaces/Subspaces.tsx`, `ui/src/yullo/forms/identity/IdentityForm.tsx`, `ui/src/yullo/screens/identity/IdentityFormScreen.tsx`, `ui/src/yullo/screens/appearance/components/inspector/AssetManager.tsx`, `ui/src/yullo/screens/appearance/AppearanceScreen.tsx`.

**Create in existing suitable directories:** `ui/src/yullo/forms/core/ImageGalleryField.tsx` for staged selection/reordering, and `ui/src/yullo/forms/subspaces/EventGallery.tsx` for read-only presentation. Keep ImageField unchanged for single-logo consumers.

- [ ] During creation, stage selected files locally using object URLs; revoke URLs on removal/unmount. Do not put a gallery of base64 files into logo_url, source text, logs or entity payloads. Keep legacy cover handling compatible while asset uploads become canonical for the gallery.
- [ ] On explicit Create, create/resume the event through formsApi.createSpace once, then upload staged files using POST `/yullo/spaces/{spaceId}/appearance/assets` and save ordered selection through the existing revision-checked PATCH appearance endpoint. Do not close/navigate until required uploads/selection save complete. No implicit publication.
- [ ] Retain the created event ID and completed asset IDs across retries; a partial upload must never create another event. Show per-file progress/failure, Retry failed, and an explicit option to finish with successful images. If the form closes after event creation, retain the draft as a resumable draft with an honest notice; do not silently delete it or claim the operation was rolled back.
- [ ] Inspect `app/orchestra/ai/appearance_preview/asset_persistence.py` for retry/idempotency behavior; add narrowly scoped optional upload idempotency keys through the existing route/service if absent. Response loss after a successful upload must not create duplicate stored assets on retry. Do not bypass its provider/storage lifecycle or rate limit.
- [ ] Editing should load the same asset selection in event Identity and Appearance, including per-image alt text. Reordering, choosing Cover and removing from selection save via canonical appearance persistence; source ingestion remains independent. Existing unchanged single-logo flows keep working.

### Task 3 — Public delivery and Studio parity

**Modify:** `app/yullo/api/public.py`, `app/yullo/services/spaces/hierarchy.py`, `app/yullo/schemas/appearance.py`, `app/orchestra/ai/appearance_preview/asset_persistence.py`, `ui/src/yullo/services/aura/types.ts`, `ui/src/yullo/screens/appearance/components/PublicLinkPreview.tsx`, `ui/src/yullo/screens/public/components/SubspaceLanding.tsx`, `ui/src/yullo/screens/public/components/IdentityBlock.tsx` only if its types require additive compatibility.

- [ ] Inspect the current public asset content route and extend its existing resolver to selected gallery assets, not just the hero. Resolve selected IDs server-side; check live page and live same-owner ancestors on every unauthenticated content read. Return no storage keys, private owner URLs, unrelated unused assets or unauthorized source images.
- [ ] Use the selected cover for event-list thumbnails and social preview through the existing authorized asset resolver, retaining logo_url as the legacy fallback. Do not store another copy of the same image.
- [ ] Add a public gallery projection containing only ordered eligible image IDs/URLs, alt text and dimensions. Public delivery must not enumerate every file in the Appearance asset library. Studio and public rendering consume this same projection for saved galleries; unsaved staging remains explicitly local to the editor.
- [ ] Render EventGallery through the shared SubspaceLanding component for preview and public pages. Preserve the recently fixed independent overview column and overlapping details card. Removing/hiding/unpublishing the artwork/page invalidates public gallery access using existing lifecycle/cache controls.
- [ ] Load the primary image promptly; use thumbnail-sized images for secondary previews, reserve dimensions to prevent layout shift and lazy-load offscreen/full-viewer images. Add image variants using existing image/storage utilities if available; do not fetch every full-size image on initial render.

### Task 4 — Appearance assistant integration

**Modify:** `app/orchestra/ai/prompts/yullo/appearance.py`, `app/orchestra/ai/appearance_preview/generate_appearance_suggestions.py`, the current validated appearance command/save path and editor asset context.

- [ ] Supply actual authorized selected-image IDs/count/dimensions. Preserve owner order and selected cover during rebuilds unless explicitly asked to change them. Do not manufacture photos or insert source images as gallery selections. AI chooses from supported composition/settings; the shared renderer owns accessible layout behavior.
- [ ] The first iteration has one count-aware gallery renderer, not several disconnected AI-only templates. A 1-image event must retain the existing good layout; 4+ photos must not push the overview below a tall thumbnail wall.

### Task 5 — Verification and rollout boundaries

- [ ] Run applicable existing appearance schema/asset/preview and identity tests only, plus TypeScript and production build. Existing paths include `tests/unit/yullo/appearance/test_schema.py`, `tests/unit/yullo/appearance/test_assets.py`, `tests/unit/yullo/test_appearance_preview.py`, `tests/unit/yullo/test_identity_service.py`, `ui/src/yullo/screens/appearance/presentation/schema.test.ts`, and `ui/src/yullo/screens/appearance/components/inspector/AssetManager` callers' existing tests. Find exact existing UI coverage again before running; no new test files are authorized.
- [ ] Manual/browser acceptance covers 0/1/2/3/4/12 images, the configured maximum, mixed portrait/landscape/poster images, reorder/cover change, delete-from-gallery vs stored-file deletion, upload failures/retry and cancellation, mobile/keyboard/reduced-motion, image failure, existing single-cover pages and Studio/public parity. Use an isolated namespace for any durable test uploads/data, never a live event implicitly.
- [ ] Check invalid/foreign/archived asset IDs, Draft/unpublished ancestors and source-private images cannot be served publicly. Explicitly report gaps if no existing regression coverage exercises populated galleries; request separate approval before adding tests.
- [ ] Do not backfill existing event galleries, publish assets, alter source sharing, commit, push or deploy without authorization. Update this same plan with implementation files/endpoints, verification, remaining gaps and any actual migration revision when work is approved and completed.


### 2026-11-17 — Fixed and replay-verified event tool schema

- User explicitly approved diagnostic model replay/tests with Amazonin public context. Reproduced the real reply through canonical public response preparation and the configured model with in-memory Agno history and read-only application DB access; no durable diagnostic chat or event/source change. Captured model arguments: empty strings for optional dates and an unrequested week window; tool returned invalid_filters and model incorrectly described it as unavailable.
- Root cause confirmed: Agno callable-derived tool schema represented nullable date fields as strings and nullable window as only its non-null enum. Replaced only the event tool's parameter schema with its existing Pydantic validation model's JSON schema, preserving null unions, defaults, date-time format and adding precise parameter descriptions. Blank date strings normalize to unset; actual malformed/reversed dates and invalid timezone remain rejected. Added validation logging containing field names only, including safe handling of model-level validation errors.
- Event prompt now specifies the exact unfiltered call for general questions, prohibits invented date windows/parent-name title search, requires a fresh lookup after earlier failures and one corrected retry for invalid_filters. Preserved current public/direct-child/owner/Live/disclosure filtering, explicit date filters, pagination and unrelated in-progress hierarchy/subspace work. Files: `app/yullo/services/spaces/hierarchy.py`, `app/orchestra/ai/prompts/yullo/composer.py`.
- Approved post-fix replay called list_events with timeframe=all and null dates/window, returned success with one event, and model response included the verified “All out on MIC” event link. Focused read-only checks passed for blank dates, explicit week, malformed dates, reversed date bounds and invalid timezone. Those checks caught and prompted correction of an initial diagnostic-log root-error handling bug before completion. Python parsing and scoped whitespace passed. No new persistent test files; no full test suite or authenticated browser replay. Standalone replay emitted existing usage-tracking NoEventLoopError warnings; these did not prevent the successful tool/reply and were outside this fix.
- Local fix only; no commit, push or deployment. Previous missing-event root-cause uncertainty above is resolved by this replay.
