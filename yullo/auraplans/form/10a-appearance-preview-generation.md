# Yullo Appearance Preview Generation Implementation Plan

## 2026-11-12 distinct sections from facts and retrieved chunks

Approved: augment section rebuilds with existing Space-scoped retrieval and the full current preview as exclusion context. Preserve existing entity/fact generation, extraction/review, image selection and Apply/Cancel. Do not exclude whole chunks or promote raw chunks into confirmed facts. No model change, new table, migration or automatic publication. Tests remain skipped by user instruction; use static checks and report live paths honestly.

- [x] Frontend: `AppearanceScreen.tsx` passes its merged `previewContent` to `useAppearancePreview.generatePreview(force, sectionType, currentContent)`; staged-only fallback remains for other callers. `preview/types.ts` and backend `schemas/appearance_preview.py` accept optional/default-empty `sourceChunks` references (`sourceItemId`, `sourceVersion`, `chunkId`), allowing grounded items with entity/fact/chunk support. Schema version 1 and existing JSON settings storage remain compatible; no migration.
- [x] Evidence: `app/orchestra/ai/appearance_preview/evidence.py` coordinates existing `load_chat_sources`, `retrieve_passages`, `passage_context`, `SourceAssetReferences` and bounded exact-chunk reads. Uses existing RAG top-K/context limits; explicitly marks excerpts. Exact repeat checks compare normalized titles or entity identity, never a shared chunk or broad fact alone. Other visible sections supply titles/summaries/entity IDs as exclusion context, not evidence; the current section is excluded from that list so its own rebuild is allowed.
- [x] Generation: `appearance.py` merges canonical/applied/saved/staged content and retrieves for the requested section. `appearance_preview/generation.py` accepts injected passages/existing sections, budgets all evidence, validates references only against context actually supplied, and drops exact repeats across/in sections. Descriptions are trimmed before evidence to preserve exclusion titles within budget. `prompts/yullo/appearance.py` asks for distinct relevant information and omission when unsupported; no distinct results return insufficient context without replacing current content. Generated items must cite supplied evidence; raw source claims remain separate from confirmed facts. Existing provider utility, model and full-layout fallback paths remain.
- [x] Persistence/public/images: shared support checks and merge callers in `appearance.py`/`api/public.py` batch-check actual chunk existence/current source revision on Apply, editor restore, live/public reads and initialization. Chunk example records cannot bypass those checks. `appearance_images.py` matches/preserves/selects images using direct chunk references and current registered asset hydration, reusing `load_chat_sources` and its existing selector/resolver. Entity media, facts, manual image choices/Remove, review and Apply/Cancel continue through the existing paths. Exact metadata reads are batched at the existing store's 20-ID limit.
- [x] Verification/handoff: frontend TypeScript passed; seven changed Python modules parse for Python 3.11 and import; preview JSON schemas resolve; focused Ruff E9/F and diff/whitespace checks passed. All merge/support call sites reviewed; unrelated incoming changes preserved. No tests written/run, provider generation, database writes, migration, commit or deployment.

Pending integration: real vector retrieval and passage novelty, generation quality, staged/applied exclusions, Apply → refresh/public delivery, source revision/removal/outage behavior and image associations have not been live-exercised. Semantic/reworded duplication remains an LLM responsibility; deterministic checks cover matching normalized titles/entity IDs. A small context budget or unavailable retrieval may leave insufficient distinct evidence; the existing preview then remains unchanged. Rebuild affected sections to prepare new drafts; previously applied duplicates are not rewritten automatically.

## 2026-11-12 applied section images rendering fix

Cause: section rebuilding, review and Apply preserve `imageUrl`/`assetId`, but `AuraIntro.tsx` rendered item images only for portfolio. Services/products (both grid and list variants), location and featured ignored the image fields, so reviewed images disappeared visually after Add to section.

- [x] `ui/src/yullo/screens/public/components/SectionItemImage.tsx`: one reusable item image renderer, bound directly to the owning item and section type. Card images and compact list thumbnails share failure handling and the existing image picker through exact section type/item key. Product images use contain; other images use cover. Empty/removed images keep text-only layouts. Broken images offer correction in the editor and are omitted publicly; no image substitution or cross-item index matching.
- [x] `ui/src/yullo/screens/public/components/AuraIntro.tsx`: render the selected image for services/products grid and list items, location items and the featured item. Preserve the existing portfolio layout and its controls, inline text editing, section placement, review/Apply/Cancel and image permission/resolution flow. The appearance iframe and public page use these same renderers, so eligible applied images display in both; no separate preview-only image store.
- [x] Verification: frontend TypeScript, focused Tailwind CSS compilation and scoped diff/whitespace review passed. No tests written/run under the standing skip instruction. Browser review → Apply → refresh/public image delivery remains unverified. No backend/schema/storage changes, migration, database writes, commit or deployment.

## 2026-11-12 image-enriched section review

Approved: enrich generated section items with existing authorized images; show thumbnails and reuse the existing picker for Change/Remove before Add to section. Preserve text-only generation when no suitable image exists and preserve manual choices on rebuild. Reuse source/chunk image matching, existing asset storage and the current Apply contract; do not introduce image generation, another index or a table.

- [x] Added `app/orchestra/ai/appearance_preview/images.py`: one current-image catalogue/resolver plus suggestion enrichment. Uses public entity field projections, existing source/disclosure/version checks, existing extracted-asset listing, exact chunk metadata and `select_chat_images`. Prefers entity media and structurally linked source images; caption matching stays within supporting sources. Missing metadata falls back to existing source matching; no eligible image leaves text intact. No extra model/image-generation/embedding call or index.
- [x] Existing item `imageUrl`/`assetId` fields are sufficient. Optional `currentContent` in backend/frontend request schemas passes staged choices for preservation without sending them to the LLM. Rebuild matches supporting record identity, using the title only to disambiguate duplicates; preserves applied/staged images and the existing empty-string Remove marker. Untrusted model image fields are discarded before suggestions. No new item schema version or database column.
- [x] `appearance.py` enriches successful generation, validates/canonicalizes selected images before Apply, and sanitizes restored/live content. `public.py` sanitizes applied images and authorizes uploaded section assets only through currently eligible applied content in a live Space; private editor drafts do not grant public access. Section images use public upload URLs publicly and authenticated URLs in the editor. Stale/private/paused source images are excluded. Hero source publication also uses the same eligible-source asset mode. Uploaded images in currently live sections cannot be archived until removed; stale hidden references do not block deletion.
- [x] `SectionDataModal.tsx` renders thumbnails/asset labels and accessible Choose/Change/Remove controls with image-load feedback. `AppearanceScreen.tsx` reuses the existing picker/updater; review-only selection remains staged until Add to section, and Cancel does not publish it. `useAppearancePreview.ts` passes current staged content. `AssetPickerModal.tsx` waits for uploads, prevents parallel submissions and retains upload errors for correction. CSS uses existing theme tokens, accent focus/hover, dark image outlines and native buttons/dialogs; no new motion or library.
- [x] Python 3.11 AST parsing, focused Ruff E9/F, frontend TypeScript and task-scoped whitespace checks passed. Tests remain skipped per standing user instruction; no tests added/edited, source/provider call, production-data change, migration, commit or deployment.

Pending: real source-image suggestion quality, authenticated/public image delivery, nested-dialog keyboard/focus behavior, upload error paths and browser rendering remain unverified. Older records lacking chunk provenance use caption matching within their supporting source or retain text only. Space-scoped owner uploads can always be chosen explicitly; new source-derived choices must currently be public and active.

## 2026-11-11 durable first-visit editor draft

Approved scope: generate the initial appearance once, save its layout/content privately in the backend, and restore it on refresh/revisit. This supersedes the earlier ephemeral-only initial preview policy. Public rendering still requires existing Save/Apply operations; manual Rebuild remains a reviewed candidate. Existing owner layouts must never be replaced by initialization.

- [x] Added `AppearanceEditorResponse` with validated `editorDraft`/`appearanceInitialized` fields in `app/yullo/schemas/appearance_preview.py`. `app/orchestra/ai/appearance_preview/persistence.py` stores the initial layout/content under `yullo_configs.settings.appearance_editor_draft` with an initialization marker. Owner/product checks and consistent Space → YulloSpace → settings locks serialize first visits; current eligible entity/fact/asset checks filter restored drafts. Unrelated settings remain intact.
- [x] Added owner-only `POST /api/v1/yullo/spaces/{space_id}/appearance/initialize` in `app/yullo/api/appearance.py`; repeated calls return the stored draft, and existing saved layouts skip generation. GET/PATCH appearance responses include private editor state. Initialization advances context with `public_content_changed=False`; existing public rendering uses only canonical/applied data.
- [x] Updated `ui/src/yullo/api/appearance.ts`, `AppearanceScreen.tsx`, and `components/AppearanceHeader.tsx`: first access initializes in the background without a rebuild dialog, revisits hydrate saved config/content, in-flight initialization/refetch preserves local edits, and saved candidates show “Draft saved.” Manual rebuild/review, Save/Apply, undo/redo, and unsaved-edit guards remain. Save includes restored candidate sections. Applying sections retires their stored candidates; `discardEditorDraft` in `app/yullo/schemas/appearance.py` preserves Reset/replacement behavior through the existing revision-checked Save.
- [x] Python AST/schema resolution, focused Ruff E9/F checks, frontend TypeScript and scoped whitespace checks passed. Tests remain skipped per user instruction. No new test cases, migrations, database probes/writes, commits or deployments performed during implementation.

Pending verification: real browser refresh/revisit, authenticated initialize/Save/Apply integration, concurrent-tab initialization and live provider behavior were not exercised. Persistence reuses the existing settings column, so no migration is required. Only the initial generated candidate is automatically saved; later unsaved edits retain the existing explicit Save flow.

> **For agentic workers:** Implement this plan task-by-task and track completion with the checkboxes. Do not commit or push unless the user explicitly authorizes it.

**Goal:** Make the existing Appearance Studio open with a complete, responsive landing preview immediately, then automatically replace example content with grounded Space-specific preview content without presenting Aura as a chatbot.

**Architecture:** The editor renders deterministic frontend fixtures synchronously so it never opens blank. On first access during a browser session, an authenticated preview endpoint loads publishable, confirmed data for the selected Space and uses the configured LLM provider to organize that data into a strict preview-only contract. The generated result lives only in editor state/session cache, can be rebuilt explicitly, and is never stored as knowledge, entities, or public landing content.

