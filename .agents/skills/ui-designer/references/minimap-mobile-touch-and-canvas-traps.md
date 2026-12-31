# Minimap Parity, Mobile Safe-Area/Touch Ergonomics & Software-Canvas Anti-Trap Playbook

> Progressive-disclosure production reference for `ui_designer`, `ux_researcher`, `game_programmer`, and `web-threejs-vite-game` contributors. Consolidates cross-engine UI, map, touch, and HTML5/WebView2/Android software-canvas invariants verified across desktop, mobile, and handheld builds.

---

## 1. Unified Map Projection, Multi-List Parity & Vector Minimap Hygiene

- **Single Projection Formula**: Share one identical oblique map projection (`cos/sin 18°` elevation tilt) across offline Python map builders and runtime engine code so 2D pins never drift from 3D world locations.
- **Multi-List Raw-Count Parity**: Parse **every** standing architectural list (both primary buildings and detached/plotless pieces) when generating maps and assert `len(parsed_models) == raw_asset_text.count(" position: {")` so tests never inherit the generator's blind spot.
- **Legend-to-Pin Single Source**: Render map legend icons through the exact same function as live map pins and redraw pins/connecting lines on panel resize while enforcing `> 34 px` minimum pin separation inside map bounds.
- **Performant Vector Minimap**:
  - Throttle vertex rebuilds to player movement `>= 0.15 m` or heading turn `>= 0.5°` (smooth angular chase snapped instantly when `ReduceMotion` is active).
  - Buffer vector plan tessellation with a padded reach window (`PlanReach = 150 m`, `PlanDrift = 40 m` hysteresis), feathered alpha-`0` outer edge vertices for MSAA-free AA, and a single `512x512` `2x2` supersampled SDF icon atlas.
  - **Live Rebindable Shortcut Glyphs**: Never hardcode key hints such as `"(M)"` in labels; bind `OpenMap` as a real rebindable action and read displayed glyphs from the live binding table.

---

## 2. Responsive Tokens, Engine SDF & Render-Pipeline UI Traps

- **Token Bounds & Semantic Radii**: Clamp UI sRGB channels strictly to **`[0.11, 0.95]`**; map corner radii to semantic tokens (never control height, which flips shapes across a 1 px boundary).
- **Flat 9-Slice Fills**: Keep 9-sliced sprite interiors flat (place lighting gradients in shaders/UVs) so collapsing the middle slice on short controls never produces a hard horizontal tone seam.
- **Unity 6 `AddUIVertexQuad` UV Loss**: `VertexHelper.AddUIVertexQuad` drops `UV2` and `UV3` in Unity 6 — emit 4 explicit vertices preserving `UV0..UV3` for SDF quads and expand only mesh bounds for cast shadows (leaving logical `RectTransform` untouched).
- **Canvas & Masked-Shader Lifecycle**:
  - Save and disable `_canvas.pixelPerfect` during slide-in animations and restore on settle (avoids per-frame mesh rebuild stutter).
  - Publish `ReduceMotion` as a **global shader property** because UI masking clones materials, breaking per-material toggles.
  - **Ban CLR `??` on `UnityEngine.Object`**: Fake-null destroyed Unity objects bypass `??`; use `TryGetComponent` before `AddComponent`.
- **Automated Engine/Unity UI Static Gate**: Enforce sRGB `[0.11, 0.95]`, `AddUIVertexQuad`, `UnityEngine.Object` `??`, hardcoded shortcut glyphs, leaked dev tokens, `< 44 pt` touch targets, and `< 0.95` press scales via `python scripts/ui_unslop_audit.py audit <paths> --srgb-min 0.11 --srgb-max 0.95 --min-touch-pt 44 --min-press-scale 0.95 --fail-on error`.

---

## 3. Safe Areas, Phone Layouts, Touch Targets & Multi-Input Ergonomics

- **SafeAreaFitter Integrity**:
  - Re-validate `anchorMin`/`anchorMax` and zero offsets every refresh (layout groups can overwrite anchors mid-frame).
  - Measure ultrawide clamping thresholds against **raw `Screen` dimensions**, never notched `safeArea`.
  - Attach safe-area fitters *after* parenting/stretch and *before* building child content; let bottom-docked panels bleed beneath the Home Indicator (`floating_bottom_seam` check).
