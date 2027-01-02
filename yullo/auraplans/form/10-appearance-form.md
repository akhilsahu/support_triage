# Yullo Appearance Studio Implementation Plan

> **For agentic workers:** Implement this plan task-by-task. Keep every feature implementation inside Yullo-owned directories except unavoidable route registration and Alembic migrations. Update the completion record after each task.

**Goal:** Build a responsive Appearance Studio where a Space owner shapes the real public Yullo Link through curated controls, assets, and validated Aura suggestions.

**Architecture:** `yullo_spaces.appearance_config` is the single published presentation configuration. The editor keeps an unsaved client draft and history; manual controls and Aura commands modify the same validated object. Editor preview and public page render the existing public Yullo component tree through one presentation resolver.

**Tech Stack:** FastAPI, Pydantic, SQLAlchemy, PostgreSQL JSON, React 18, TypeScript, TanStack Query, React Hook Form, Zod, Radix primitives, Motion for React, React Dropzone, Lucide.

**Spec:** The approved contract is embedded below so this plan works without chat history.

## Products style — 2027-01-02

- [x] Added opt-in Products in Appearance2 via `ChatStylePicker`, `AppearanceInspector`, `appearance2.css`, presentation schema, preview samples and `PublicLinkPreview`. Manage products opens Content. Existing custom sections and manual ordering remain available.
- [x] `ProductCatalog.tsx` and `product-catalog.css` render all listed products, category filters, search above five items, swipeable photo galleries, reduced-motion support and the shared immersive viewer. Integrated with `SubspaceLanding`, `AuraIntro`, public chat components and Aura types.
- [x] `app/yullo/schemas/appearance.py`, `services/entities/presentation.py`, `app/orchestra/ai/appearance_preview/persistence.py` and `app/yullo/api/public.py` share a disclosure-filtered catalog for owner appearance and public Space/path reads. Public product image access requires a live branch and visible storefront.
- [x] Private local mobile and desktop preview, five products, Jewellery filter, photo navigation and opening the selected second photo checked. UI build, Python compilation and diff checks passed. Focused ESLint reported three existing refresh warnings. No new Ruff findings.
- [ ] Verify search with six or more products and live asset access in an isolated environment. See `06-offering-forms.md` for draft details.

## Global constraints

- Aura v1 is isolated to the selected Space. No cross-Space context, assets, or configuration.
- Feature backend code belongs under `app/yullo/`; frontend code belongs under `ui/src/yullo/`.
- Allowed shared edits are route registration, model discovery when required, and `alembic/versions/` migrations.
- Reuse the existing public Yullo renderer. Do not create a fake preview renderer.
- `appearance_config` is canonical; do not duplicate it in `yullo_configs.settings`.
- Manual controls and Aura update the same `draftPresentationConfig`.
- Aura returns allowlisted semantic configuration only—never HTML, JSX, CSS, JavaScript, coordinates, or arbitrary styles.
- Changes preview instantly but publish only after **Save appearance** succeeds.
- Aura never silently replaces owner-authored appearance.
- Preserve unrelated uncommitted work. Do not modify Support247 UI or flows.
- Use semantic Yullo tokens; do not hardcode editor colors in components.
- Do not add MUI, Ant Design, Chakra, or another broad UI library.

---

## Product and responsive contract

### Visual direction

The editor is a quiet creative workspace with an intelligent assistant and living preview. It must not resemble a SaaS settings dashboard, Webflow, Shopify, Wix, or a grid of configuration cards.

```text
Live preview first
Visual choices second
Aura assistance third
Technical configuration invisible
```

Use typography, spacing, subtle dividers, and restrained surfaces. Avoid cards around every section, excessive pills, strong gradients, glass effects, thick shadows, and decorative icons beside every label.

### Responsive layout

#### Desktop: width >=1200px

```css
.appearance-shell {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(360px, .9fr);
  min-height: calc(100dvh - var(--app-header-height));
}

.appearance-inspector {
  width: clamp(360px, 30vw, 430px);
}
```

- Left: 65–70% live preview canvas.
- Right: 30–35% creative inspector.
- Inspector is sticky below the Yullo header and scrolls independently.
- Preview may scroll independently; do not create more desktop scroll regions.

#### Tablet: 900–1199px

```css
.appearance-shell {
  grid-template-columns: minmax(0, 1.5fr) minmax(340px, 1fr);
}
```

- Preview remains primary at roughly 60%.
- Inspector narrows without shrinking controls below usable width.
- Preset tiles use two columns when space allows, otherwise one.
- Collapse secondary metadata before reducing touch targets.

#### Compact/mobile: width <=899px

- Stop using the split layout completely.
- Show explicit **Preview** and **Customize** modes.
- Keep both subtrees mounted so draft, chat, scroll, and upload state survive switching.
- Make the inactive subtree inert and hidden from pointer, keyboard, and assistive-technology interaction.
- Preview renders the real mobile public layout at full available width; never scale desktop HTML down.
- Customize contains Theme, Landing emphasis, Accent, Background, Assets, and Aura designer in one natural document flow.
- Remove sticky desktop inspector and nested content scrollers.
- Use `100dvh` and `env(safe-area-inset-bottom)`.

#### Responsive primitives

- Interactive controls: minimum 48px touch height; inputs remain at least 52px.
- Use `clamp()` for page padding, headings, gaps, and preview margins.
- Asset thumbnails wrap without horizontal page overflow.
- A 390px simulated mobile viewport is only used inside a sufficiently wide desktop canvas.
- Verify 360, 768, 899, 900, 1024, 1199, 1200, and 1440px widths.

### Editor composition

```text
Appearance                    Undo  Redo  Reset  Save appearance
-----------------------------------------------------------------
Live public preview                       Appearance inspector
                                           Theme
                                           Landing emphasis
                                           Accent
                                           Background
                                           Assets
                                           -------------------
                                           Aura designer
```

The preview frame uses an 18–22px radius, a subtle 1px border, and restrained shadow. Do not add fake browser chrome.

### Public experience invariant

```text
ConversationViewport
  PublicIntro
  Messages
  GenerativeUI
Composer
```

Sending a message must not replace the intro. It remains mounted and naturally scrolls upward as messages appear; the composer docks at the bottom.

### Motion

- Use `motion/react`.
- Easing `[0.22, 1, 0.36, 1]`.
- Fast 140–160ms; normal 180–220ms; structural 260–340ms.
- Theme changes crossfade semantic properties without remounting the public experience.
- Section reorder uses restrained layout animation around 280ms.
- Aura changes may receive a faint 500–800ms accent outline/wash.
- No bounce, shake, shimmer, perpetual pulse, or visible glow.
- Reduced motion removes translation, scale, sequencing, and travelling effects.

---

## Canonical presentation contract

```ts
interface SpacePresentationConfigV1 {
  schemaVersion: 1;
  themePreset: string;
  landingEmphasis: 'balanced' | 'visual' | 'services' | 'local' | 'minimal';
  accent: 'yullo' | 'blue' | 'cyan' | 'violet' | 'coral' | 'forest' | 'neutral';
  backgroundTreatment: 'soft' | 'light' | 'dark' | 'image';
  hero: {
    assetId?: string;
    layout: 'centered' | 'image_left' | 'image_right' | 'image_background';
  };
  sections: Array<{
    type: 'identity' | 'services' | 'portfolio' | 'products' | 'location' | 'featured' | 'prompt_starters';
    variant?: string;
    visible: boolean;
  }>;
  visualDensity: 'minimal' | 'balanced' | 'expressive';
  networkIntensity: 'none' | 'very_low' | 'low';
  presentationSource: 'default' | 'aura' | 'owner';
}
```