**Tech Stack:** React 18, TypeScript, TanStack Query, Zod, Motion for React, FastAPI, Pydantic, SQLAlchemy, configured OpenAI-compatible providers through `get_async_openai_clients`.

**Spec:** Companion to `yullo/auraplans/form/10-appearance-form.md`.

## Global constraints

- Keep backend work under `app/yullo/` and frontend work under `ui/src/yullo/`.
- Extend the existing Appearance page, draft history and real public renderer. Do not create a second landing renderer.
- The editor displays deterministic fixtures immediately. LLM latency must never block opening the editor.
- Automatically generate once per Space per browser session after the Appearance response is ready. Do not require an initial button click.
- Provide **Rebuild preview** after the first automatic attempt.
- Preview content is editor-only and ephemeral. Do not write it to `yullo_space_entities`, `kb_facts`, knowledge documents, `appearance_config`, conversation tables, or the public API.
- Never expose example fixtures or editor-generated preview content on the public Yullo Link.
- The LLM may organize, shorten and label supplied facts. It must not invent services, portfolio work, products, locations, events, prices, statistics, testimonials, URLs or capabilities.
- Only active, reviewed, publishable same-Space entities may enter the preview-generation prompt.
- Use `get_async_openai_clients`; do not instantiate a provider client directly.
- Provider/model/timeout/context/item limits must come from validated Appearance runtime configuration.
- Return strict JSON validated by Pydantic and Zod. Reject unknown properties.
- No chat bubbles, Aura avatar, typing dots, shimmer, bounce, perpetual pulse, glow, or conversational transcript.
- Use semantic Yullo tokens, `motion/react`, easing `[0.22, 1, 0.36, 1]`, and respect `prefers-reduced-motion`.
- Preserve all unrelated work in the repository.

---

## User experience

### First access

```text
Appearance response loads
        ↓
Deterministic purpose-specific fixtures render immediately
        ↓
Small status: “Preparing a preview from this Space…”
        ↓
Authenticated grounded generation runs in the background
        ↓
Validated sections replace matching fixtures with restrained motion
        ↓
Status: “Preview built from 4 confirmed details”   Rebuild preview
```

The owner can use theme, emphasis, accent, background, section order, density, device and network controls throughout generation. A generation result updates content only; it must not overwrite the current appearance draft.

### Later access during the same browser session

Load the validated cached preview immediately from `sessionStorage`. Do not call the LLM again unless the owner chooses **Rebuild preview**.

### Failure or insufficient context

- Keep fixtures visible and usable.
- Show one quiet line: `Using example content — add confirmed Space details for a tailored preview.`
- Do not display provider errors, stack traces or retry loops.
- **Rebuild preview** remains available.

### Rebuild

Rebuild bypasses the session cache, calls the same endpoint, and replaces only the preview content after successful validation. A failed rebuild leaves the current preview unchanged.

---

## Canonical preview-only contract

Backend Pydantic and frontend Zod definitions must match exactly.

```ts
type PreviewSectionType =
  | 'services'
  | 'portfolio'
  | 'products'
  | 'location'
  | 'featured'
  | 'prompt_starters'

type PreviewContentSource = 'example' | 'grounded'

interface AppearancePreviewItem {
  key: string
  title: string
  description?: string | null
  meta?: string | null
  source: PreviewContentSource
  sourceEntityId?: string | null
}

interface AppearancePreviewSection {
  type: PreviewSectionType
  eyebrow?: string | null
  heading: string
  items: AppearancePreviewItem[]
}

interface AppearancePreviewContent {
  schemaVersion: 1
  sections: AppearancePreviewSection[]
}

interface AppearancePreviewRequest {
  currentConfig: SpacePresentationConfigV1
  force: boolean
}

interface AppearancePreviewResponse {
  status: 'ready' | 'insufficient_context' | 'unavailable'
  content: AppearancePreviewContent | null
  explanation: string
  groundedEntityIds: string[]
  inputFingerprint: string
}
```

Validation limits:

- At most one section of each type.
- At most four items per section.
- `title`: 1–120 characters.
- `description`: at most 240 characters.
- `meta`: at most 100 characters.
- `eyebrow`: at most 60 characters.
- `heading`: 1–100 characters.
- Grounded items require a supplied same-Space entity ID.
- The backend assigns stable `key` values after validation; do not trust model-generated keys.
- The endpoint never returns `source: example`; examples are frontend-owned fixtures only.

---

## Grounding and generation rules

### Eligible input

Reuse the owner and product boundary already used by `_appearance_context`. Load:

- Space display name, purpose, category, About and logo presence.
- `YulloSpaceEntity` rows matching the selected Space.
- `is_active = true`.
- `is_public = true`.
- `review_status IN ('owner_confirmed', 'source_authoritative')`.
- `visibility IN ('public', 'public_aura')`, with the existing reviewed legacy-null compatibility rule only if already approved elsewhere.
- Entity types `offering`, `portfolio_item`, `location`, `event`, and `action`.

Do not send complete rows, evidence blobs, private fields or unrelated configuration to the model. Project each entity into an allowlisted prompt DTO:

```python
{
    "id": str(entity.id),
    "type": entity.entity_type,
    "title": approved_title,
    "description": approved_description,
    "meta": approved_short_metadata,
}
```

Apply field visibility before building this DTO. If the policy layer cannot prove a field is public-preview eligible, omit it.

### Deterministic behavior before the LLM

If no eligible entity exists, return `insufficient_context` without calling a provider. Identity remains real and the frontend retains fixtures for design purposes.

Build `inputFingerprint` from normalized Space identity, projected entity IDs/revisions and prompt version. Never include timestamps or appearance choices that do not affect content; changing an accent must not trigger regeneration.

### Model prompt

Use this task-specific system prompt:

```text
You organize supplied Yullo Space information into preview-only landing sections.
Return one JSON object matching the supplied schema.
Use only the supplied entities and preserve each used entity ID.
You may shorten or clarify supplied wording without changing its meaning.
Do not invent services, products, portfolio work, locations, events, prices,
statistics, testimonials, links, contact details, claims or capabilities.
Omit a section when no supplied entity supports it.
Use at most four items per section and concise public-facing language.
Return data only. Never output HTML, CSS, JSX, Markdown or design instructions.
```

Use temperature `0.1`, JSON response format, configured timeout and zero SDK retries. Iterate configured providers in priority order. Validate the returned entity IDs against the projected input before returning a response.

### Mapping

```text
offering(kind=service or unspecified) → services
offering(kind=product)                → products
portfolio_item                        → portfolio
location                              → location
event or explicitly featured item    → featured
```

Prompt starters are deterministic frontend labels derived only from generated section availability:

```text
services  → “What do you offer?”
portfolio → “Show me your work”
location  → “Where are you located?”
featured  → “What’s happening next?”
```

Do not use an LLM to generate questions that imply unsupported capabilities.

---

## File structure

### Create

```text
app/yullo/schemas/appearance_preview.py
  Strict Pydantic request, response, section and item contracts.

app/yullo/services/appearance/preview.py
  Owner-scoped context projection, fingerprinting, provider call,
  post-validation and generation orchestration.

ui/src/yullo/screens/appearance/preview/types.ts
  Zod schemas and inferred TypeScript types matching the backend.

ui/src/yullo/screens/appearance/preview/fixtures.ts
  Purpose-specific deterministic example sections.

ui/src/yullo/screens/appearance/preview/mergePreviewContent.ts
  Pure merge: grounded section replaces the corresponding fixture section.

ui/src/yullo/screens/appearance/preview/useAppearancePreview.ts
  Automatic first-load generation, session cache, rebuild and failure state.

ui/src/yullo/screens/appearance/preview/PreviewDirection.tsx
  Non-chat generation status and Rebuild control.

ui/src/yullo/screens/appearance/preview/PreviewSection.tsx
  Editorial preview-only rendering and source-safe motion wrapper.
```

### Modify

```text
app/yullo/api/appearance.py
  Add POST /{space_id}/appearance/preview.

app/yullo/config/appearance.py
  Add validated preview-generation configuration.

app/yullo/services/appearance_assistant.py
  Reuse a shared owner context helper only if extraction avoids changing
  the existing recommendation/command behavior.

ui/src/yullo/api/appearance.ts
  Add generatePreview(spaceId, request, signal).

ui/src/yullo/screens/appearance/AppearanceScreen.tsx
  Own the preview hook and pass preview content/status to canvas and inspector.

ui/src/yullo/screens/appearance/components/AppearanceCanvas.tsx
ui/src/yullo/screens/appearance/components/PublicLinkPreview.tsx
ui/src/yullo/screens/appearance/components/inspector/AppearanceInspector.tsx
  Thread preview content and place PreviewDirection above Theme.

ui/src/yullo/screens/public/PublicSpaceExperience.tsx
ui/src/yullo/screens/public/components/AuraExperience.tsx
ui/src/yullo/screens/public/components/AuraIntro.tsx
  Accept optional editor preview content. Render no example sections when absent.

ui/src/yullo/screens/appearance/appearance.css
  Add editorial status, section-transition and responsive styles.
```

Do not convert `app/yullo/schemas/appearance.py` into an `appearance/` package merely to obtain a nested filename. That migration has no product value and risks import churn. The API path is `/appearance/preview`; the Python file remains `appearance_preview.py`.

---

## Task 1: Define matching strict contracts

**Files:**

- Create: `app/yullo/schemas/appearance_preview.py`
- Create: `ui/src/yullo/screens/appearance/preview/types.ts`
- Test: `tests/unit/schemas/test_yullo_appearance_preview.py`
- Test: `ui/src/yullo/screens/appearance/preview/types.test.ts`

**Produces:** `AppearancePreviewRequest`, `AppearancePreviewResponse`, `AppearancePreviewContent`, `AppearancePreviewSection`, `AppearancePreviewItem` and their Zod equivalents.

- [ ] Add backend enum and strict Pydantic contracts with the exact aliases and limits defined above.
- [ ] Add matching strict Zod contracts and infer exported TypeScript types.
- [ ] Verify unknown fields, duplicate section types, oversized items and grounded items without `sourceEntityId` are rejected.
- [ ] Run:

```bash
.venv/bin/pytest -q tests/unit/schemas/test_yullo_appearance_preview.py
cd ui && npm test -- --run src/yullo/screens/appearance/preview/types.test.ts
```

- [ ] Stop for review. Commit only if the user explicitly authorizes it.

---

## Task 2: Build deny-by-default grounded context

**Files:**