- **Device-Capability-First Responsive Layouts**:
  - Select finger-sized phone layouts by **device capability first, active input scheme second** (`OnTouchDevice || scheme == Touch`), and explicitly switch phone preview captures to `ActiveInputScheme = Touch`.
  - Gate optional header status chips behind `@container` / `min-width: 356px` so narrow `320 px` headers never collide back buttons and wallets.
  - On short landscape viewports (`@media (max-height: 560px) and (min-width: 500px)`), split canvas/art from the control deck instead of scaling all layers vertically in one portrait stack.
- **Dynamic `48 pt` (`44 pt` iOS) Touch-Target Expansion**:
  - Expand hitboxes via negative `raycastPadding` into **free space only**, **height before width** (splitting neighbor gaps 50/50 so hitboxes never overlap).
  - Clip measured rects to enclosing `ScrollRect`/`RectMask2D` (`TryClipToScroll`), disable thin scrollbar `raycastTarget` during touch drags, and **restore exact authored `raycastPadding` + scrollbar flags** when returning to mouse/controller.
  - Keep `:active` press scale **`>= 0.95`** (standard `0.96–0.97`; smaller scales shrink buttons off stationary fingertips) and track UI touch ownership at both press and release.
  - **Rest-State Animation Measurement**: Wait for entrance animations (`element.getAnimations()`) to finish before auditing touch-target bounds (Chromium sub-pixel rounding shrinks a translated `44 px` target to `43.999969 px` mid-flight).
- **3D Occlusion, Input System, Typography & Copy Hygiene**:
  - Project 3D characters at **extreme height-slider bounds (`1.80 m`)** in layout audits so HUD hints/buttons/results never cover heads or faces.
  - Normalize Unity Input System `1.11` scroll wheel notches as **`1.0` per notch** (never divide by `120`).
  - Disable stylized `+24%` display-font scaling on CJK, Arabic/RTL, and `HighLegibilityTypography` modes; preserve keyboard focus across `innerHTML` rebuilds only when focus falls back to `document.body`.
  - Echo exact `source -> destination` labels on confirmation buttons; reject hardcoded fake progress strings, dead `Auto` controls, dev tokens (`[OPEN]`, `CIELAB`), and typed ASCII arrows (`->`).

---

## 4. HTML5, WebView2 & Android Software-Canvas Anti-Trap Rules

- **Software-Canvas Repaint Policy**: Android WebView / throttled software 2D canvases cost **`> 100 ms` per full room paint**. Cap FX overlay canvases at `1 px/pt`, repaint scene canvases **only on state transitions** (arrival, resize, alert change, settle — never an idle RAF loop), and include `(width, height, alert)` in the repaint cache key.
- **Deterministic Readback & Dual-Context Guards**:
  - Route 2D contexts through a shared `Surface2D` helper forcing software 2D canvas for byte-exact screenshot diffs (prevents Chrome GPU-vs-software swap drift).
  - Mount dual-canvas overlays only after **both** `getContext('2d')` calls succeed; drop a buffer's cached validity key *before* clearing and publish the new key *only after* drawing returns cleanly.
- **CSS, SVG & Procedural Canvas Bug Traps**:
  - Wrap cyclic negative phases with positive modulo `((v % n) + n) % n`.
  - Grow entrance seals/badges from `scale(< 1.0)` rather than shrinking from `scale(2.6)` (oversize starting frames widen `320 px` cards horizontally).
  - Set explicit `position: static` on inline thumbnail canvases so global `canvas { position: absolute }` rules never bury copy.
  - Scope SVG `clipPath` IDs deterministically by `(viewSlotRole, entityId)` with `visibility="visible"` inside local `<g>` coordinates so hidden background views never clobber active modal portraits.
  - Never nest `::after` / pseudo-elements inside `:is(...)` (rejected by Chromium), and never place a `border:` shorthand after `border-left-color`.
- **Camera & Gesture Ergonomics**:
  - Apply 2-finger pinch hysteresis + a single-transition latch until finger release/cancel; ignore keyboard auto-repeat on zoom/layer shortcuts.
  - Stamp wheel gesture timestamps with `max(e.timeStamp, performance.now())` (when finite) to absorb compositor queueing jitter.
  - Cancel active camera inspection tweens on pointer drag and operate on the currently rendered angle (not the eased target).
  - Frame overviews using rotation-invariant swept radii while sharing the exact ordered polygon list between rendering and hit-testing.
