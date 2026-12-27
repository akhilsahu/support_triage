# Yullo Home API and Frontend Integration Plan

**Goal:** Deliver one authenticated, typed Home payload and replace production fixtures without changing the approved editorial design.

**Architecture:** `GET /api/v1/yullo/home` composes one snapshot and its derived modules. A frontend adapter converts typed backend actions/status into the existing Home presentation model and section registry.

**Depends on:** Plans 01–04.

## Reuse boundary

Reuse the authenticated backend primitives and the single Yullo Home response assembled from canonical tables. Do not reuse Support247 dashboard endpoints, DTOs, stores, screens, render blocks, or API clients. The Yullo frontend may reuse only product-neutral framework packages and low-level utilities; all Home mapping, actions, cache keys, components, and visual behavior remain under `ui/src/yullo/`.

## 11. API, frontend and preference writes

`app/yullo/services/home/service.py:get_yullo_home` calls load_home_snapshot once, runs pure builders, resolves selection, and serializes strict response. No event insert on page view. Define separate `pattern` field and retain `suggestion` for setup only.

`ui/src/yullo/home/apiAdapter.ts:mapYulloHomeResponse` maps wire DTOs; `actionResolver.ts:resolveHomeAction` accepts discriminated action kinds and required IDs. Render action only if destination screen exists. Opening a Space is a public link; manage/retry/review links go to authenticated Yullo views. Every destination API reauthorizes targets. Query key is `['yullo-home',authenticatedUserId]`; logout/account switch removes all Yullo owner queries.


## Exact API mapping and UI flow

Modify `app/schemas/yullo_home.py:YulloHomeResponse` to include account, preference, spaces, rightNow, attention[], recent[], forYou[], quickInsight|null, orbit|null, pattern|null, suggestion|null, generatedAt. Suggestion is setup guidance; pattern is behavioral evidence. Nullable unavailable metrics are not zero. New response models use extra=forbid.

`mapYulloHomeResponse(dto)` maps spaces to HomeSpace, recent to happening, preserves separate suggestion/pattern fields, and converts every action using resolveHomeAction. Update HomeData to include pattern separately; update existing pattern section to read pattern rather than reusing setup suggestion. Do not synthesize evidence or hrefs in components.

`useYulloHome(userId)` GETs existing /home through yulloApiClient with owner-keyed query and enabled=authenticated. Loading shows composition skeleton; 401 clears owner cache and redirects via Yullo auth; network failure shows Retry; unsupported sections collapse through sectionRegistry. Error never loads fixtures.

Action contracts: open_space requires Space UUID and server-provided real slug; retry_source requires Space/source UUID; review_knowledge/add_offering/add_action/add_location require Space UUID; open_entity requires Space/entity UUID; view_conversation_pattern requires Space UUID and approved intent. `resolveHomeAction(action, ownedSpaces, availableRoutes)` returns an internal navigation descriptor or null. Implement retry as an explicit authenticated POST to SourceService.retry_source with idempotency key, not a GET side effect; invalidate Home after success. Every entity destination reauthorizes same-Space ownership. Missing management routes yield null action and must be listed as integration dependencies. No dead or invented route.

API-to-UI verification uses real seeded canonical records: ready source -> count/readiness, current failed job -> retry attention, 7 distinct booking sessions -> one eligible signal, insufficient coverage -> no trend. Preserve all existing section components and automatic layout reflow.

### Home section follow-up
YulloHome shows the Space name on each attention item and limits the initial list to three issues. Space rows show the handle, status and available details. Recent activity appears under its Space with readable dates, using the existing recent activity preference and excluding generic entries. OrbitSignal omits empty card content, and the Orbit conversation card links to its Space dashboard. Browser verification on Home covered expanding all eight issues and opening the activity under Migsun Realty. TypeScript and diff checks passed.

Recent activity now opens from the Activity item beside Home. Space rows no longer show activity controls. Verified switching between Home and Activity in the browser and confirmed the inline activity controls are gone.

Orbit hover and keyboard focus no longer select a network node or open its detail panel. Browser verification at 879px confirmed the card and scroll position stayed fixed on hover.

Orbit pulse cards now link to My chats for a live Space and open its existing history drawer. The weekly count remains Space-wide, and the drawer uses the existing account and browser chat history rules. Verified Migsun Realty populated its history when opened from Home.

The Orbit conversation action now opens the dedicated Space admin view, also accessible from the Space dashboard. GET /api/v1/yullo/home/spaces/{space_id}/conversations requires the owner and shares the Home metrics event query. It returns the seven-day visitor total and the latest 100 session timestamps without visitor identities or transcripts. Verified from Orbit in the local browser against Migsun Realty, where five rows matched the weekly count.

SpaceConversations now includes a My chats list with session titles and a read-only message pane, using the existing account history and transcript endpoints. Visitor activity stays separate. Verified that opening a titled Migsun chat displayed its You and Aura messages.

The admin conversation page now shows seven-day visitor sessions, distinct signed-in visitors, guest sessions and saved Aura replies. Guest sessions are reported separately because they cannot identify distinct people. Browser verification on Migsun Realty showed five sessions, zero signed-in visitors and thirteen exchanges. Chat titles remain session-specific and display in two lines with the full title available on hover.

The admin chat list and message pane now scroll independently within responsive height limits. The conversation title stays visible while messages scroll. Browser verification confirmed scrolling the Migsun transcript moved the message pane 534px while the page and title stayed fixed.

### Timestamped chat access
Migration 7f6d8e9a1b02 adds yullo_chat_access. Session start, authorized message submission, transcript opening and successful account linking append IP, UTC timestamp and request sign-in state. The resolver orders by timestamp then record ID. The owner activity view receives only the latest sign-in state. Raw IPs stay server-side, old sessions are not backfilled, and no timed expiry is applied. The local migration was applied after reconciling the already-present deduplication schema. A rollback-only local check verified IPv4 and IPv6 history, latest selection and the owner response fields.

The Space dashboard and Conversations load together so Back to Space does not depend on a new dashboard request. SpaceRouteBoundary offers Reload and Home if rendering fails. Dashboard identity errors offer a visible recovery path. TypeScript passed, and Back to Space from Migsun Realty Conversations opened the dashboard in the local browser.

Conversations refinement. SpaceConversations defaults to My chats and shows the compact seven-day summary only under Visitor activity. Original YulloAppHeader breadcrumbs restored with a compact back arrow above the SpaceConversations heading, SpaceDashboard opens chats and Home apiAdapter links visitor counts to ?view=visitors. Type-check and isolated Chromium tabs at 390 and 1004 px passed with sample responses. No Home test files found. Proposed prompt editing under Appearance → Customize → Aura replies remains pending.