- Create: `app/yullo/services/appearance_preview.py`
- Modify only if useful: `app/yullo/services/appearance_assistant.py`
- Test: `tests/unit/yullo/test_appearance_preview.py`

**Produces:**

```python
async def collect_preview_context(
    db: AsyncSession, *, user_id: UUID, space_id: UUID
) -> PreviewGenerationContext

def build_preview_fingerprint(context: PreviewGenerationContext) -> str
```

- [ ] Enforce authenticated owner, `Space.product == 'yullo'`, and exact Space ID before reading entities.
- [ ] Project only eligible entity types and approved public-preview fields.
- [ ] Sort projected entities by `sort_order`, then ID for deterministic prompts.
- [ ] Include entity revision in the fingerprint so confirmed content edits invalidate prior results.
- [ ] Verify private, inactive, extracted, rejected and cross-Space rows never enter context.
- [ ] Verify fingerprint stability for identical normalized input.
- [ ] Run:

```bash
.venv/bin/pytest -q tests/unit/yullo/test_appearance_preview.py
```

- [ ] Stop for review. Commit only if explicitly authorized.

---

## Task 3: Add configurable preview generation

**Files:**

- Modify: `app/yullo/config/appearance.py`
- Modify: `app/yullo/services/appearance_preview.py`
- Test: `tests/unit/yullo/test_appearance_preview.py`

**Configuration:**

```python
preview_generation_enabled: bool = True
preview_model: str = "gpt-4o-mini"
preview_timeout_seconds: float = 15.0
preview_max_context_characters: int = 6000
preview_max_items_per_section: int = 4
preview_prompt_version: str = "v1"
```

Environment names:

```text
YULLO_APPEARANCE_PREVIEW_ENABLED
YULLO_APPEARANCE_PREVIEW_MODEL
YULLO_APPEARANCE_PREVIEW_TIMEOUT_SECONDS
YULLO_APPEARANCE_PREVIEW_MAX_CONTEXT_CHARACTERS
YULLO_APPEARANCE_PREVIEW_MAX_ITEMS_PER_SECTION
YULLO_APPEARANCE_PREVIEW_PROMPT_VERSION
```

**Produces:**

```python
async def generate_appearance_preview(
    db: AsyncSession,
    *,
    user_id: UUID,
    space_id: UUID,
    request: AppearancePreviewRequest,
) -> AppearancePreviewResponse
```

- [ ] Return `insufficient_context` before provider initialization when no eligible entity exists.
- [ ] Use `get_async_openai_clients` with configured model, timeout and zero retries.
- [ ] Apply the exact prompt and structured JSON validation.
- [ ] Recheck every returned `sourceEntityId` against the eligible prompt map.
- [ ] Assign deterministic keys as `{section_type}:{entity_id}` after model validation.
- [ ] On provider exhaustion return `unavailable`; do not raise raw provider errors to the UI.
- [ ] Log Space ID, provider, model, status, latency and counts; never log prompt content or entity payloads.
- [ ] Verify an invented ID causes rejection and an unavailable provider preserves a typed response.
- [ ] Run:

```bash
.venv/bin/pytest -q tests/unit/yullo/test_appearance_preview.py
.venv/bin/python -m ruff check app/yullo/config/appearance.py app/yullo/services/appearance_preview.py app/yullo/schemas/appearance_preview.py
```

- [ ] Stop for review. Commit only if explicitly authorized.

---

## Task 4: Expose the authenticated endpoint

**Files:**

- Modify: `app/yullo/api/appearance.py`
- Test: `tests/api/test_yullo_appearance_preview.py`

**Endpoint:**

```text
POST /api/v1/yullo/spaces/{space_id}/appearance/preview
```

Request:

```json
{
  "currentConfig": {
    "schemaVersion": 1,
    "themePreset": "clean",
    "landingEmphasis": "services",
    "accent": "yullo",
    "backgroundTreatment": "soft",
    "hero": {"layout": "centered"},
    "sections": [{"type": "identity", "visible": true}],
    "visualDensity": "balanced",
    "networkIntensity": "very_low",
    "presentationSource": "owner"
  },
  "force": false
}
```

- [ ] Add a thin authenticated route using `current_user` and the existing DB dependency.
- [ ] Do not commit the database transaction; the service is read-only.
- [ ] Return the strict response model with aliases.
- [ ] Verify unauthenticated, wrong-owner, Support247 and cross-Space calls fail without invoking a provider.
- [ ] Run:

```bash
.venv/bin/pytest -q tests/api/test_yullo_appearance_preview.py
```

- [ ] Stop for review. Commit only if explicitly authorized.

---

## Task 5: Add deterministic fixtures and merge behavior

**Files:**

- Create: `ui/src/yullo/screens/appearance/preview/fixtures.ts`
- Create: `ui/src/yullo/screens/appearance/preview/mergePreviewContent.ts`
- Test: `ui/src/yullo/screens/appearance/preview/fixtures.test.ts`

**Produces:**

```ts
function createAppearancePreviewFixtures(
  purpose: SpacePurpose,
  identity: AppearanceSpaceSummary,
): AppearancePreviewContent

function mergeAppearancePreview(
  fixture: AppearancePreviewContent,
  grounded: AppearancePreviewContent | null,
): AppearancePreviewContent
```

- [ ] Provide restrained example content for business, creator, person and organization purposes.
- [ ] Label every fixture item `source: 'example'`; never attach entity IDs.
- [ ] Use the real Space name only in identity-safe headings. Do not synthesize claims about the Space.
- [ ] Replace a fixture section only when a validated grounded section of the same type contains items.
- [ ] Preserve the current `config.sections` order at render time rather than embedding order in fixtures.
- [ ] Verify fixtures are deterministic and a grounded section replaces only its matching example section.
- [ ] Run:

```bash
cd ui && npm test -- --run src/yullo/screens/appearance/preview/fixtures.test.ts
```

- [ ] Stop for review. Commit only if explicitly authorized.

---

## Task 6: Implement automatic generation and session caching

**Files:**

- Modify: `ui/src/yullo/api/appearance.ts`
- Create: `ui/src/yullo/screens/appearance/preview/useAppearancePreview.ts`
- Test: `ui/src/yullo/screens/appearance/preview/useAppearancePreview.test.tsx`

**Produces:**

```ts
interface UseAppearancePreviewResult {
  content: AppearancePreviewContent
  status: 'example' | 'generating' | 'ready' | 'unavailable'
  explanation: string
  groundedCount: number
  rebuild: () => Promise<void>
  isRebuilding: boolean
}
```

- [ ] Add `appearanceApi.generatePreview(spaceId, request, signal)`.
- [ ] Build fixtures synchronously before any network request.
- [ ] Read `sessionStorage` key `yullo:appearance-preview:v1:{spaceId}` and validate it with Zod before use.
- [ ] Automatically call the endpoint once when there is no valid session result.
- [ ] Merge grounded content over fixtures only after complete response validation.
- [ ] Store `{content,inputFingerprint,explanation,groundedEntityIds}` after `status=ready`.
- [ ] `rebuild()` sends `force:true`, retains current content while pending, and replaces cache only on success.
- [ ] Cancel an in-flight request when Space ID changes or the screen unmounts.
- [ ] Never regenerate because accent, background, device or density changes.
- [ ] Verify immediate fixtures, one automatic request, cache reuse, rebuild bypass and failure preservation.
- [ ] Run:

```bash
cd ui && npm test -- --run src/yullo/screens/appearance/preview/useAppearancePreview.test.tsx
```

- [ ] Stop for review. Commit only if explicitly authorized.

---

## Task 7: Integrate the preview without leaking it publicly

**Files:**

- Modify: `ui/src/yullo/screens/appearance/AppearanceScreen.tsx`
- Modify: `ui/src/yullo/screens/appearance/components/AppearanceCanvas.tsx`
- Modify: `ui/src/yullo/screens/appearance/components/PublicLinkPreview.tsx`
- Modify: `ui/src/yullo/screens/public/PublicSpaceExperience.tsx`
- Modify: `ui/src/yullo/screens/public/components/AuraExperience.tsx`
- Modify: `ui/src/yullo/screens/public/components/AuraIntro.tsx`
- Create: `ui/src/yullo/screens/appearance/preview/PreviewSection.tsx`
- Test: `ui/src/yullo/screens/appearance/preview/previewIsolation.test.tsx`

- [ ] Instantiate `useAppearancePreview` only inside `AppearanceScreen`.
- [ ] Thread `previewContent` explicitly through the editor preview component chain.
- [ ] Remove `MockServices`, `MockPortfolio`, `MockProducts`, `MockLocation` and `MockFeatured` from `AuraIntro.tsx`.
- [ ] Render `PreviewSection` only when the optional editor preview prop exists.
- [ ] When `PublicYulloLink` renders without editor preview content, unavailable sections return `null` rather than examples.
- [ ] Preserve real identity, appearance config, hero asset and prompt composer in both contexts.
- [ ] Render sections in `presentation.sections` order and honor `visible` immediately.
- [ ] Verify examples appear in Appearance Studio and never appear in the public page component tree.
- [ ] Run:

```bash
cd ui && npm test -- --run src/yullo/screens/appearance/preview/previewIsolation.test.tsx
```

- [ ] Stop for review. Commit only if explicitly authorized.

---

## Task 8: Add the editorial generation control and motion

**Files:**

- Create: `ui/src/yullo/screens/appearance/preview/PreviewDirection.tsx`
- Modify: `ui/src/yullo/screens/appearance/components/inspector/AppearanceInspector.tsx`
- Modify: `ui/src/yullo/screens/appearance/preview/PreviewSection.tsx`
- Modify: `ui/src/yullo/screens/appearance/appearance.css`

### Placement

Place **Preview direction** as the first inspector band, before Theme. It is a typographic band separated by a thin rule, not a rounded card.

```text
PREVIEW DIRECTION

Preparing a preview from this Space…

or

Built from 4 confirmed details             Rebuild preview
```

Do not add a conversational transcript. Do not reuse `AppearanceAuraDesigner` for this status. The existing Aura designer may continue changing allowlisted appearance configuration later in the inspector.

### Motion implementation

- [x] Wrap visible preview sections in `motion.section` with stable section-type keys and `layout="position"`.
- [x] Initial fixture render is immediate; do not sequence the entire page on load.
- [x] While generating, set only generated-content sections to opacity `.65`; keep controls and identity fully interactive.
- [x] On grounded replacement, animate `opacity: 0→1` and `y: 8→0` over `220ms` with `[0.22,1,0.36,1]`.
- [x] Stagger replaced sections by `70ms`, capped at `280ms` total.
- [x] Draw one 1px accent trace across the section anchor over `320ms`; remove it after completion.
- [x] Apply a low-opacity accent background wash for `650ms`, then return to transparent.
- [x] Section reorder uses Motion layout animation at `280ms` without scale or bounce.
- [x] Rebuild keeps current content visible; use the same replacement animation only after success.
- [x] Under reduced motion, disable translation, staggering and trace animation; replace content instantly.