Backend Pydantic and frontend Zod contracts must match. Reject unknown keys and enum values. Version conversion is deterministic; never enable permissive extras.

### Draft and history

```text
publishedPresentationConfig
draftPresentationConfig
historyPast[]
historyFuture[]
```

- One manual action creates one history entry.
- One Aura command creates one history transaction even when several fields change.
- Undo/redo are local until Save.
- Reset offers published configuration and, when available, Aura recommendation.
- Saving owner changes sets `presentationSource = owner`.

### Purpose-specific registries

- Business: Clean, Professional, Technical, Warm.
- Creator: Editorial, Visual, Bold, Warm.
- Person: Minimal, Personal, Editorial, Professional.
- Organization: Community, Trustworthy, Editorial, Bold.

Hide irrelevant landing-emphasis values. Disable unsupported renderer options with a reason rather than silently falling back.

---

## File and directory ownership

### Backend

```text
app/yullo/
  api/
    appearance.py                 # thin authenticated routes
  schemas/
    appearance.py                 # strict config/request/response contracts
  services/
    persistence/
      appearance.py               # authorization, revision and canonical writes
    appearance_assistant.py       # recommendation and command translation
  config/
    appearance.py                 # provider/model/limits and preset settings
```

Optional durable asset model, only if the storage audit finds no suitable record:

```text
app/yullo/models/
  appearance_asset.py
alembic/versions/<revision>_add_yullo_appearance_assets.py
```

Do not create `services/forms/`, another persistence package, or unrestricted JSON patch services.

### Frontend

```text
ui/src/yullo/
  api/
    appearance.ts
  screens/
    appearance/
      AppearanceScreen.tsx
      components/
        AppearanceHeader.tsx
        AppearanceCanvas.tsx
        PublicLinkPreview.tsx
        DeviceSwitcher.tsx
        MobileModeSwitcher.tsx
        inspector/
          AppearanceInspector.tsx
          ThemePresetPicker.tsx
          LandingEmphasisPicker.tsx
          AccentPicker.tsx
          BackgroundPicker.tsx
          AssetManager.tsx
        aura/
          AppearanceAuraDesigner.tsx
          AuraAppearanceMessage.tsx
          AuraSuggestionChips.tsx
      hooks/
        useAppearanceDraft.ts
        useAppearanceHistory.ts
        useAppearanceAura.ts
      presentation/
        schema.ts
        presets.ts
        themeTokens.ts
        presentationResolver.ts
```

Extend rather than duplicate:

```text
ui/src/yullo/screens/public/PublicYulloLink.tsx
ui/src/yullo/screens/public/components/*
ui/src/yullo/screens/SpaceDashboard.tsx
```

Unavoidable shared wiring:

```text
ui/src/App.tsx                 # lazy Yullo route only
app/api/v1 router registration # include Yullo router only if required
```

Tests:

```text
tests/unit/yullo/appearance/
tests/api/yullo/test_appearance_api.py
ui/src/yullo/screens/appearance/__tests__/
```

---

## API contract

Base: `/api/v1/yullo/spaces/{space_id}/appearance`

### `GET /appearance`

Returns Space purpose/identity summary, `publishedConfig`, `effectiveConfig`, existing Aura recommendation, eligible assets, and revision.

### `PATCH /appearance`

Accept a complete validated config and `expectedRevision`. The server authenticates the owner, enforces `product=yullo`, locks the Space, rejects stale revisions, validates same-Space assets, writes `appearance_config`, calls `finalize_space_mutation`, commits atomically, and returns canonical config plus new revision.

### `POST /appearance/recommendation`

Returns a complete candidate from allowed Space identity, category, reviewed capabilities, and eligible assets. It never saves or overwrites owner configuration.

### `POST /appearance/command`

Accepts current draft and one owner instruction. Returns a validated candidate plus a short explanation and changed field paths. The browser decides whether to apply it.

### Assets

Reuse blob infrastructure. If durable records are missing, add Yullo-specific `/appearance/assets` upload/list/update/archive endpoints. Validate MIME, byte size, image dimensions, ownership, and same-Space references. Upload is independent of appearance Save; assigning a role is part of the draft.

### Public response

Return only published, policy-projected presentation config and public asset URLs. Never return storage keys, owner data, private metadata, or draft config.

---

## Implementation tasks

### Task 1: Canonical schemas and preset registry

**Files:**
- Create: `app/yullo/schemas/appearance.py`
- Create: `app/yullo/config/appearance.py`
- Create: `ui/src/yullo/screens/appearance/presentation/schema.ts`
- Create: `ui/src/yullo/screens/appearance/presentation/presets.ts`
- Test: `tests/unit/yullo/appearance/test_schema.py`

**Produces:** Strict contracts, purpose-specific presets, safe defaults, and deterministic legacy normalization.

- [ ] Write tests for valid config, unknown fields, invalid enums, duplicate sections, required identity section, and legacy/default normalization.
- [ ] Confirm tests fail before implementation.
- [ ] Implement matching Pydantic and Zod schemas with version 1.
- [ ] Add typed preset and landing-emphasis registries by purpose.
- [ ] Run focused schema and TypeScript checks.

### Task 2: Owner persistence and API

**Files:**
- Create: `app/orchestra/ai/appearance_preview/persistence.py`
- Create: `app/yullo/api/appearance.py`
- Modify: existing Yullo router registration additively
- Test: `tests/api/yullo/test_appearance_api.py`

**Produces:** `get_appearance` and `update_appearance` with owner, Space, product, asset, and revision enforcement.

- [ ] Write API tests for owner read/write, foreign owner denial, non-Yullo denial, stale revision, invalid config, and save/reload equality.
- [ ] Resolve safe defaults without writing during GET.
- [ ] Implement complete-config PATCH; do not expose unrestricted JSON patching.
- [ ] Advance context/publication version through the canonical finalizer.
- [ ] Register route and run focused tests.

### Task 3: Public projection and shared renderer input

**Files:**
- Modify: `app/yullo/api/public.py`
- Modify: `ui/src/yullo/services/aura/types.ts`
- Create: `ui/src/yullo/screens/appearance/presentation/presentationResolver.ts`
- Create: `ui/src/yullo/screens/appearance/presentation/themeTokens.ts`
- Modify: existing public components only where presentation input is needed

**Produces:** One policy-projected DTO and resolver shared by live and preview rendering.

- [ ] Replace placeholder public identity values with policy-projected canonical values.
- [ ] Include only published config and public asset URLs.
- [ ] Resolve config to semantic variables and renderer variants.
- [ ] Keep public intro mounted through the chat transition.
- [ ] Confirm the default config preserves current public behavior.

### Task 4: Responsive Appearance shell

**Files:**
- Create: `ui/src/yullo/screens/appearance/AppearanceScreen.tsx`
- Create shell components listed above
- Modify: `ui/src/yullo/screens/SpaceDashboard.tsx`
- Modify: `ui/src/App.tsx` for lazy Yullo route only

**Produces:** Desktop/tablet split and mobile Preview/Customize modes using the real public renderer.