### Responsive behavior

- Desktop/tablet: status sits at the top of the inspector; preview remains dominant.
- Compact/mobile Customize mode: status is full width and Rebuild has a minimum 44px target.
- Compact/mobile Preview mode: generated sections use the actual mobile public layout, never scaled desktop.
- No horizontal overflow at 360px.

- [x] Verify keyboard focus, disabled rebuild state, `aria-live="polite"` status and visible focus rings.
- [x] Stop for review. Commit only if explicitly authorized.

---

## Task 9: Focused end-to-end verification

- [x] Run backend checks:

```bash
.venv/bin/pytest -q \
  tests/unit/schemas/test_yullo_appearance_preview.py \
  tests/unit/yullo/test_appearance_preview.py \
  tests/api/test_yullo_appearance_preview.py
```

- [x] Run frontend checks:

```bash
cd ui
npm test -- --run src/yullo/screens/appearance/preview
npm run type-check
npm run build
```

- [ ] Verify manually at widths 360, 768, 899, 900, 1024, 1200 and 1440 (blocked by saved localhost browser permission):

```text
Fixtures appear immediately.
Automatic generation runs once without blocking controls.
Generated content replaces matching fixture sections.
Rebuild retains old content until success.
Theme/accent/background/device controls remain live during generation.
Hidden and reordered sections update immediately.
Reduced motion is still understandable.
Public Yullo Link contains no example/editor preview content.
```

- [x] Confirm no database row is created or modified by `/appearance/preview`.
- [x] Confirm logs contain no source text or entity payload.
- [x] Review the final diff for files outside the declared Yullo paths.
- [x] Report verification results and any unverified provider path. Do not commit or push without explicit authorization.

---

## Completion criteria

- Appearance Studio always opens with a useful landing preview.
- First-session grounded generation happens automatically and never blocks editing.
- Rebuild works without clearing a successful preview.
- All generated words trace to eligible same-Space input.
- Empty or failed generation leaves deterministic example content intact.
- Preview generation changes content only, never appearance configuration.
- The experience reads as an editorial design tool, not a chatbot.
- Example and generated preview content cannot reach the public Yullo Link.
- Desktop, tablet, compact and reduced-motion behavior pass focused verification.

## 2026-09-27 integration hardening

- Preview requests now validate request/response contracts, cancel stale requests, and keep successful content when rebuilding fails.
- Session caching is keyed only by Space, so theme, emphasis, accent, background, visibility, and ordering edits update the shared renderer without calling the LLM again.
- The backend applies one canonical public entity policy, field-level projection, prompt context limits, configured prompt version, and empty-result handling.
- Public landing sections are built deterministically from confirmed public entities. Editor fixtures remain editor-only and are labeled **Example layout**.
- The public client validates landing content with the same strict Zod contract before rendering it.
- Focused verification: 7 backend tests, 14 frontend tests, TypeScript, and production build passed.

## 2026-09-29 source-to-preview wiring

- [x] Added authenticated URL, text and file source routes for both draft and live Yullo Spaces.
- [x] Source confirmation now queues full ingestion; source pause removes derived entities from public use.
- [x] Full ingestion now runs grounded, config-driven entity extraction and records its status separately from indexing and fact extraction.
- [x] Extracted entities remain private review candidates until the owner selects **Use on public page**.
- [x] Appearance rebuild can consume those confirmed public entities through the existing deterministic preview service.
- [x] Removed SpaceX/demo facts and local-only review actions from the real knowledge flow.
- [x] Added real source list/detail/content/retry APIs used by the knowledge UI.
- [x] Knowledge UI now refreshes source and extracted-entity state while ingestion runs, including after **Use source** and retry.
- [x] Removed the old client-only **Save facts** path; facts are now read from the canonical ingestion result instead of silently posting an ignored payload.
- [x] Optional URL labels persist as the source title.
- [x] Focused verification passed: 9 backend tests, Python compilation, frontend TypeScript checking, and the production UI build.
- [ ] Live database ingestion remains to be exercised manually; the database-backed source test could not connect to local PostgreSQL from the sandbox.

## 2026-10-03 owner review completion

- [x] Added owner- and Space-scoped canonical fact review endpoints.
- [x] Fact confirmation now sets `owner_confirmed`, legacy `verified`, and verification time together; rejection clears authoritative use.
- [x] Added source-linked structured-detail responses with stored evidence excerpts and locators.
- [x] Added structured-detail Edit, Keep private, Use on public page, and Reject actions.
- [x] Public use requires explicit confirmation and extracted details remain private by default.
- [x] Fact and entity changes increment `yullo_spaces.context_version` so downstream previews can detect stale context.
- [x] Source review is responsive: full-width on compact screens and a wider 720px review surface on desktop.
- [x] Python compilation, four focused fact-review tests, entity extraction, TypeScript, and production build passed.
- [ ] Database-backed isolation tests and live UI review still require the local PostgreSQL/browser environment; sandbox access remains blocked.

## 2026-10-08 live-content investigation (analysis only)

### 2026-10-13 fact-backed section fix — implemented

- Section generation now includes current authoritative facts from this Space's active knowledge bases, using the canonical fact/source lifecycle filter. Read-only SpaceX inspection found 10 eligible facts, including 3 use-case facts; structured offerings alone previously excluded Services.
- Added `sourceFactIds` item support and `groundedFactIds` response metadata in backend/frontend schemas. The LLM receives the requested section and evidence; unsupported references and wrong-section responses are rejected. No content is published during generation.
- Apply and public rendering revalidate fact references; revoked or unavailable support removes applied items. Examples, inline controls, confirmations and explicit Apply remain in place. Empty builds display actionable Knowledge guidance and preserve the current draft.
- Apply refreshes the appearance revision while preserving layout edits. Discard and Space changes invalidate pending generation responses.
- Files: `app/yullo/services/appearance_preview.py`, `schemas/appearance_preview.py`, `config/appearance.py`, `prompts/appearance.py`, `api/public.py`; frontend `AppearanceScreen.tsx`, preview schemas/hook and focused tests. Endpoints: POST preview, PUT preview/section, GET preview/live and public Space rendering. No migration needed or database writes performed for verification.
- Verification: 18 backend schema/service/API tests, 14 frontend preview tests and TypeScript passed. Database count was read-only. Repository diff review found existing unrelated whitespace issues, left untouched.
- Pending: browser interaction and a live AI-provider call. Automatic approval review rejected sending the Space's confirmed facts to the configured external provider without explicit approval for that transmission; mocked provider generation/Apply/revocation passed.

- Traced source ingestion → private extracted entity candidates → owner confirmation/public visibility → public entity projection → appearance preview/public landing renderer.
- Confirmed `AppearanceScreen` always merges frontend fixtures with generated content. `mergePreviewContent.ts` retains every fixture section lacking a nonempty grounded replacement; rebuilding cannot remove these examples.
- `useAppearancePreview.ts` caches ready and insufficient-context responses by Space in sessionStorage, returns cached results without revalidation, and does not consume context_version or compare inputFingerprint. Entity mutations invalidate entity queries, not this cache.
- `/appearance/preview` with force=true deterministically recomposes eligible entities; it does not ingest sources, approve candidates, persist content, or publish appearance. Its path still applies the LLM context character budget before deterministic composition. Landing sections are capped at four items.
- Public GET builds deterministic landing content from the same public entity projection; initial editor generation can instead use an LLM. Editor prompt starters are hardcoded in PublicLinkPreview. Thus sharing the renderer does not guarantee matching content.
- Additional renderer gap: AuraIntro gates section wrappers on presence of the entire content object, rather than a nonempty matching section. Missing sections can render fallback skeletons and Example layout labels publicly; verify and fix this boundary before claiming full public isolation.
- Recommended design, pending approval: default to canonical live public-eligible content plus unsaved appearance configuration; hide empty sections in the canvas and explain missing/unreviewed content in the inspector. Offer examples only through an explicit layout-sample mode. Reuse deterministic composition and prompt selection for editor/public routes, independent of optional AI generation limits. Revalidate using context_version/content revision after mutations and on revisit/focus; manual Refresh is a recovery control. Keep approval and publication boundaries intact. Define first-four curation/View all separately if all offerings must be accessible.
- Verification: source inspection only; browser tool reported no available browser. Exact database eligibility/counts and current session cache for Space c55cd855-a97f-45ae-aa1e-6e3b525c8480 were not inspected. No application code, database data, or publication state changed.
- Pending: approve design, implement within this plan, test empty/partial content, review/private/reject/source-pause invalidation, public/editor parity, cache revalidation, and live local integration.

## 2026-10-08 example visibility correction

- Replaced native browser confirmation prompts with a themed section confirmation dialog: accent icon, section label, action-specific explanation, Cancel/Confirm, blurred backdrop, and reduced-motion-aware entrance. Uses modal HTML dialog for focus containment and Escape handling, with accessible title/description. TypeScript passed; visual browser verification remains pending.

- Placement refinement: icons now sit inline immediately beside each section heading, with Example layout aligned to the right of the same heading row. Removed the separate icon row and its extra top spacing. Hidden sections retain the same heading and inline Unhide control.

- Final control placement: Hide/Unhide and Build/Rebuild are compact icon buttons at the top-right of each canvas section, with hover/focus tooltips, accessible labels, and confirmation before performing either action. Removed the duplicate example/build buttons from the inspector and the separate titled toolbar. Hidden placeholders retain only Unhide. Existing Apply/Discard review actions remain. TypeScript passed; live browser interaction is unverified.

- Section AI generation now sends `sectionType` to `/appearance/preview`. The backend selects matching approved public entities, explicitly asks the configured LLM what heading/items to display in that section, includes the JSON output schema, and validates returned section and entity IDs. Section builds use the LLM even with force=true and report unavailable instead of substituting deterministic content when providers fail. Successful output is displayed as the existing review draft, requiring Apply. Verified with 8 service tests (including mocked LLM request/response and missing-provider behavior) and TypeScript; a live provider call was not performed.

- Follow-up: every content section now has an editor-only toolbar above its canvas content. Hide retains a blank labeled placeholder with Unhide; the section content and AI build control return only after Unhide. Existing section visibility is used, so saving appearance also honors hidden sections publicly. Missing section types are normalized into the editor configuration so all five sample sections are available. AI controls in the inspector are also omitted for hidden sections. TypeScript passed; browser interaction remains unverified.

- User clarified that examples must appear by default as starting points for sections without real content. This supersedes the hidden-by-default decision below.
- Restored fixture fallback beneath live content and AI drafts. Explicit Hide example removes only the sample; Show example restores it. Building retains the sample until a supported draft replaces it; empty/failed generation leaves the starting point visible. Discard restores live content or the sample fallback.
- Example visibility is editor-only and resets when switching Spaces. Public content still requires Apply.

## 2026-10-08 explicit section review implementation

- [x] Appearance now opens from canonical live content and does not add examples by default.
- [x] Added per-section **Show example / Hide example** and **Build / Rebuild with AI** controls.
- [x] AI output remains an editor draft until the owner chooses **Apply**; **Discard** restores live content.
- [x] Applied section wording is stored in `yullo_configs.settings.appearance_applied_sections` and advances the Space context/publication version.
- [x] Apply revalidates that every item is grounded, still public, and belongs to the requested section.
- [x] Public rendering overlays applied wording only while its supporting entities remain eligible; private, rejected, paused or deleted support removes it.
- [x] Empty public sections no longer render sample skeletons or example labels.
- [x] Removed automatic session-cached AI generation; **Refresh live content** now reloads canonical data.
- Verification: focused backend schema/service/API tests passed; frontend preview tests, TypeScript and production build passed after the final test update. Live browser/database interaction remains unverified in this environment.

## Voyager publication and responsive Featured

- The shared AuraIntro and IdentityBlock use a compact mobile opening, wrapping identity text and a shrinkable hero grid. Theme emphasis scales the heading within the layout.
- AuraIntro, SectionItemImage and aura-intro.css render every Featured item in order, retaining per-item editing. The collage adapts to its container in Studio and on the visitor page.
- Regenerated Voyager Featured through Studio, reviewed and applied four grounded items. Reloaded the local public link and verified all four photos decoded. Browser checks passed at 320, 390 and 1440 CSS pixels. At 390 the visitor scroll area now measures 385/385 pixels and the heading begins 16 pixels below the header. Frontend TypeScript passed. No backend or migration changes.

## Portfolio film playback and publishable photo selection

- The shared scraper recognizes a page’s primary native video or Open Graph film. The owner preview and public Space responses now return galleryVideos for explicitly shared, current source links. Direct HTTPS video links also work. Older film pages can be refreshed through Re-extract.
- GalleryFilm and AuraIntro render an inline player, duration from media metadata, native controls and a source fallback. The portfolio uses full captions in a single column on narrow screens.
- The appearance asset picker and image suggestion service use the same hydrated, authorized Space sources as the publication validator. Suggestions prefer available evidence and avoid repeating automatic selections.
- Re-extracted the shared Everest film, regenerated its portfolio, reviewed its captions, picked two photos and the matching film still, and published the result locally. Compared all 42 picker IDs against the validator with zero mismatches. Actual playback advanced on 390 × 844 and 1440 × 900 with a 2:00 duration. At 320 and 390 pixels all four mobile captions fit and the scrolling region had zero horizontal overflow.

## Automatic portfolio media, multiple sections and owner colors

- The existing appearance rebuild endpoint now retrieves visitor-eligible passages for full layouts. The appearance generator can produce separate portfolio and featured sections from those passages. The media resolver ranks approved Space photos and shared films against each item's subject and evidence. Automatic photos can be reconsidered, while explicit picks, removals and legacy selections are preserved.
- Appearance schemas, Studio inspector, theme tokens and public gallery now support an optional portfolio film selection, custom canvas and halo colors, palette presets and the existing intensity and section controls. The appearance save and section apply endpoints validate selected films against shared films in the same Space. No migration.
- Published Moon Atlas on localhost from two NASA sources through Studio without picking media. The gallery paired the lunar-phase visualization (4:52, verified playing) with the Tycho crater photo (1024 px). A section refresh replaced an illustrative Moon picture under a specific dataset with text-only Credits and Datasets. The public configuration retained automatic film selection and a mint canvas / teal halo. One eligible film was available in the browser. A separate resolver check with two eligible films sharing a title word selected only the film about the requested subject.
- Verified the published gallery and highlights at 390 × 844 and 1440 × 900. Scroll and client widths matched (385 px and 1435 px). Frontend type-check and Python compilation passed.

## Night Exposure photographer demo

- Published the local creator Space `night-exposure-photo-demo` from three NASA still-photo pages and two time-lapse pages. All five sources were ready before generation. The existing gallery service returned both films and the appearance resolver returned five eligible images.
- The full layout and the portfolio-only refresh each selected the Türkiye lightning photograph as the sole card. Neither selected a film. The published portfolio contained an empty galleryVideoIds array and there was no owner override. Neither film source was cited by the card. No photos or films were picked by hand.
- Confirmed a decoded 720 px photo and zero gallery players on 390 × 844 and 1440 × 900. Neither viewport had horizontal overflow. Mobile showed the full caption. Desktop left one grid column empty. Next improvement: give the portfolio-writing step a compact catalog of eligible photos and films, with provenance, before it decides which works to feature.

## Creator portfolio planning and visual references

- The existing appearance preview/rebuild pipeline now includes a bounded catalog of visitor-eligible photos and shared films before composing portfolio cards. Each catalog entry carries a verified, current Space source/chunk reference. Existing retrieval, media matching, owner overrides, validation and review remain in use.
- Creator appearance recommendations sample pixels from eligible Instagram posts, uploaded artwork and portfolio images. The sampler measures tonal range, color saturation, contrast and image proportions. Studio retains custom colors and can refresh generated colors on later rebuilds. The appearance schema records the previously sampled colors and the inspector explains how to supply Instagram visual references. No migration.
- Night Exposure originally produced one lightning photo and no film with two films available. After rebuilding it published three distinct NASA photographs and the Expedition 42 film. The published film card cited the film's source. At 390 × 844 and 1440 × 900 all three photos decoded, the 6.4-second player worked and the scroll area fit. Five source images yielded canvas #1B1E1C and halo #81A98F.
- Tested a separate unpublished creator draft with NASA Earth's Instagram. The public browser displayed 12 thumbnails, but a profile-link import returned only a cover/avatar and no usable posts. Three public post links yielded three readable portrait images and Studio recommended a visual theme, canvas #111D16 and accent #089E45. A profile URL alone remains dependent on which post images the site exposes to ingestion. Source ingestion now uses a declared Open Graph title when a page only supplies a hostname for its title.

## Owner controls for generated appearances

- The appearance schema, suggestions service and Studio inspector now support artwork reference selection, full theme selection, heading font, card corners, gallery layout, and separate rebuild protection for design and individual sections. Editing design or card content in the inspector enables its protection. Owners can remove or reorder cards and control section order independently of landing emphasis.
- AppearanceScreen retains protected section edits when applying a rebuild. The confirmation dialog reports the actual portfolio layout. Theme tokens and the public AuraIntro renderer apply the controls on the existing preview, save and publish paths. No migration.
- Verified in the local browser that Earth Color Study retained serif headings, square corners and a two-column gallery after saving, reloading and rebuilding. In Night Exposure, moving the film and removing a photograph survived applying a full rebuild. Reset that preview after checking it. No public portfolio was republished for this check.

- Appearance Studio public links now use the explicit Yullo route on shared hosts, including nested Space paths. On Yullo hosts unresolved public links render the Yullo unavailable screen. Local port 3000 was offline during the routing check.

## Published portfolio in visitor chat

The public chat adapter resolves portfolio requests through the public Space projection. Replies store ordered titles and captions in conversation history and replay media references through the transcript and stream validators. Chrome verified three decoded photographs, a 6.4-second film and correct identification of the second published work in a follow-up on Night Exposure. The follow-up description repeated the title. Frontend type-check passed. Local change only.

- Public chat follow-ups now resolve the last displayed portfolio keys from the authorized conversation against the current public Space. Updated the conversation adapter and public chat preparation. Replayed five turns in Chrome including reload. The comparison retained the Expedition 42 film title, and the shortlist correction survived reload (5/5, previously 4/5).

## Business artwork references

- Extended artwork-based theme sampling and the Studio reference selector beyond creator Spaces. Business Spaces retain the recommended category-specific preset. Local Olive & Ember menu artwork produced canvas #E8EBEA and accent #1E4433. TypeScript and Python compilation passed. Restaurant signup and end-to-end menu ingestion await a verified owner account.

- Created the private Olive & Ember restaurant Space through its signed-in owner account. Uploaded the sample PDF as Knowledge and its PNG as appearance artwork. Saved the sampled palette and menu hero. Verified private Studio at 390 and 1280 px and decoded menu artwork at 880 × 1040. YulloPrivateRoute allows authenticated first-time owners into their existing Space appearance editor before first publication.

- Knowledge now offers Use as opening image and Replace file for owned documents. Replacement transfers an explicit cover link only if the owner still uses that cover. PDFs render their first page through the existing appearance asset and revision-checked save services. Reviewed the private Olive & Ember cover in Chrome and read $20 from the displayed pixels.

- Fixed existing text-only portfolio items in AuraIntro.tsx and aura-intro.css to render compact entries with inline editing and image picking. AppearanceScreen.tsx selects the preview device from the Studio width until the owner chooses one. Verified the private Juniper preview in Chrome at widths 652 and 1280: four dish names and prices, rows 74 and 82 px high respectively. TypeScript passed. This check used the existing saved draft.

- First-generation category guidance now informs layout recommendation, passage retrieval and grounded content composition. The shared category module supplies restaurant, photography, research and real-estate defaults. First layout prioritizes the category section when it contains evidence. Other categories use their category, description and chosen sections for retrieval. Exercised the rebuild entry point offline with the style provider unavailable for these four categories and consultancy. Live model output and visual comparison across fresh Spaces remain unverified.

- Ran live first-open generation in four new private Spaces in Chrome at 390 and 1440 px. Confirmed one initialization request each. Restaurant generated four correctly priced menu highlights (37.8 s). Photography selected three captioned photos (20.4 s). NASA demo selected three matched Webb observation images and captions (23.4 s). Real estate sampled the uploaded house photo but generated zero listing sections from a ready source containing three sample listings (33.7 s). No horizontal overflow in the four rendered previews. No publication, media selection or regeneration. Preparing the fixtures exposed interrupted ingestion and unsupported AVIF uploads in an earlier batch. The reported runs used fresh Spaces after that setup.
  Screenshot review also found a visible editor TAG placeholder on photography cards, a duplicate Cosmic Cliffs image in the NASA hero and first highlight, and generic chat starters across categories. Reopening the saved first drafts for full-height captures issued zero initialization requests.