- [ ] Add authenticated `/yullo/spaces/:spaceId/appearance` route and enable the Appearance row.
- [ ] Implement exact >=1200, 900–1199, and <=899 layouts.
- [ ] Keep both mobile subtrees mounted and make the inactive one inert.
- [ ] Render real responsive public markup, not a scaled screenshot or duplicate preview.
- [ ] Add `100dvh`, safe-area behavior, clamp spacing, and overflow protection.
- [ ] Verify no mobile horizontal overflow or nested scrolling.

### Task 5: Draft, controls and history

**Files:**
- Create: `ui/src/yullo/api/appearance.ts`
- Create: `useAppearanceDraft.ts` and `useAppearanceHistory.ts`
- Create: inspector components listed above

**Produces:** Instant preview, dirty state, undo/redo, reset, save, and purpose-filtered controls.

- [ ] Fetch with owner+Space query keys.
- [ ] Initialize published/draft state without overwriting a dirty draft on refetch.
- [ ] Implement visual preset tiles, emphasis, accents, backgrounds, section visibility/order, density, and network intensity.
- [ ] Make one control action one history transaction.
- [ ] Implement Reset to published and Aura recommendation when present.
- [ ] Implement Save appearance → Saving… → Saved while keeping the page open.
- [ ] Add keyboard, focus, selected-state, ARIA, and reduced-motion behavior.

### Task 6: Appearance assets

**Files:**
- Reuse existing storage modules.
- Create a Yullo asset model/service only if no durable record fits.
- Create: `AssetManager.tsx`

**Produces:** Upload progress, thumbnails, alt text, safe records, and role assignment without requiring appearance Save.

- [ ] Audit blob and metadata contracts before adding a table.
- [ ] Validate image type, size, dimensions, and decode success server-side.
- [ ] Store durable IDs in config; never local URLs or storage secrets.
- [ ] Add image, update alt text, assign hero/featured/background role, and archive.
- [ ] Ensure thumbnails wrap and remain keyboard operable.

### Task 7: Aura recommendation and designer

**Files:**
- Create: `app/yullo/services/appearance_assistant.py`
- Extend: `app/yullo/api/appearance.py`
- Create: `useAppearanceAura.ts` and Aura components listed above

**Produces:** Safe recommendations and commands returning validated candidates without automatic persistence.

- [ ] Configure provider/model/timeout/context limits in Yullo config and use `get_async_openai_clients`.
- [ ] Ground input in the current Space's identity, category, reviewed eligible entities, and assets only.
- [ ] Require structured output and validate through the canonical schema.
- [ ] Merge against current draft server-side so unrelated settings remain unchanged.
- [ ] Return changed paths and one short explanation.
- [ ] Apply an accepted Aura result as one history transaction with temporary feedback.
- [ ] Preserve current draft and show a calm error if providers fail.

### Task 8: Responsive, accessibility and integration verification

**Files:**
- Test: `ui/src/yullo/screens/appearance/__tests__/`
- Update: this completion record

- [ ] Verify 360, 768, 899, 900, 1024, 1199, 1200, and 1440px.
- [ ] Verify mode switching preserves draft, upload, preview chat, and scroll state.
- [ ] Verify real mobile layout, touch targets, safe areas, no overflow, and no nested mobile scrollers.
- [ ] Verify app light/dark themes do not leak into preview presentation.
- [ ] Verify keyboard operation, focus, announcements, contrast, and reduced motion.
- [ ] Verify Save → reload → public Link renders identical normalized presentation.
- [ ] Verify foreign Space assets and owner access are rejected.
- [ ] Run focused backend tests, frontend tests, TypeScript checks, and Yullo public-page checks.

---

## Acceptance criteria

- Preview dominates desktop and tablet.
- Width <=899px always uses Preview/Customize modes and never squeezes the split layout.
- Preview and public page share components and presentation resolver.
- Mobile preview renders responsive markup, not scaled desktop content.
- Manual and Aura changes update one draft and one history.
- Save is revision-safe, owner-scoped, Space-scoped, and persists the exact validated preview.
- Aura cannot produce or persist code or arbitrary styles.
- Owner configuration is never silently overwritten.
- Appearance assets cannot cross Space boundaries.
- The editor imports no Support247 UI.
- No repository-root files or competing Appearance plans are created.

## Completion record

Status: **Implemented — automated verification passed; manual browser review remains blocked by saved browser permission**

Last updated: 2026-09-27

### Implemented

- Added strict matching Pydantic/Zod presentation contracts, purpose presets, semantic theme tokens, local undo/redo/reset, revision-safe Save, and Space-scoped Aura candidates.
- Added authenticated Appearance endpoints for read, complete-config update, recommendation, commands, and image asset lifecycle under `/api/v1/yullo/spaces/{space_id}/appearance`.
- Added isolated `yullo_appearance_assets` storage metadata and migration `a9e2c11d7f42`; migration is applied locally at head.
- Added JPEG/PNG/WebP/GIF decode, byte, pixel, owner, Space, reference, archive, and alt-text handling. Raw storage keys are never returned.
- Added policy-projected public appearance and referenced public asset delivery. Draft/unreferenced assets remain private.
- Added the responsive editor route, real shared public renderer preview, desktop/tablet split, mobile Preview/Customize modes, safe areas, touch sizing, history, controls, upload, image layout, section ordering/visibility, density, network intensity, and Aura designer.
- Preview chat remains local and cannot create visitor sessions or analytics.
- Enabled **Appearance → Open studio** from the Space dashboard.
- Fixed the existing Yullo publication-state comparison so live appearance changes advance the published version.
- Added Appearance-level **Live/Private**, open-public-link, and publish/hide controls using the existing owner-scoped lifecycle service.
- Added guarded internal navigation, a mobile Back action, and a safe-area-aware sticky mobile Save bar.
- Grouped secondary controls into Content, Images, and Advanced panels so the inspector is shorter and easier to scan.
- Strengthened theme presets through content width, spacing, radius, shadow, title scale, section priority, and genuinely different image layouts.
- Replaced generic preview cards with editorial service rows, irregular portfolio composition, ruled product/location sections, and an accent-rail feature treatment.
- Made example content neutral and visibly labeled; public pages now receive only deterministic, policy-projected confirmed entities.
- Made asset removal draft-safe: referenced images are detached and saved before deletion, while uploads and alt text clearly disclose immediate persistence.
- Added per-owner/Space rate limits to Appearance uploads and all LLM-backed preview, recommendation, and command endpoints.
- Restored Northstar-style interactive chat behavior inside the editor through a local, non-persisted preview responder that uses the current Space name and current preview sections; it never creates a visitor session.
- Rebuild now remounts the preview experience, resets its local chat state, reruns entrance motion, and reports ready, insufficient-context, or failed outcomes visibly.
- Theme, landing emphasis, accent, background, section visibility, and section order all continue to drive the same shared public/chat renderer immediately; Save publishes that exact configuration.
- Added main window `contentLayout` option (`left`, `center`, `right`, `stretch`) with icons (`AlignLeft`, `AlignCenter`, `AlignRight`, `StretchHorizontal`) in `AppearanceInspector` side settings panel. Both backend Pydantic schema and frontend Zod schema validate this setting with default `'center'` for backwards compatibility. Main window components (`IdentityBlock`, `AuraIntro`, `PlaceholderSection`, `PromptStarters`) dynamically adapt layout and alignment.
- Implemented AI-driven appearance layout generation & rebuild flow:
  - **First-time trigger**: When a Space appearance studio opens for the first time and the layout hasn't been generated yet (`publishedConfig.presentationSource === 'default'`), automatically triggers AI layout generation. If already generated/customized, it does not re-generate on load.
  - **Rebuild trigger**: The "Rebuild layout with AI" button in `PreviewDirection` regenerates the layout and extracts content from Space facts and entities.
  - **`LayoutConfirmModal`**: Displays the AI response with visual layout specs (Theme, Accent, Content Layout, 2-Column Grid badges) and generated section headings & cards. Clicking "Confirm & Apply to Preview" applies the presentation config to history and populates preview content; clicking "Cancel" discards.
  - **2-Column / 3-Column Grid Boxes**: `MockServices` and `MockProducts` in `AuraIntro.tsx` support `variant === 'grid_2col'` (rendering cards in 2x2 or 2x3 grid boxes stacked side-by-side) and `'grid_3col'`, featuring in-place editing, accent pills, and hover states.
  - **Backend Endpoint**: `POST /api/v1/yullo/spaces/{space_id}/appearance/rebuild-layout` and `rebuild_space_layout` service in `appearance_assistant.py` uniting layout recommendation and grounded preview generation with deterministic fallbacks.