- Moved plain Space landing identities into PublicHeader, including the existing logo/resources control and a two-line description. PublicSpaceExperience, AuraExperience and AuraIntro share the placement decision; dedicated artwork and richer identity details retain their layouts. In private Juniper Studio, first dish top moved from 309 to 154 px at 390 px and from 436 to 153 px at 1280 px without regenerating.
- Large-menu browser check: Laurel Market Kitchen had a 48-entry source, one full-menu PNG, and four illustrative dish photos. Its first private draft automatically chose the menu PNG as hero, rendered at desktop and mobile widths, and produced zero dish rows. Extraction provider failures were logged before the source became ready. No manual media assignment or regeneration.
- Added View full menu to the landing page and Appearance preview. MenuReader discovers explicitly shared current PDFs/images with “menu” in their file names, sorts numbered menu images naturally, and supports a single menu cover. Public PDF pages reuse the original resource authorization and version checks; Studio uses owner page rendering. Verified a three-page 48-item menu at 390 and 1280 px in private Laurel Studio: pages 1→2→3→2, 150% zoom with horizontal pan space, and close. Public end-to-end publication was not exercised.
- Generalized the reader beyond menus. Appearance → Customize → Document and photo reader supports automatic shared PDFs/images and visible landing photos, or an owner-selected PDF / ordered photo sequence with custom button text. The save route validates choices against current shared sources and active assets in the same Space. Verified using the private Still Ridge Studio controls: “Landscape lookbook” opened Mountain Horizon followed by Forest Canopy, with no filename convention. Public publication and save/reload were not exercised in this check.
- The appearance model now receives a same-Space reader file catalog on initial generation and rebuild in automatic mode. The prompt describes paging and zoom, selection of one PDF or an ordered photo set, contextual labels and when to omit the reader. Responses validate supplied IDs and retain explicit owner settings. Live model probes with synthetic briefs selected the four-floor-plan PDF and three numbered coastal photographs in 01–03 order; both excluded the logo. Checked model output, not a new browser generation.

### Owner-only document reader

Appearance now lists the owner's current same-Space PDFs and images and loads their pages through the authenticated Knowledge endpoint. It can preview an original while indexing is pending or has failed. Public projection includes only shared files and filters private reader IDs and labels. Wellness City Plans verified the main-plan image and the two-page scan (forward/back and 150% zoom on desktop, page two and 150% on mobile) with visitor access off.

### Map preview, plot selection and draft follow-ups

The layout assistant receives the owner-authorized reader catalog and numbered area facts on initial generation and rebuild. It can select a plan and up to four plot fact IDs. The server uses the original fact values and falls back to a sample of the available rows. The owner preview opens documents from the header. Shared document links in the public drawer use the same reader and retain downloads. Appearance draft chat uses the authenticated onboarding ask endpoint with up to four prior visitor questions for context. No transcript is persisted.

Verified a private Wellness City Realty rebuild in Studio. The layout and four fact-backed plot cards survived reload. Checked the plan, licence page 2 at 150%, mobile cards, and four connected questions including arithmetic and unknown pricing. A fresh first opening after the change and live visitor flow remain unverified. Two extracted areas disagreed with the source image and unitless facts remain unitless on cards.

PublicSpaceExperience, PublicHeader and ConversationSidebar now reuse the Explore & chat drawer for owner Sources. Verified four private files, inline licence PDF and Escape returning to Sources. Visitor resources still use PublicResources.

ConversationSidebar and PublicResources share the expandable Sources control above Recent chats. useAuraChat retains up to 20 owner preview conversations in memory only. Browser verified expanding four files, New chat, and reopening the CP-12 question and answer in private Appearance. Public history was not exercised.

ReaderPage implements pointer pan at zoom and normalized rectangular selection for uploaded document pages. The owner and visitor region-question routes reauthorize source and revision, crop on the server and answer inside the reader. TypeScript and route imports checked. Coordinate crop checked on a two-color image with a simulated provider. Browser gestures and live provider response pending.

Reader selections now submit through the active chat in PublicSpaceExperience/useAuraChat. ReaderPage handles Enter and Ask in chat inside the sandboxed Appearance iframe. CollectionReader has a top-bar clockwise rotate control; normalized selection coordinates map back to the original page before the vision crop is rotated for reading. The public region endpoint accepts authorized conversation and turn IDs to save and replay a selection turn. Verified in the Wellness City Realty private mobile side browser: rotated page one, selected an orange region, saw the question and pending state in the main transcript, then the live answer “Light orange.” Public account transcript restoration was not browser-tested.

Selected-area chat messages now render a square page thumbnail through UserMessage and ReaderBook. Opening it starts the reader at the referenced page. Account transcript projection also separates the question from stored selection metadata for earlier turns. Verified TypeScript and legacy transcript conversion. The private preview had cleared its earlier turn, so the live attachment click was not verified.

Migsun Realty private Studio check: the first draft opened during ingestion and had no grounded cards. Appearance initialization now waits for active source processing and recovers untouched empty automated drafts. Whole-layout generation uses diversified source passages, compact evidence references, grounded fallback facts and eligible pricing table rows. The private Studio replay displayed the 39-page brochure reader, retail area and floors, three sourced price cards, charges and suite dimensions. The source data used for the check excluded bank details. Generic question suggestions and OCR typography still need attention.

Studio now highlights hidden reader files above the preview. AppearanceScreen uses CollectionReader's source selection and the existing version-checked PublicResourceToggle. Verified Migsun Studio identifies only its brochure and exposes its unchecked visitor-sharing control. TypeScript passed. Sharing was left unchanged.

The file visibility notice now explains the effect on the live Space and displays each hidden file's sharing checkbox directly. It disappears when no selected files are hidden. TypeScript passed. The Migsun brochure was already shared during browser verification, so the checkbox transition was not repeated.

### Instagram profile first open
Created the private MrBeast Creator Preview Space with the public Instagram profile URL as its sole source. Checked the first automatic Studio draft on desktop and mobile and verified it survived a reload without another initialization request. Did not choose media, rebuild or publish. The normal local API was stalled, so the browser used the temporary Studio on port 3017 with the same local data and Yullo routes.

The profile showed a public post and reel grid in Instagram. Yullo's importer extracted only 175 characters, registered zero media assets and confirmed zero structured facts after the primary extraction provider timed out. Automatic Appearance initialization took about 13 seconds after ingestion, and the first draft used one Instagram Profile card with the profile image and a generic caption. It used pale cyan, left unused space on desktop and showed no post grid or playable reels. The profile URL alone did not yield a first draft suitable for a creator portfolio.

### Instagram creator gallery
The URL scraper now reads the public profile embed and associates each eligible post with its caption, poster and permalink. Public reels can supply a playback URL. Link preview registration receives the scraped media before indexing. First-open creator composition uses the exact indexed posts, current asset eligibility and existing gallery sharing rules. Appearance schemas allow up to twelve portfolio items. Studio and the public renderer share the responsive cards and reel player, including Instagram's embedded player when direct playback fails.

Local browser check in the private MrBeast Creator Gallery draft: the importer found two photo posts and four reels. Its first Appearance showed all six, with three columns on desktop and two on mobile and no horizontal gallery overflow. All four reels advanced in Instagram's embedded player (19.4, 32.4, 50.2 and 7.2 seconds duration). All six images or posters loaded after reloading the saved draft. No media was selected and Appearance was opened once. During development the URL was reindexed before first open to verify the corrected asset-registration order. Instagram controls feed availability and CDN URL lifetime. Long-term poster refresh and testing other accounts are still unverified.

### Restaurant first-open layout
Initial Appearance can compose menu summaries, dining details and practical information directly from eligible indexed chunks without a generation call. An explicit restaurant category or corroborating menu, dining rating and qualified cost evidence activates the preset. The existing Studio and Aura designer edit the resulting draft. The preview uses the existing document reader for eligible files and derives chat starters from the displayed evidence. Direct Zomato ingestion and remote menu-image import are separate from this change.

Verified the composer with L-14-style listing evidence, including qualified cost, menu counts and an ambiguous non-restaurant input. Existing local PostgreSQL was offline, so the signed-in Studio run and live Aura editing remain unverified. Source changes continue to use the existing reader and section-refresh flows. Automatic refresh of generated summary cards has not been added.

Restored local PostgreSQL and tested a fresh private L-14 draft using text from the Zomato listing. First open rendered Menus, Dining at a glance and Good to know in browser Studio at 390 px and 1280 px without horizontal overflow. The run exposed a dish-summary boundary bug at multi-digit menu counts and an Aura command path-format mismatch. Corrected both. After retrying with explicit setting names, Aura applied `#E8F1E4` canvas and `#487756` halo and moved Dining at a glance above Menus. Saved in Studio and confirmed the palette and order after full reload on both preview sizes. The initial ingestion waited about 97 seconds including a primary extraction provider timeout. The private draft uses listing text and contains no menu page images.

Restaurant visual follow-up — AuraIntro.tsx and aura-intro.css now group dining photos and align editable details and menu covers. restaurant_appearance.py calls the eligible image matcher on first open and checks venue labels from the selected source. No endpoint or migration changes. Local private L-14 Studio was manually populated via the picker with three Zomato venue photos and three small menu thumbnails, and the stale dish summary was corrected. Checked both device modes and all six loaded after save/reload. TypeScript and Python syntax checks passed. Still pending direct listing import, readable menu pages, and fresh end-to-end verification of automatic matching. The running API needs a restart to load the Python change.

### URL-only restaurant preview
The shared Firecrawl adapter retries the hosted v2 scrape endpoint on v1 HTTP 410 only. restaurant_appearance.py reads up to two batches of 20 ordered passages, maps the venue gallery and exact labeled covers using current eligible assets, and composes visit details and source-linked actions. AuraIntro.tsx, aura-intro.css and PublicLinkPreview.tsx render the actions, compact covers and evidence-based questions. No manual image selection, rebuild or publication.
Local browser check on private L-14 Renaissance Lucknow (4c17fa53-a48e-44e1-9fa9-d7b8db957a7c) used an older empty draft returned by the wizard before draft selection was corrected. One URL yielded 36 passages, four venue photos and three covers, the full address, listing-day hours, phone, cost with qualifications, cuisine, rating, amenities and dish highlights. Verified seven loaded images at 390 and 1280 CSS px, no horizontal overflow, reload and Directions, Call, Menu and Booking destinations. Type-check and diff checks passed. Import to first draft took ~144s including extraction timeout. Full menu opens externally because the menu source exposed only one full-size page. No reservation or call placed. Automatic repair of arbitrary missing media and cross-listing reliability are still unverified.