### Verification

- Backend schema/asset tests: all passed.
- Backend pytest `tests/unit/yullo/test_appearance_preview.py`: `10 passed` including `test_rebuild_space_layout_configures_grid_2col`.
- Frontend presentation tests: all passed.
- Full frontend test suite: `19 test files passed (84 passed)` including `LayoutConfirmModal.test.tsx` and `PreviewDirection.test.tsx`.
- TypeScript: `npm run type-check` passed without error.
- Verified live Vite dev server (port 3000) and backend server (port 8001) returning 200 OK.

### Remaining review constraints

- Live visual review at the responsive breakpoint matrix could not run because the saved in-app-browser permission blocks `http://localhost:3000`. Automated CSS, TypeScript, focused unit/API tests, and the production build completed.
- The approved V1 config defines one `hero.assetId`; it supports opening/hero and image-background use. A distinct featured-asset role needs a future contract field and was not invented here.
- Aura provider failure behavior is implemented and preserves the draft. A live provider recommendation was not invoked during verification.


## 2026-11-12 preview/public viewport parity — implemented

User reported appearance preview/public page spacing and proportions differed, including excessive public-page side margins. Preserve the shared renderer and draft/publish behavior; no tests requested.

- `components/PublicLinkPreview.tsx`: render the existing PublicSpaceExperience through a React portal into a same-origin sandboxed iframe. Desktop uses the host viewport (minimum 1280px for desktop simulation); mobile uses 390x844. ResizeObserver scales the complete viewport proportionally to the panel instead of changing content layout to fit the editor column. Mobile width remains capped even at compact editor breakpoints; frame height follows the viewport aspect ratio. CSS media queries and vw/vh now use the preview's own viewport. Existing section-edit context and draft callbacks remain attached through the portal. Copy/synchronize application styles and root theme attributes, with observer cleanup; preserve native dialog support. No additional backend request or public-link publication.
- `presentation/themeTokens.ts`: widen the common per-theme content limits by 25%, capped at 1440px, preserving the stretch option. This reduces public-page side gaps and applies the same width to the preview.
- `public/components/AuraExperience.tsx`: align composer maximum width with the shared presentation width and remove nested horizontal padding. Add min-height:0 to the flexible scrolling area so the composer stays visible instead of competing with a full-height child.
- Verification: TypeScript and focused lint passed before final review; final repeat pending below. No tests, live configuration/data writes or publishing. Browser visual comparison was attempted, but the browser access host is unavailable. Iframe interactions, focus/native dialogs, responsive rendering and exact visual parity therefore remain unverified. Unsaved draft/example data can still intentionally differ from the published public page until saved.
- Final verification: frontend TypeScript, focused ESLint and scoped diff whitespace checks passed after the final iframe sizing/theme changes. No tests ran. Browser/runtime parity remains unverified for the reason above.

## 2026-11-12 section mismatch follow-up

- User correctly identified section/content differences beyond viewport sizing. Read-only inspection of Space e79e184d-0a84-4008-aad8-02afc7a05934 found no stored published sections (public resolves its default config), while saved editor draft specifies grid_2col services and grid_3col portfolio. Draft and published content overrides also exist. No config was published or changed in the database.
- `AppearanceScreen.tsx` previously merged fixtures into live content by default, causing preview-only example sections. It now starts from actual live content (empty until loaded), then overlays authorized saved/session drafts. Explicit example toggles retain fixture previews. No generation, approval or publishing capability was removed.
- `AppearanceHeader.tsx` clarifies 'Draft saved · not published'. Different draft variants remain intentional until Save appearance; using the shared renderer does not imply the draft equals published state. The previous viewport-only change did not resolve these data/config differences.
- Static type/lint results pending below. No tests, provider calls or live writes; browser visual comparison remains unavailable.
- Final checks: TypeScript and scoped whitespace passed; focused lint reported no errors and one existing AppearanceScreen effect dependency warning (`history`, line 245). No tests ran. Actual post-save/public parity remains unverified.

## 2026-11-12 preview zoom — implemented

- Added keyboard-accessible minus/plus controls, live percentage and Fit reset beside device controls in AppearanceCanvas. Zoom ranges from 50% to 200% of the fitted preview, in 25% increments; limit buttons disable appropriately. Uses existing theme tokens and wraps on narrow layouts.
- PublicLinkPreview now measures a stable scroll viewport and scales the existing iframe/frame dimensions by the selected zoom without changing the simulated desktop/mobile viewport or published layout. A centered max-content surface makes both edges reachable when zoomed, with horizontal/vertical scrolling and a stable scrollbar gutter. Fit includes frame borders to avoid artificial horizontal overflow.
- AppearanceScreen keys the canvas by Space instead of every content update, preserving zoom/scroll and existing iframe/editor state through draft edits; switching Spaces remounts normally. No public appearance config or persistence/API change.
- Verification: TypeScript, focused zoom-component ESLint and scoped whitespace checks passed. No tests ran per user instruction. Browser host remains unavailable, so visual zoom/scroll/focus behavior is not verified.

## 2026-11-12 maximize preview workspace — implemented

- Removed the desktop preview's 1080px cap in both sizing logic and frame CSS. Fit now fills the available preview column, retaining the 390px mobile simulation and proportional iframe rendering/zoom.
- Changed the editor grid to a flexible preview column plus a 300–340px inspector; inspector fills its own column, removing the prior mismatch between a fractional column and a narrower right-aligned inspector. At 900–1199px use a 300px inspector; existing compact/mobile mode stays intact.
- Reduced desktop preview gutters to 8px and toolbar gutters to 12px. Inspector inner gutters are 16px; preview direction text/button stack to avoid overflowing the narrower sidebar. All settings remain available.
- Verification: frontend TypeScript, focused preview component lint and scoped whitespace checks passed. No tests or live data/config changes. Browser rendering/scroll behavior remains unverified because browser access is unavailable.

## Visitor reviews — implemented locally

- AppearanceInspector and the presentation schemas add an opt-in reviewsEnabled setting, preserved by generate_appearance_suggestions. PublicSpaceExperience and AuraExperience render SpaceReviews with a read-only studio preview. SpaceDashboard links to SpaceConversations → Reviews.
- app/main.py registers app/yullo/api/reviews.py at /api/v1/yullo/spaces/{space_id}/reviews. GET lists reviews, PUT /mine creates or edits, DELETE /{review_id} removes the author's review, POST /{review_id}/reports flags it and PATCH /{review_id} handles owner replies, visibility and report resolution. Only visible ratings count. No Q&A changes.
- app/yullo/models/review.py and migration c7421ef09d36 add reviews and reports after b4287ed214aa. Frontend build, scoped backend lint, router import and offline migration generation passed. Applied through c7421ef09d36 on local Docker PostgreSQL. Verified owner Reviews tab after Retry in browser with reviews disabled and no entries. Visitor submissions and moderation remain untested. No deployment.
- Conversations → Reviews now includes an owner-only Accept reviews switch in SpaceReviews.tsx. PATCH /api/v1/yullo/spaces/{space_id}/reviews in reviews.py uses set_reviews_enabled in appearance_preview/persistence.py to update only reviewsEnabled across the saved appearance and any editor draft, with a revision check. Turning it off keeps existing reviews. Backend route import and frontend build passed. Switch interaction verification pending.
- Compact review layout in ui/src/yullo/components/SpaceReviews.tsx. Combined owner summary, Accept reviews and Appearance into one responsive card. Separated entries with dividers and reduced spacing in public review forms and actions. No API or setting changes. TypeScript and Vite build passed. Visual verification pending.
- Revised the Conversations header and owner review controls in SpaceConversations.tsx and SpaceReviews.tsx. Adapted the shadcn Tabs and Switch patterns using @radix-ui/react-tabs and @radix-ui/react-switch (ui/package.json and lockfile). Compact segmented tabs preserve query navigation. The back control now sits beside the title and the review toolbar wraps on phones. TypeScript, Vite and whitespace checks passed. Browser check pending.
- SpaceReviews.tsx hides the public and preview summary until there is a visible review. With reviews enabled, visitors still see a centered Write a review or Sign in to review below the intro. Owners cannot review their own Space. The management tab keeps its empty state and switch. Opening the form scrolls the rating into view. Frontend build passed. Browser verification pending.
- SpaceReviews.tsx now shows Write a review on enabled public Spaces for owners too. They can preview ratings and comments locally. Submission is disabled and the server owner restriction is unchanged. Frontend build passed. Browser verification pending.
- Public portfolio pages move the single review action to a compact Rate me pill beside the heading via AuraIntro, PublicSpaceExperience and SpaceReviews. Other layouts keep the inline action. Existing owner preview and visitor sign-in rules apply. TypeScript and Vite passed. Visual check pending.
- SpaceReviews.tsx now opens the review editor in a native modal without scrolling the portfolio. Includes rating and comment controls, guest sign-in, owner preview, edit/delete and inline save errors. Dismiss with Escape, close, Cancel or backdrop. TypeScript and Vite build passed. Browser verification pending.
- Compact review modal in SpaceReviews.tsx uses an owner badge, themed stars with a rating label and a two-line comment field. Verified 320 × 208 px at 576 × 829 in local owner preview with four stars, draft text and disabled posting. No review submitted.
- SpaceReviews.tsx and space-reviews.css add a violet and teal wash, gold rating stars, mint score badge and gradient submit button. Verified the compact dark owner preview in the browser with its four-star draft intact. No submission.
- space-reviews.css now derives the modal, border, badge and button gradients from the presentation canvas, halo and artwork/accent. Verified the green-to-blue result on Night Exposure with the existing owner draft intact. Other palettes were not checked in-browser.
- Removed the inherited hover underline on the review dialog submit button in space-reviews.css. Verified computed text decoration is none on hover in the local owner preview.
- Supersedes owner preview-only behavior on public pages. app/yullo/api/reviews.py and SpaceReviews.tsx now allow one review per signed-in account per live, enabled Space including owners. GET returns the saved review for editing, PUT /mine retains uniqueness and revision checks. Public owner ratings are labeled Space owner and count toward the average. Verified enabled Post review on the existing four-star owner draft. No submission. Frontend build and scoped lint passed. Database round trip pending.
- SpaceReviews.tsx keeps the portfolio button labeled Rate me for existing reviews. Verified label in the local browser. Prefill logic unchanged.
- SpaceReviews.tsx fills the Rate me star from the bottom by 20% per saved rating point. Verified a saved 4/5 at 80% on the 340px public page.

### Optional Space Q&A — implemented locally

- Enable in Conversations → Q&A or Appearance → Public Q&A. Saves independently, off by default. Signed-in visitors submit questions, answers and replies for moderation. Owner posts publish directly with a badge. Authors edit their own text. Owners approve, hide, restore or delete threads. Most likes breaks ties in favor of the owner. Owner first prioritizes owner answers. Downvotes count separately.
- ui/src/yullo/components/qa/ provides SpaceQA, styles and a replaceable QAProviderFactory. Integrated into SpaceConversations, AppearanceInspector, PublicSpaceExperience, AuraExperience and AuraIntro. Preview is read-only.
- app/main.py registers app/yullo/api/qa.py. GET/POST /api/v1/yullo/spaces/{space_id}/qa, PUT /settings, PUT /{post_id}/vote and PATCH /{post_id} relative to that route. Replace get_board via dependency override against app/yullo/services/qa/Board. Local migration d56b4705e138 applied.
- Frontend build and scoped backend lint passed. Verified disabled controls and ranking options in the Night Exposure dashboard. Temporary PostgreSQL checks passed for approval, replay, multiple answers, replies, search, ranking, vote changes, self-vote rejection, Space isolation, edits and hiding. Rolled back. Public browser submissions, cascading deletion and production rollout unverified.
- Follow-up browser verification on the local Night Exposure demo supersedes the public submission gap above. Enabled Q&A via Conversations. Used separate owner and temporary development visitor sessions with the app's routes in a rollback-only transaction. Confirmed signed-out read-only access, Space owner / Visitor / You labels, questions from both roles, moderation of visitor answers and replies, edits and reapproval, voting and undo, both ranking modes, search, hide/restore, toggle off/on, cancel and confirmed thread deletion. Checked guest and owner empty states after removal. Final local database check showed enabled, likes, revision 1 and zero posts. No production changes. Concurrent users, pagination and external sign-in delivery were outside this check.

### Review cards and optional first names

- SpaceReviews.tsx and space-reviews.css show up to ten horizontal snippets in one scrollable row. View all opens a paginated dialog of full comments and responses. A card opens that same dialog focused on its review. Conversations retains moderation controls. The public author label supersedes the previous owner badge on reviews only.
- app/yullo/api/reviews.py and app/yullo/models/review.py support optional first-name publication via PUT /api/v1/yullo/spaces/{space_id}/reviews/mine and GET /api/v1/yullo/spaces/{space_id}/reviews. Reviews default to Reviewer. Migration e7198a93f21c applied locally. Apply before deploying the API.
- Build, scoped lint and local browser checks passed. Confirmed one row, selected review focus, both dialog entry points, replies, pagination and reopening with twelve temporary reviews. Verified first-name opt-in and surname exclusion in the API. Checked the original Night Exposure review and prefilled editor without submitting. Mobile viewport, report submission and moderation writes were not retested. No deployment.

### Public Q&A composer