### Draft and link visibility
SpaceDashboard.tsx moves link visibility below Appearance and checks for a pending Studio draft before enabling a private link. AppearanceScreen.tsx and AppearanceHeader.tsx distinguish publishing changes from hiding a link. app/yullo/api/public.py lets dining cards supply default questions. Local L-14 was already live with zero sections. Browser verified notice after reload, dashboard placement and seven image entries in both preview modes. Rollback-only service check matched four sections, 14 items and seven image references and checked hide (404) and restore. TypeScript passed. Owner publication and post-publication visual comparison pending. Existing section saves are separate requests and can partially succeed.

### Automatic private first design
POST /appearance/initialize in persistence/appearance.py saves a new draft Space’s first grounded sections using the normal validated save path in a savepoint. No previous publication or applied sections allowed. A 422 preserves the pending draft. AppearanceScreen.tsx refreshes content and identity, SpaceDashboard.tsx removes routine save instructions. Local rollback check replayed existing L-14 data through the save helper, private status, publish, hide and restore (4 sections, 14 items, 7 image references). TypeScript and diff checks passed. Fresh first-open browser generation and validation fallback remain unverified. No change to fact approvals or file visibility.

### Restaurant listing reader — local verification
Yullo sources/dining.py, preview.py, assets.py and resources.py import restaurant-scoped menu and gallery URLs in parallel with the overview. GET appearance and public Space projection expose current enabled media. POST /appearance/initialize can proceed after indexing a menu listing while extraction continues. AuraIntro, CollectionReader, PublicLinkPreview and aura-intro.css show grouped menus, photo strip and fitted phone dialogs.
Private Studio check: L-14 upgraded via import_missing_media, all 28 images loaded. Fresh Sky Bar URL showed 23 pages and 16 photos by 29s from adding link, desktop and mobile, reload, page navigation and 150% zoom checked. TypeScript passed. Pending public visitor verification and CDN expiry handling. Media are remote references, not mirrored files. Two additional provider requests per supported listing.

On mobile, AppearanceHeader renders the visibility action beside the URL and the sticky footer retains Save or Publish. The same availability rules apply on both viewport sizes.

The Space dashboard now places Make live or Make private beside the public link, using the existing publication checks.

Dashboard Make live now applies the stored appearance using existing validators in the publication transaction. Failed validations leave the Space private.

Dashboard visibility feedback appears beneath the link. It announces success and gives actionable validation errors, including when saved details are no longer shareable.

Zomato tab URLs now use the base listing for overview and media extraction and for generated menu and booking destinations. The original URL stays on the source record. Browser verification used the Sidewalk Cafe /info URL in Add Link. The first private preview showed cuisines, rating, phone, photos and a 29-page reader, with page two checked.

The rebuild checkbox now names the colors and layout it preserves. Helper text explains how to request a new look.

Older dining cards with a verified Zomato menu link now open that source when an in-app menu is unavailable. Imported page groups retain their in-app reader.

Older menu cards now open their available artwork in the zoomable Yullo reader. If a card has no artwork or imported pages, it can still link to the source menu.

First-preview composition and artwork selection
- The backend Appearance engine, prompts, evidence, image catalog, persistence and product-specific layouts live under `app/orchestra/ai/appearance_preview/`. Restaurant and payment-card defaults live in `layouts/`.
- Initial recommendations receive an inventory of authoritative subjects and labels. Matching a single card with documented terms provides defaults for rewards, fees and eligibility. Issuer overviews and mixed products use the generic planner. Grounding and section validation remain in the existing content-generation path.
- A separate bounded visual selection call inspects thumbnails of eligible uploaded artwork and rendered pages from currently shared sources. The layout planner receives the chosen asset ID and page. The reader supports a featured placement and an opening page. Existing saved reader selections and manually chosen heroes take priority. No schema migration.
- Isolated first-open verification with the 50-page SBI cashback PDF selected the single-card layout and saved page 1 as the featured reader without manual selection, even with zero extracted figures. Generated sections included card features and the company location. A subsequent adjustment fills missing section types from eligible product facts without repeating cited facts. This final adjustment was compile-checked only. Frontend production build passed. Production rendering remains unverified.
- Studio Rebuild now uses the same card evidence and opening-artwork selector as initialization, using the existing shared PDF. Existing hero/reader selections and design locks are respected. The Studio route and call path were checked locally, with no deployment.
- Production SBI Studio showed a text button for the existing terms reader. Rebuild now considers the same shared document for cover placement when a single-document draft has no explicit placement preference. The change is local and compile-checked.

Swiggy Dineout first preview (local verification)
- The source importer reads the venue-specific record from the existing rendered listing. It keeps ordered menu pages and venue photos and indexes labelled dining details through the existing fact and review flow. The restaurant layout and public menu action use this evidence. No database migration or new endpoint.
- Fresh private Tickled Pink Space, desktop and mobile Studio: dining details, visit information, highlights and six venue photos. The reader advanced from page one to two and zoomed to 150%. All 32 page images and six photos returned decodable image headers. Separate isolated ingestion produced 39 passages, seven facts and zero offerings.
- The final venue-only gallery filter was added after the browser check. Production deployment and a fresh production smoke test remain pending. Existing drafts were not rewritten.
- Full-menu buttons now use the compact reader cover, showing only the first imported page, with the page count in the accessible button name in Studio and on the visitor page. Existing drafts use it on reload.
- Dining menus now render as individual cover cards with source labels and page counts. The header can use a venue-declared Swiggy restaurant logo when there is one shared listing and no owner avatar. Tickled Pink has one 32-page group and no declared restaurant logo in its saved listing.
- Dining ratings link to the same source version’s provider listing. Swiggy imports capture the venue-matched booking action without a stale date. Older imports link to the venue overview for booking options.
- Verified restaurant listing addresses and explicit reservation actions now also feed the dashboard entity service during link indexing. The existing local Tickled Pink source was repaired using its saved listing; both records verified in its Space as private. No production backfill.
- Standard Space Appearance now uses the same public location projection as subspaces. A published location keeps the identity details visible, and the dining booking fallback skips a matching managed link. Independently published source content remains separate from form visibility.
- Appearance prioritizes managed bookings and locations independently over source-derived dining cards. Owner records take precedence over imported records of the same kind before public visibility filtering. Verified Tickled Pink’s local visitor response omits both private details and retains its menu, rating and phone.

- First Appearance now reuses Aura’s grounded category suggestion when the owner category is blank and the existing layout checks cannot classify the Space. It can retry the dining layout with the inferred category and falls back after 15 seconds. The suggestion does not update Identity. Compile and diff checks passed. Live replay pending.
- Blank-category Appearance fallback now uses a category-only prompt, up to 1,000 characters of cleaned indexed text per eligible source, and no source URLs. A matching source quote is required. Live Bikanervala check verified the no-link input and returned restaurant on replay. An earlier run returned no accepted category. Full first-preview replay remains pending.
- Repeated live classification on the same Bikanervala excerpt. The model chose restaurant in 5/5 attempts, but outer quotation marks made the first round validate only 2/5. After normalizing matching outer quotes, validation passed 5/5 in 0.93–2.60 seconds. No Appearance draft changed.
- Added visible, reduced-motion-aware source and Appearance progress states. EazyDiner layouts now use the same venue’s indexed price, cuisines, hours, menu link and verified photo paths. Local unsaved Lulu Mall composition selected five photos; two sampled URLs served JPEGs. Existing live pages require an explicit rebuild and publication to switch layouts.

Restaurant photo ranking and first preview (local)
- Source parsing and venue matching remain under app/yullo/services/sources/ (dining.py, restaurant.py and providers/). preview.py prepares a gallery alongside indexing and stores the inventory and selection in the same source revision. No new endpoints or migrations.
- app/orchestra/ai/appearance_preview/renderengine/visual_selection.py filters downloads, dimensions and near-duplicates, numbers up to 16 tiles and requests classification and ordering in one vision call. The persisted map resolves one-based tile numbers to original URL fingerprints, scoped to the current source and version. Unavailable vision falls back to validated images. renderengine/dining.py owns the restaurant brief and shared Studio/visitor projection. persistence.py, layouts/restaurant.py and app/yullo/api/public.py use this path. Menu ordering remains separate.
- AuraIntro.tsx, aura-intro.css, CollectionReader.tsx and services/aura/types.ts present a cover grid and a paged gallery. Failed thumbnails drop out. The title follows the current page.
- New private local Bikanervala Lulu Mall Lucknow draft a7450286-c47b-4d46-bb87-01cb93772f2b, only the EazyDiner listing, blank category. Import cleared the dashboard after about 153 s. First Studio view showed five decoded food photos within five seconds of opening. Verified all five source filenames on desktop/mobile and originals 4 and 5 in the reader, with no rebuild or manual design changes. After moving the render code, verified saved mapping, reversed source order, cache reuse and the reader title on the saved draft. Python compilation, focused lint, TypeScript and diff checks passed. The final earlier inventory write was not retried on a second fresh import. Swiggy, Zomato and production are pending for this selector.