- ui/src/yullo/components/qa/SpaceQA.tsx and qa.css now open a responsive discussion dialog up to 768px wide with an inline question title, optional details, character count, discussion search, answer counts and nested threads. Signed-out readers get a sign-in prompt and Appearance stays read-only. Dashboard tools unchanged.
- Title (up to 300 characters) and details share the existing 1,500-character POST /api/v1/yullo/spaces/{space_id}/qa body, separated by a blank line. No schema or API change.
- TypeScript and Vite build passed. ESLint reported the existing Fast Refresh warning for QAProviderFactory. Browser and submission checks pending.
- Compact composer follow-up in SpaceQA.tsx and qa.css keeps the 768px discussion width. The initial question field is 44px tall. Add details expands a two-row editor and preserves text when collapsed. Count and publication hint appear on input. Empty public boards omit search. No changes to API, moderation or ranking. TypeScript and Vite build passed. Browser check pending approval.
- Public Q&A in SpaceQA.tsx and qa.css now has independent collapsible questions with visible answer counts. Search results and selected highlights open automatically. Existing /api/v1/yullo/spaces/{space_id}/qa endpoints unchanged. Ten newest questions per page, all visible descendants fetched, no live streaming.
- Local verification only. Frontend build passed. Both existing Night Exposure threads toggled independently. Separate qa_demo_uusgth database with five managed Spaces, 15 additional visitors, 70 questions, 505 answers and 1,260 votes. Checked both rankings on every Space and signed-out GET 200 / POST 401. Browser confirmed 10 + 4 pagination, owner badge and visitor 7/3 above owner 5/2 in qa-lens. Read-only temporary preview on 127.0.0.1:48939. No production data changed. Anonymous writes remain unsupported.
- Compact public accordion in SpaceQA.tsx and qa.css uses 44px rows, dividers, a smaller sign-in prompt and 220ms motion with reduced-motion support. No API changes. Frontend build passed. Verified all ten rows fit at 1124×896 and opened and closed a six-answer thread on qa-lens. Mobile and reduced motion not checked in browser.

### Appearance2 — implemented locally

- Alternate private route `/yullo/spaces/:spaceId/appearance2` alongside the original studio. Registered in ui/src/App.tsx, YulloPrivateRoute.tsx and SpaceDashboard.tsx. Subspaces.tsx opens the manager from the dashboard's `#manage-subspaces` link.
- Under ui/src/yullo/screens/appearance, AppearanceScreen.tsx, appearance2.css, AppearanceHeader, AppearanceCanvas, PublicLinkPreview and AppearanceInspector reuse the current draft, history, asset, save, visibility, rebuild and public rendering paths. StudioNavigation and StudioSubspaces group Design, Content, Subspaces and Aura. Preview supports device fit, zoom and hiding editing tools. SubspaceSample renders isolated examples for empty groups with no publication or Aura access.
- Root Spaces retain upcoming events (next 3) and recent posts (latest 10). New optional `showSubspaces` defaults off. More to explore shows up to 12 other direct live children with a public same-owner Yullo path. No copied child content in the saved config. Owner-only child navigation remains separate.
- Existing GET/PATCH /api/v1/yullo/spaces/{space_id}/appearance and GET /api/v1/yullo/public/spaces/{handle} use the extended schema. Updated app/yullo/{schemas/appearance.py,services/spaces/hierarchy.py,api/public.py}, app/orchestra/ai/appearance_preview/{persistence.py,generate_appearance_suggestions.py}, ui/src/yullo/{api/appearance.ts,services/aura/types.ts,screens/appearance/presentation/schema.ts} and public components AuraIntro and SubspaceCards. No database migration.
- Local checks included desktop and phone views, examples for all three groups, the manager link and hiding tools. TypeScript/Vite build, Python compilation and diff checks passed. ESLint has one existing Fast Refresh warning and Ruff has the same 24 pre-existing findings. Build retains the large bundle warning.
- Pending verification with a populated Space, save/reload, publication, live eligibility changes and Aura regeneration. No automated tests, publishing or deployment.

### Appearance2 canvas and preview refinement — implemented locally

- In ui/src/yullo/screens/appearance, StudioCanvasStyle, AppearanceInspector, appearance2.css and presentation/themeTokens.ts provide six canvas palettes, color pickers with editable hex values, glow intensity, four texture choices and reset. Rebuild source moved into Aura in Appearance2. The classic editor retains its earlier controls.
- AppearanceScreen, AppearanceCanvas, DeviceSwitcher and PublicLinkPreview support expanding the desktop preview, keyboard return, sticky phone controls and keeping the last active control in view. Mobile publishing uses the bottom action bar.
- The existing GET/PATCH appearance contract and public presentation config now allow canvasPattern (plain by default). Updated presentation/schema.ts, app/yullo/schemas/appearance.py and app/orchestra/ai/appearance_preview/generate_appearance_suggestions.py. No new endpoints or migration. PublicSpaceExperience.tsx, public/components/aura-intro.css and preview/SubspaceSample.tsx share textures. One-image creator feeds in the standard layout use a wider image and caption row.
- Checked locally at 909 × 768 and 390 × 844, including light/dark palettes, texture previews, hiding tools, expanding and restoring, and switching back to Customize. Undid the temporary edits. Build, TypeScript, Python compilation and diff checks passed. Existing bundle size, Fast Refresh and Python import-order warnings remain. No automated tests, deployment or publication. Persistence across save/reload and regeneration remains unverified.

### Optional chat styles — implemented locally

- The /appearance2 editor keeps its route and displays Appearance. SpaceDashboard, AppearanceHeader and AppearanceScreen use unnumbered labels. Design → Chat style offers Classic (default), Bubbles and Showcase through AppearanceInspector, ChatStylePicker and appearance2.css.
- PublicLinkPreview, ChatStyleSample and SubspaceSample support an isolated sample with local assets, a disabled link and no Aura request. The owner preview stays mounted. AuraExperience, MessageList, UserMessage, AuraMessage, PortfolioCard and chat-styles.css render the chosen style using existing public content. Showcase highlights available portfolio links without generating shopping data.
- Added chatStyle to presentation/schema.ts and app/yullo/schemas/appearance.py for existing GET/PATCH /api/v1/yullo/spaces/{space_id}/appearance and GET /api/v1/yullo/public/spaces/{handle}. generate_appearance_suggestions.py retains the choice across rebuilds. No migration.
- Verified locally with the mobile and desktop preview controls, sample styles, Undo and Back to page. UI build/type checks, changed-file ESLint, backend compilation, Ruff and diff checks passed. Existing AuraIntro fast-refresh and bundle size warnings remain. No automated tests, real Aura requests, saved changes or publication. Save/reload and live reply verification remain pending.

### Full-page Showcase — implemented locally

- In ui/src/yullo/screens, appearance/presentation/themeTokens.ts and public/PublicSpaceExperience.tsx apply Showcase across the Space. This temporarily replaces canvas effects with white, keeps selected artwork inline and preserves stored colors for Classic and Bubbles. No API or storage change.
- PublicHeader, PromptStarters, AuraExperience, AuraComposer, MessageList and chat-styles.css carry the yellow, black and white design through the initial page and conversation. ChatStylePicker, ChatStyleSample and SubspaceSample reflect the same choice.
- Checked the local Space and sample chat on mobile and desktop, edge-to-edge mobile cover and return to Classic. Focused ESLint, build/type check and diff checks passed with the existing bundle size warning. No live AI call, publication or deployment. Live replies and event-specific artwork remain unverified.

### Showcase honors design settings — implemented locally

- Supersedes the full-page palette override above. PublicSpaceExperience.tsx, themeTokens.ts and chat-styles.css now honor the Space theme, background, artwork, accent, heading font and corners in Showcase. PublicNetworkBackground.tsx shares glow, texture and network layers with ChatStyleSample.tsx and SubspaceSample.tsx.
- AppearanceInspector.tsx, ChatStylePicker.tsx and appearance2.css show the current colors and offer an undoable yellow accent and white canvas preset that retains texture, glow settings and layout. Existing API and storage unchanged.
- Verified mobile and desktop previews, Editorial/Bold, Dusk/Citrus, Grid/Lines, glow off/vivid, violet and yellow accents, sample chat, preset and undo in separate local tabs. Focused lint, type checks, UI build and diff checks passed with the existing bundle size warning. No automated tests, live chat requests, save, publish or deployment. Event artwork and save/reload remain unverified.

### Repeatable sections in Appearance2 — implemented locally

- Content → Your sections supports Gallery, Subspaces, Collection and Text. Add up to 16 sections with up to 24 items each. Drag within the custom list or inside a section, use arrows, hide, duplicate or remove. Grid, list and carousel share a renderer below identity. Built-in sections keep their existing controls. Empty layout examples appear only with editor tools.
- UI changes in AppearanceScreen.tsx, AppearanceInspector.tsx, SectionBuilder.tsx, section-builder.css, PublicLinkPreview.tsx, SectionEditorContext.tsx, sectionExamples.tsx, presentation/schema.ts, AuraIntro.tsx, CustomSections.tsx, custom-sections.css, api/appearance.ts and services/aura/types.ts.
- Existing GET/PATCH /yullo/spaces/{space_id}/appearance and POST /yullo/spaces/{space_id}/appearance/assets support this flow. GET /yullo/public/spaces/{handle} and /yullo/public/assets/{asset_id} restrict section items to visible placements, active uploads, approved source images and eligible live child pages. Events and posts retain independent controls. No migration. Backend in schemas/appearance.py, services/spaces/{appearance_sections,hierarchy}.py, api/public.py and appearance_preview/{asset_persistence,persistence,generate_appearance_suggestions}.py.
- Checked mobile and desktop with unsaved local edits, including two existing photos with captions, multiple text blocks, mixed link and text cards, Subspace samples, visibility, keyboard section moves and item arrows. UI build, focused ESLint (one existing refresh warning), Python compilation and diff checks passed. Existing bundle size warning and 28 Python lint findings in existing modules. No automated tests, upload, publish or deployment. Still verify pointer/touch dragging, a populated live child picker, upload, save/reload and public visibility changes in an isolated Space.

### Profile chat style — implemented locally

- Appearance2 → Design → Chat style → Profile. Choose the shared opening image and adjust its vertical position. The centered opening uses a photo with a name and short bio overlay, or graphic fallback. Longer descriptions appear below. Alternative opening layouts and Subspace landings remain intact. The transcript uses a dark card with a Yullo wordmark, handle, cover, prominent questions and compact answers. Sample chat is editor-only.
- Editor files include AppearanceScreen.tsx, AppearanceInspector.tsx, ChatStylePicker.tsx, appearance2.css, ChatStyleSample.tsx, SubspaceSample.tsx and presentation/schema.ts. Public renderer changes in PublicSpaceExperience.tsx, AuraIntro.tsx, IdentityBlock.tsx, ProfileCover.tsx, profile-chat.css, MessageList.tsx, UserMessage.tsx and AuraMessage.tsx.
- Existing GET/PATCH /yullo/spaces/{space_id}/appearance and GET /yullo/public/spaces/{handle} use chatStyle=profile and profileImagePosition (0–100, default 21). Updated app/yullo/schemas/appearance.py and generate_appearance_suggestions.py to validate and retain preferences. No migration.
- Inspected unsaved mobile and desktop previews, photo framing, switching styles, sample replies, an existing cover, fallback artwork and a long bio. Build, type checks, focused lint, Python compilation and diff checks passed with existing refresh and bundle warnings. No uploads, automated tests, live Aura requests, save or publish. Save/reload and real replies remain unverified.

### Custom section grid — implemented locally

- Appearance2 → Content → Add section → Custom. Default 2 columns × 3 rows, configurable from 1 × 1 through 4 × 6. Each numbered box accepts text, an image, a live linked Subspace or a link to an existing or newly created same-page Collection. Drag or use Alt + arrows to swap boxes. Resizing preserves placements where possible and disallows sizes that would discard items. Empty positions retain their spacing without public editor labels.
- UI in SectionBuilder.tsx, SectionGridEditor.tsx, section-builder.css, presentation/schema.ts, SectionEditorContext.tsx, CustomSections.tsx and custom-sections.css. Backend in app/yullo/schemas/appearance.py and services/spaces/appearance_sections.py. Existing GET/PATCH /yullo/spaces/{space_id}/appearance and GET /yullo/public/spaces/{handle} use grid dimensions and ordered cell IDs. Hidden, empty and unavailable targets leave no public reference. No migration.
- Checked mobile and desktop in an unsaved local tab. Verified 2 × 3, 4 × 6, keyboard move, shrink to 2 × 2, image, text, new collection, visibility, duplicate and clear. Build, types, focused lint, Python compilation and diff checks passed with the existing bundle size warning. Pointer/touch drag, an eligible live child, new uploads, save/reload and public reads remain unverified. No automated tests or publishing.

### Custom table editor — implemented locally, replaces the numbered grid above

- Appearance2 → Content → Add section → Custom opens an insert-table picker. Drag or click a size, or type columns and rows. The sheet has lettered columns, numbered rows, arrow navigation, drag or Alt + arrows to swap, and controls to grow or resize. Occupied coordinates stay fixed. Shrinks that would discard content are blocked. The editor preview follows the active cell.
- Each axis accepts 1–1,000 and each table holds up to 1,000 filled cells. Only occupied positions are stored. The editor renders a window of cells and the public page draws row and column dividers. Other section types retain their 24-item limit.
- UI changes in AppearanceScreen.tsx, AppearanceInspector.tsx, SectionBuilder.tsx, SectionGridEditor.tsx, section-builder.css, presentation/schema.ts, SectionEditorContext.tsx, CustomSections.tsx and custom-sections.css. Backend changes in app/yullo/schemas/appearance.py and app/yullo/services/spaces/appearance_sections.py. Existing GET/PATCH /yullo/spaces/{space_id}/appearance and GET /yullo/public/spaces/{handle} now use a map from zero-based row-major position to item ID. Legacy arrays are accepted. Release the UI and API together. No migration.
- Build, types, focused ESLint and Ruff, Python compilation and diff checks passed with the existing bundle size warning. No browser or automated tests for this revision. Pending visual and interaction checks, old draft round-trip, save/reload and public read verification. Nothing published.

### Profile 2.0 — implemented locally