Shared restaurant import and first preview (implemented locally)
- app/orchestra/ai/ingestion/scraper/service.py retains HTML in memory for the current scrape when indexing uses Markdown. app/yullo/services/sources/restaurant.py reads matching venue schema, embedded page data and public assets. dining.py and preview.py merge optional sources/providers/ refinements with the common record. Existing indexing, facts, editable entities and gallery ranking remain in place. No endpoint or schema changes.
- appearance_preview/{generate_appearance_suggestions.py,layouts/restaurant.py,renderengine/dining.py,persistence.py} and UI AuraIntro.tsx and services/aura/types.ts support scanned menus, separate links, booking evidence and conditional offers. Owner-managed records have priority. Private address and booking previews stay in Studio. Generic sites use venue evidence or a short photo shortlist when vision is unavailable.
- Private local Dishoom Covent Garden a13a8531-4173-432e-adc1-4d6bc1513f11, blank category. Source ready in about 175 seconds, first Studio view in under 5 seconds. Desktop and mobile showed the website menus, booking, cuisine, phone and hours. The original fallback included historical images and omitted the private address. After fixes the saved draft showed three decoded photos and both private details on reload without a rebuild. The importer briefly showed Unavailable while processing.
- Saved HTML replays recovered 2 distinct menu pages and 5 photos for Lulu Mall (conflicting offer marked for confirmation), 7 pages and no verified branch photos for Connaught Place, and 32 pages and 6 photos for Tickled Pink. Focused checks passed (35 backend, 45 frontend, TypeScript, targeted Ruff and diff check). Pending fresh Zomato and production checks. Existing drafts were not backfilled. Refresh the source and rebuild for newly extracted fields. Content hidden behind interactions may still yield only a link.
- Fresh private local Swiggy check, Tickled Pink Gomti Nagar 5fba1956-de49-4900-a1de-f9b80571be54. One URL, blank category, no rebuild or manual edits. At ~390 seconds, 39 passages were indexed but both model extraction statuses failed, with zero saved facts. Progress stopped at 3 of 5 completed batches. Recorded a 60s timeout, two 6,000-token responses and two provider request errors on the final batch attempted. Earlier batch results were not persisted. Studio opened in under one second. Verified six mapped photos (local fallback), price, rating attribution, cuisine, popular dishes, phone and private booking and location on mobile and desktop. All 32 menu pages loaded on mobile, with forward/back navigation and 200% zoom. Missing pre-booking offers, closing time and several amenities. Pending extraction recovery and offer coverage. No application or endpoint changes during this check.

### Restaurant import recovery and first preview
- Local changes in knowledge/extraction/{common,source_extraction}.py, ingestion/orchestration.py and sources/preview.py bound provider waits, preserve completed batches and keep earlier same-revision results on partial retries. SourceUnderstandingCard and AuraKnowledgeScreen report incomplete work. Restaurant imports index the full page and skip link directories in model requests.
- sources/{dining,restaurant,providers/swiggy}.py, appearance_preview/{layouts/restaurant,renderengine/dining}.py, AuraIntro and Aura types carry opening hours and booking terms into the preview. A single recognized color in the Space name can seed the first palette when the owner has no color set. No endpoint or migration changes.
- Fresh private local Tickled Pink Lucknow ffecaf19-77da-4612-9b30-050766667bba. Single Swiggy link, no customization or rebuild. About 70s to ready versus 390s previously. 39 passages indexed, 7 sent in one batch. Both extractions finished. Studio opened in ~0.8s. Checked mobile and desktop, six photos, pink background, three conditional booking offers, noon to midnight daily, booking and location. Checked 32 menu pages, navigation, 200% zoom and reload. No publication.
- Subsequent grouping of booking fees with offer terms verified separately against the saved HTML. With model failure, 11 grounded fields survived. Simulated middle-batch failure kept first and last batches with page references. Total failure without evidence reported failed. 43 Python tests, 45 UI tests, TypeScript and focused Ruff passed. Replayed EazyDiner and Dishoom snapshots. Pending production testing, database retry under a real provider outage and timing across more venues. Existing drafts were not backfilled.
- Sidewalk Cafe Hazratganj local private draft 92bde4ea-7c85-4ba6-b882-e5756c8eea98, Zomato /info, no category or layout edits. First attempt unavailable after ~80s, no snapshot or extraction. Mobile and desktop showed two generic prompts. Separate fetch diagnostic reproduced a 15s direct read timeout but returned 15 food and 14 beverage pages and 16 photos through fallback. The original fallback error was not recorded.
- Same-source Re-extract took ~130s, including a 60s model timeout. 27 searchable passages, 3 completed batches, 29 candidates all rejected. Studio automatically displayed 15 loaded photos, correct dining rating, cuisines, call and booking links on both layouts. The saved menu groups were empty. On mobile each cover opened one 108×108 image with Next disabled, despite the correct page labels. Price, address, hours and promotions missing. Pending reliable independent media recovery, grounded fact validation on Markdown, and first-run completeness checks. Test only, no publication, application or endpoint changes.

### Sidewalk Cafe first-import verification (local)
- Added optional rendered markup and text fallback in ingestion/scraper/{base,service,firecrawl}.py. Updated sources/{preview,dining,restaurant,providers/zomato}.py and appearance_preview/layouts/restaurant.py to keep venue and value together for citations, recover missing gallery and menu data independently, check branch and menu counts, and distinguish conditional payment offers from booking offers. Existing evidence and review checks still apply.
- knowledge/extraction/{facts/extractor,source_extraction}.py now count rejection reasons. The previous 29 rejections had no breakdown. Replaying the old Markdown gave 30 rejected suggestions (26 missing the subject in the evidence, 3 unmatched excerpts, 1 missing field/non-answer). SourceUnderstandingCard, AuraKnowledgeScreen, AuraIntro and services/aura/types now handle incomplete menus, rejected results or conditional offers. No endpoint changes or migrations.
- Final fresh private local draft a151f63e-fc68-4070-aaa9-719b6f3d38c9, one /info URL, blank category, no manual retry, rebuild or edits. Ready after ~135s including a 60s model timeout. Both fallback batches completed. Of 34 suggestions, 7 duplicates and 8 unsupported entries were dropped. 19 records saved (15 automatically accepted and 4 pending review). Some records overlap on price, rating and offers. First preview visible within 8s of opening Studio on mobile. Desktop and mobile showed 15 of 16 photos, hours, price, rating, three conditional offers and private address and booking. Verified 29 distinct images (15 food and 14 beverages, minimum width 1000px), previous page, 200% zoom and reload.
- Verified simulated first menu timeout with saved responses (two menu requests, one photo request). Replayed Tickled Pink, Dishoom and both Bikanervala listings. Connaught Place still has no verified branch photos. 60 backend and 45 UI tests and TypeScript passed. Existing lint findings remain. Pending semantic overlap cleanup, model latency and production verification. No publication or deployment.

### Creator portfolios and bio bookings
Implemented locally. Yullo sources/providers/socials/profile.py and sources/preview.py collect explicit booking URLs into existing private Booking actions and preserve linked project titles for indexing. The shared Instagram embed scraper also passes through available public bio fields. Appearance catalog.py, layouts/creator.py, renderengine/creator.py, persistence.py and generate_appearance_suggestions.py use active indexed media, with Instagram posts first and personal-site work as the automatic fallback. Public API and Studio share purpose and identity defaults. IdentityBlock shows private actions only in Studio. Owner-managed booking choices take precedence.

Verified with a fresh private Mark Bowley Portfolio draft in localhost Chromium, no design edits or rebuild. Initial desktop (1440) and mobile (390) loaded five images and the correct Cal.com link. No horizontal overflow. 57 backend and 45 UI checks passed, TypeScript passed. Rechecked saved source gallery after combining media reads. Still pending live social profile and visitor publication checks. No production changes.

Creator rebuild follow-up (local). generate_appearance_suggestions.py now reuses the imported gallery on forced rebuilds while respecting protected sections and owner ordering. PublicSpaceExperience.tsx uses the compact header when there is no booking action, location or custom artwork. Checked Zuck's saved content and an unsaved rebuild (six portfolio items each), Chromium visitor view at 390 and 1418 px (six loaded, no overflow), 23 backend and 46 UI tests plus type-check. No saved changes to that Space. The exact event that produced the earlier text-only Studio view was not captured.

### Public portfolio photo questions
Added PhotoQuestion, composer picker, source and portfolio actions, selected thumbnail and responsive scroll handling in Yullo public chat. useAuraChat reuses reader selections. POST /public/spaces/{space_id}/aura/photos/{key}/region-question (app/yullo/api/public.py) resolves public keys server-side and shares session, retry and vision logic with reader questions (sources/visual.py). Only eligible HTTPS images and video posters are supported. No change to published Space settings.
Verified local Zuck guest chat in Chromium via direct popup and typed stairs question, six choices, fifth photo answered, selection restored after reload, green apron follow-up. Checked responsive gallery scroll position at 1150 and 390. 29 backend tests with temporary PostgreSQL, 12 frontend tests and type-check passed. Source cards and poster-only selections still need independent browser coverage.

Portfolio chat alignment — AuraMessage.tsx and PhotoQuestion.tsx use 4:5 thumbnails and keep the full image in the dialog. Chromium verified six equally sized tiles at 1418 and 390 px, 8 px button insets, and popup opening at both widths. Separate video player alignment not independently checked.

Header sharing — PublicHeader opens a dialog with a selectable public URL, clipboard action and native share where available. PublicLinkPreview uses live hierarchy paths and PublicYulloLink excludes query strings and fragments. Chromium guest page and separately mounted mobile preview both passed /zuck to simulated clipboard and native share. Private preview offered no link. Type-check and 46 existing UI tests passed. No external share performed.

Studio chat completed locally. useAuraChat, PublicLinkPreview and aura/types now use the owner-only POST /api/v1/yullo/spaces/{space_id}/appearance/ask in appearance.py. conversations/preview.py shares non-persistent Aura execution with yullo_onboarding.py while retaining the draft route guard. Two local Zuck questions produced distinct answers and an unrelated owner received 404. Mounted Chromium preview verified follow-up history with simulated responses. Type-check, 49 UI and 43 backend checks passed. Authenticated browser end-to-end and production remain unverified.

Compact profile header fixed locally. PublicSpaceExperience.tsx and PublicHeader.tsx keep the profile description visible during chat. Mounted Chromium Studio previews retained follower, following and post counts before and after a simulated reply on mobile and desktop without horizontal overflow. Production unverified.

Social sharing completed locally. PublicHeader uses ShareSpace with Font Awesome brand icons (ui package and lockfile), seven destinations, Instagram copy instructions, native share and PNG via the existing public QR route. PublicSpaceExperience strips Instagram promotional suffixes for display. Chromium mobile and desktop Studio checks intercepted destinations, verified the clean link, private state, profile counts and PNG downloads. Type-check and 46 tests passed. External posting and physical scans untested.

Public gallery and photo answers completed locally. images.py and public.py return verified Instagram destinations for visible matching post covers. GalleryViewer, GalleryFilm, AuraIntro, AuraMessage and aura/types support full-screen viewing and separate photo questions. Both reels advanced in Chromium at 390 and 1418 px. Confirmed full-size photo, Escape, Ask Aura and player cleanup. Public photo region-question now supplies the published profile and selected caption to sources/visual.py. Two direct model checks recognized the profile and family theme while withholding an unsupported spouse identification. Type-check, 46 UI and 43 backend tests passed. Hosted behavior and standalone video playback remain unchecked.