- Appearance2 → Design → Chat style → Profile 2.0 is optional on top-level Spaces. Auto uses photo dimensions and aspect ratio. Portrait frames the photo, Graphic uses initials, and Cover allows manual cropping. Content → Your sections → Profile question links an owner-written question to the section. Reorder pinned sections to choose the first. Position controls operate within the area above the name. Main button supports automatic selection, first featured link, public booking link or Ask Aura.
- Visitors can browse Featured, Posts, Q&A and About when populated. Pinned answers use visible section content, including links and Subspaces. Profiles without manual content can surface existing grounded sections. Public section links use a URL fragment. Saved links stay in the current browser. Preview bookmarks are temporary. The existing chat and knowledge flow stays separate.
- Editor files include AppearanceScreen.tsx, AppearanceInspector.tsx, ChatStylePicker.tsx, SectionBuilder.tsx, appearance2.css, presentation/schema.ts, PreviewSection.tsx, ChatStyleSample.tsx and SubspaceSample.tsx. Public files include PublicSpaceExperience.tsx, ProfileDeck.tsx, profile-deck.css, IdentityBlock.tsx, AuraIntro.tsx, AuraExperience.tsx, MessageList.tsx, UserMessage.tsx, AuraMessage.tsx and ShareSpace.tsx.
- app/yullo/schemas/appearance.py, app/yullo/api/public.py and generate_appearance_suggestions.py extend GET/PATCH /yullo/spaces/{space_id}/appearance and GET /yullo/public/spaces/{handle}. Existing configuration stores chatStyle, profileCoverMode, profileAction and optional section profilePin. Rebuild preserves the settings. Public responses omit pins outside visible Profile 2.0. No migration. Release both sides together.
- Created local private fictional nia-kapoor-demo via the Space, Identity, asset and Appearance services. Confirmed saved settings, two assets and three sections. Visually checked the saved mobile opening and adjusted the question to clear the name and face. No publishing, deployment, automated tests or AI calls. Build including type checking, Python compilation and diff checks passed. Focused ESLint had one existing Fast Refresh warning. Ruff found the same 12 import and whitespace findings in public.py with and without this change. Existing bundle warning remains.
- Pending checks include desktop and low-resolution variants, interactions, public share and bookmark round-trip, and free-form Aura grounding. The draft has no separate knowledge import. Do not assume section text is automatically indexed.

### Compact Profile 2.0 and quick editing — implemented locally

- Cover labels use short section titles and open the question and answer. The profile shows two links and two Featured items before View all. Edit profile on the cover adds a question, changes a section title, question and first text answer, or attaches a reel and caption. Studio applies changes to preview and history. On a live profile, the owner shortcut uses the signed-in hierarchy, fetches the full authorized appearance before editing and saves with its revision. Pending editor drafts require review in Appearance.
- UI changes in ProfileDeck.tsx, ProfileLinks.tsx, AuraIntro.tsx, ProfileReel.tsx, ProfileQuickEdit.tsx, profile-deck.css, AppearanceScreen.tsx, SectionEditorContext.tsx, ChatStylePicker.tsx, appearance2.css and presentation/{profileReel,schema}.ts. The site's own jacket reel uses an optimized copy of the original video in assets/landing/jacket-reel.mp4. Other Instagram posts without shared playable media link out. A direct video starts on tap.
- app/yullo/schemas/appearance.py, app/yullo/api/public.py and generate_appearance_suggestions.py extend the existing GET/PATCH /yullo/spaces/{space_id}/appearance and GET /yullo/public/spaces/{handle}. profileAction can be reel. profileReel holds a validated URL and caption. The public response omits it outside the visible Profile 2.0 reel option. No migration.
- Saved the existing private appearance before editing. Nia Kapoor now uses nia-kapoor, a shorter creator bio, three Yullo links and the captioned jacket reel. Confirmed the saved private profile and reviewed the mobile opening. A previous tab with an older revision showed unsaved changes again and was left intact. No deployment or publication.
- Type check, UI build, Python compilation and diff checks passed. Two existing Fast Refresh warnings, a bundle size warning and 12 pre-existing public.py Ruff findings remain. No automated tests. Live owner edits, playback interactions, external post availability and desktop layout remain unverified.

### Profile 2.0 desktop width — implemented locally

- Updated profile-deck.css, AuraExperience.tsx and AuraComposer.tsx to align the cover, reel, links, sections and composer with small responsive margins on desktop. Mobile spacing and other chat styles retain their defaults. No API or data changes.
- Inspected Nia Kapoor’s saved desktop preview at 1280px. The composer spans 1242px. Build, focused lint and diff checks passed with the existing bundle size warning. No automated tests or publication.

### Profile 2.0 desktop columns — implemented locally

- AuraIntro.tsx, ProfileDeck.tsx and profile-deck.css split the profile at 780px of available content width. The left column holds identity, actions and two links with View all. It stays visible only when it fits. The right column contains the reel, tabs and subsequent sections. Featured shows three cards when 680px fits, otherwise two before View all. Earlier owner-ordered sections keep their position. No API or data changes.
- Visually inspected the private Nia Kapoor desktop and mobile previews. Desktop showed three cards and the start of the first section, a 445px sticky sidebar and no horizontal overflow. Mobile remained stacked. Type check, build, focused lint and diff checks passed with existing Fast Refresh and bundle size warnings. No automated tests, publication or deployment. Expanded links, RTL and 200% zoom remain unverified.

### Profile 2.0 owner editing and immersive reels — implemented locally

- ProfileQuickEdit.tsx, ProfileEditButton.tsx, profileEditing.ts, profile-editor.css, ProfileDeck.tsx, PublicYulloLink.tsx, AuraIntro.tsx, ProfileLinks.tsx, profileLinkInfo.ts and profile-deck.css add contextual owner controls and clearer link destinations. Edit name, bio, link labels, cover questions and answers, reel caption and featured section text. Appearance edits use the existing revision check and protect pending drafts. CustomSections.tsx and custom-sections.css overlay short descriptions on eligible single images and retain the photo viewer.
- Label support in api/{forms,appearance}.ts, services/aura/types.ts, PublicLinkPreview.tsx, app/yullo/{schemas/forms/identity.py,schemas/appearance.py,services/persistence/identity.py,services/entities/presentation.py,api/public.py} and app/orchestra/ai/appearance_preview/persistence.py. GET/PUT /yullo/spaces/{space_id}/forms/identity accepts names for existing links. GET /yullo/public/spaces/{handle} and GET /yullo/spaces/{space_id}/appearance expose matching labels. Existing appearance PATCH handles design changes. No migration.
- ProfileReel.tsx and profile-deck.css open playable reels across the viewport with a blurred poster, desktop author and caption alongside, collapsible mobile caption, native controls and original source link. Instagram-only URLs without playable media still open externally.
- Inspected local Nia owner fields, link names, overlay and reel playback at 991×926, 390×844 and 844×390. Verified mobile caption toggle and close. Build, type check, Python compilation and diff checks passed. Existing Fast Refresh, bundle size and Ruff findings remain. No automated tests, saves, publication or deployment. Owner writes, non-owner isolation, external media and physical phones remain unverified.

### Shared full-screen media viewer — implemented locally

- MediaViewer.tsx and media-viewer.css now serve ProfileReel, GalleryViewer, PhotoQuestion and the image branch of CollectionReader. PublicSpaceExperience, ReaderPage and PostQuestion pass the current profile context. Reader photos keep page navigation, rotation, zoom, selection and Ask Aura. PDF layout and external-only profile links are unchanged.
- ProfileDeck, profile-deck.css, AuraIntro, SectionItemImage, UserMessage and SourceImagesCard add photo access for full covers, featured details, unlinked section thumbnails and chat images. Nested viewers contain their close events. No API, migration or data changes.
- Visually checked local Nia Kapoor at 1280×720 and 390×844. Confirmed cover and product photos, expandable caption, reel controls, the cover question and close/Escape returning focus to the featured section. Build, type check and diff check passed. Focused lint had zero errors and seven existing Fast Refresh warnings. Existing bundle warning remains. No automated tests or deployment. Physical devices, third-party embeds, reader tools and sending photo questions remain unverified.
