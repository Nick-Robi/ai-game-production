# Group 12: UI/UX, Game Design & Production

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **84**.

## UI & UX

### HUD (Heads-Up Display)
- **Plain English**: The always-visible dashboard floating on top of the screen during gameplay—like your health bar, coins, clock, stamina, or mini-map—designed so you can glance at vital info in a fraction of a second without pausing.
- **Aliases**: HUD, status overlay, non-diegetic HUD, player dashboard
- **Common Symptoms**: There's too much clutter covering the screen, I can't see my character; I keep forgetting how many coins / how much time / how much health I have left; The counters jump sideways every time a number changes
- **Example Prompt**: Clean up your on-screen status bar so only the most important info stays in view, sits neatly in the corners without covering your character, stays readable over bright skies or dark rooms, and never jitters when numbers count up.
- **Owning Roles**: `ui_designer`, `ux_researcher`, `systems_designer`
- **Guidance**: Cap unchunked HUD clusters to Cowan's 4 ± 1 limit; anchor to art_director's M0 palette in OKLCH, enforce WCAG 2.2 AA (>= 4.5:1 text, >= 3:1 icons) + APCA Lc >= 60/75 over bright skyboxes and dark interiors via subtle local backplates/outlines, clamp HUD to 16:9 center on 21:9/32:9 ultrawides, use tabular-nums on every live counter, and composite post-tonemap at 150–203 nits Paper-White on HDR displays.
- **Tradeoff**: Persistent chrome reduces world immersion; demote infrequent counters to auto-hide or Diegetic/Spatial UI.
- **Verification**: Play for a minute—can you tell your status at a quick glance?

### Diegetic UI
- **Plain English**: Information built right into physical objects inside the game world that your character can actually see too—like a glowing stamina meter on a backpack, a real mirror compact showing shades, or a shop clock on the wall.
- **Aliases**: in-world UI, physical UI, world-integrated indicator
- **Common Symptoms**: Floating menus and health bars break the cozy immersion—can we show this directly on the object itself?; I want the makeup palette to open like a real physical compact instead of a flat spreadsheet
- **Example Prompt**: Instead of floating a flat box on top of the screen, build the indicator right into the in-world object itself so it feels completely natural—while keeping it crisp and readable from every camera angle.
- **Owning Roles**: `ui_designer`, `ux_researcher`, `systems_designer`
- **Guidance**: Follow Fagerholt & Lorentzon UI Space Taxonomy: attach shader/mesh/world-canvas state indicators directly onto world geometry with lighting-independent contrast floor (>= 3:1 against adjacent material), camera-angle visibility check across min/max orbit, and an accessible non-diegetic fallback (XAG 101/106) when screen size or occlusion shrinks legibility.
- **Tradeoff**: Can be occluded by characters/camera angles or become tiny on 1-ft phones; test across all viewports.
- **Verification**: Test readability across views; Rotate around it and check on a small screen: is it effortless to read?

### Spatial UI
- **Plain English**: Clean labels, speech icons, or markers that hover directly above people or objects in 3D space (characters don't see them, only the player does) so your eyes don't have to dart to the screen corners.
- **Aliases**: world-space UI, 3D floating UI, billboard markers, nameplates, floating damage numbers
- **Common Symptoms**: Put a little name tag or quest bubble right over the NPC's head so I know who wants to talk; I keep missing which chair or box I can click on until I walk right into it; Floating labels overlap into an unreadable pile when three characters stand together
- **Example Prompt**: Place clean floating tags directly above nearby interactable people and objects so you can spot them without looking away from the action, and prevented nearby tags from piling on top of each other.
- **Owning Roles**: `ui_designer`, `ux_researcher`, `systems_designer`
- **Guidance**: Anchor camera-facing world-to-screen projected UI with distance-clamped screen-space sizing (min >= 14–16 px @ 2-ft / >= 26 px @ 10-ft), frustum/edge clamping for offscreen waypoints, occlusion fade (0.35 alpha behind walls), and screen-space overlap repulsion so clustered markers never stack illegibly.
- **Tradeoff**: Too many simultaneous spatial markers create visual snow; cap active nearby tags (<= 4–6) by proximity and gaze cone.
- **Verification**: Walk through a crowded area—do the tags stay readable and uncluttered?

### Meta UI
- **Plain English**: Full-screen atmospheric cues painted directly onto the "camera lens" rather than inside boxes—like frosted edges when freezing, rosy glow when charmed, or soft dimming as bedtime approaches.
- **Aliases**: screen-edge feedback, camera-lens effects, vignette status, blood/frost overlay
- **Common Symptoms**: I want players to feel tired / cold / in danger without staring at another tiny bar; The red edge effect gets in the way of the buttons and feels dizzying
- **Example Prompt**: Add a gentle screen-edge atmospheric effect that lets you feel the character's state without adding another bar—kept clear of the center view and toned down safely for motion comfort.
- **Owning Roles**: `ui_designer`, `ux_researcher`, `systems_designer`
- **Guidance**: Render edge-feathered post-process/canvas overlays strictly outside central 65% focal zone, never relying on hue alone (pair with subtle shape/frost texture + audio/haptic cue), obeying ITU-R BT.1702 (<= 3 Hz flash limit—zero strobe pulses) and Reduce Motion / low-stimulation accessibility toggles (XAG 105).
- **Tradeoff**: Heavy edge vignettes obscure peripheral hazards and HUD corners; keep peripheral alpha capped (<= 0.35–0.50) and render under HUD chrome.
- **Verification**: Trigger the state and see if the mood reads clearly without blocking your view.

### Visual Hierarchy
- **Plain English**: Arranging size, brightness, color, and spacing so your eyes naturally land on the #1 most important thing first, the #2 detail second, and quiet background options last.
- **Aliases**: visual priority, reading order, focal weight, information hierarchy
- **Common Symptoms**: Everything on this screen is screaming for attention at the same time—I don't know where to click first; The Confirm button looks just as plain as Cancel and the helper text; The menu looks flat and boring like a raw spreadsheet
- **Example Prompt**: Reorganize the screen's sizing, contrast, and spacing so the main action stands out immediately, supporting details sit calmly underneath, and decorative borders step back.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Lock 3-tier grayscale value separation first (Refactoring UI): Hero/Primary CTA (highest contrast + weight, max 1 primary CTA per panel), Secondary metadata (mid-contrast), Tertiary chrome/labels (quiet). Enforce max 2 font families, 3 body size steps, Tufte data-ink ratio (whitespace + 1px hairlines instead of nested card-in-card cages), and < 200 ms first-fixation clarity.
- **Tradeoff**: Over-flattening secondary controls hides important cancel/back actions; keep cancel unambiguously legible (>= 4.5:1).
- **Verification**: Record first fixation; Glance at the screen for just one second—does your eye go straight to the main button?

### Affordance & Signifiers
- **Plain English**: Affordance is what an object lets you do (a handle lets you pull, a chair lets you sit); a Signifier is the visible clue telling you how and where to do it (a warm highlight, a subtle button bevel, a sparkle on an interactable drawer).
- **Aliases**: affordances, signifiers, interaction cues, clickable cues, usability cues
- **Common Symptoms**: Players keep clicking on the decorative banner thinking it's a button, and walking right past the actual shop door; How do I make this look obviously clickable / draggable / inspectable without writing a big instruction box?
- **Example Prompt**: Give clickable items clear, consistent visual cues (lift, crisp focus outline, and subtle icon hints) while making non-interactive decorations look calm and flat so nothing tricks you into clicking it.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Pair every interactive surface with consistent multi-channel signifiers (shape + luminance/elevation delta + hover/focus state + cursor/glyph icon—never color alone). Strip interactive styling (button borders, hover lifts, bright accent fills) from purely decorative status badges so non-clickable elements never create false affordances.
- **Tradeoff**: Too many glowing signifiers create visual noise ("yellow paint fatigue"); reserve accent glow for active focal targets.
- **Verification**: Observe first interaction; Hover or tab across the screen—is it immediately obvious what you can interact with?

### Radial Menu
- **Plain English**: A circular wheel of choices (usually 4 to 8 wedges) that pops open around your thumb or cursor so you can flick in a direction to grab a brush, potion, or emote without hunting through lists.
- **Aliases**: action wheel, tool wheel, marking menu, pie menu, quick wheel
- **Common Symptoms**: Switching tools / brushes / items takes way too many clicks through tabs; When I flick the controller stick on the wheel, it jumps to the wrong wedge when I let go!; Empty slots shifted all the other tools around and ruined my muscle memory
- **Example Prompt**: Build a quick circular tool wheel with fixed positions so every tool always lives in the exact same direction for fast muscle memory—and tuned the stick release guard so flicking never accidentally picks the opposite wedge.
- **Owning Roles**: `ui_designer`, `ux_researcher`, `systems_designer`
- **Guidance**: Implement Kurtenbach & Buxton Marking Menu rules: 4–8 wedges at strictly fixed slot angles (never reflowing positions when locked/empty), radial inner deadzone (0.30–0.35), angular sector hysteresis (4°–6°), stick snapback latch (40–60 ms preventing release-rebound mis-selection), plus full KB+M/touch parity (click-to-select & drag-free toggle per WCAG 2.2 SC 2.5.7).
- **Tradeoff**: More than 8 slices shrinks angular width below comfortable stick accuracy; use nested sub-pages or quick trays if > 8 tools exist.
- **Verification**: Hold the wheel button and flick to a few tools—does it grab the right one every time?

### Contextual Prompts
- **Plain English**: Smart little action hints (like [E] Sit at Chair or (A) Open Compact) that pop up right when an action becomes available and automatically swap icons the instant you switch between keyboard, Xbox/PlayStation controller, or touch.
- **Aliases**: button prompts, interact prompts, input glyphs, dynamic keycaps
- **Common Symptoms**: The game says 'Press E' even though I'm playing on an Xbox / PlayStation controller!; I rebound my interact key, and the on-screen hint still shows the old button; On mobile, the prompt still tells me to press a keyboard key instead of letting me tap it
- **Example Prompt**: Ensure the action hints automatically match whatever you're holding—keyboard keys, PlayStation/Xbox icons, or a tappable button on mobile—and immediately update if you change your key bindings.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Resolve prompts dynamically from the active semantic input action map (Steam Input / SDL3 / Unity Input System / Unreal CommonInput)—zero hardcoded key literals! Hot-swap glyph atlases immediately on last-active-device change (KBM <-> Xbox <-> PS <-> Switch <-> Touch tap button) with zero focus loss and 140 ms fade-in without flicker at trigger boundaries (add 0.15 m distance hysteresis).
- **Tradeoff**: Rapid simultaneous stick+mouse noise can cause glyph flicker; debounce device switch by 150–250 ms or magnitude threshold.
- **Verification**: Switch devices and rebind; Switch input devices mid-scene and verify the prompt icon updates cleanly.

### Tooltips
- **Plain English**: Small pop-up info cards that explain what an icon, stat, or item does when you point at or focus it—keeping the main screen tidy while giving details whenever you want them.
- **Aliases**: hover cards, inspect popups, stat callouts, item descriptions
- **Common Symptoms**: I have no idea what these little icons or finishes mean unless I click them and guess; The pop-up info box gets cut off at the right edge of the screen or covers the item I'm looking at; The tooltip says it costs 50 coins, but it actually charged me 75!
- **Example Prompt**: Add clean info pop-ups linked straight to the real game values so they can never show outdated numbers, automatically tuck inside the screen edges, and work on hover, controller focus, and mobile tap.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Bind tooltip values directly to live single-source simulation/catalog constants (eliminating "tooltip lies"), position via viewport-clamped smart flipping (auto-flip left/right/up/down within safe margins, never occluding the trigger target), trigger on hover (250–350 ms open delay, 0 ms switch between siblings) AND controller focus / explicit tap-to-inspect (1-ft touch parity, since touch has no hover).
- **Tradeoff**: Instant hover popups feel jittery during cursor sweeps; delayed hover without controller/touch inspect locks out non-mouse users.
- **Verification**: Inspect items near the bottom-right corner—does the card stay completely inside the screen?

### Micro-interactions
- **Plain English**: Tiny, snappy visual and sound reactions to everyday taps and hovers—a button gently dipping when pressed, a tab indicator sliding cleanly, a coin counter ticking up, or a checkbox giving a crisp spring snap.
- **Aliases**: UI juice, tactile UI polish, hover/press feedback, spring transitions, button feel
- **Common Symptoms**: Clicking buttons feels stiff, dead, and unresponsive—like clicking a PDF; The menu animations take forever and block me from clicking fast; Everything bounces around way too much and makes me dizzy
- **Example Prompt**: Add crisp, instant press and hover reactions so every click feels tactile without ever slowing you down if you tap fast—and turned them gently off when Reduce Motion is enabled.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Apply emil-design-eng + make-interfaces-feel-better rules: acknowledge press within <= 1 frame (<= 50 ms), standardize :active press scale at scale(0.96) (0.96–0.97 band), animate only compositor-friendly transform/opacity/clip-path (140–240 ms ease-out cubic-bezier(0.22, 1, 0.36, 1)), keep all transitions interruptible (never input-locking fast repeat clicks), set 0 motion on 100+/day high-frequency actions, and honor prefers-reduced-motion / in-game Reduce Motion.
- **Tradeoff**: Over-long springs slow down expert players; frequency-gate motion strictly by repetition rate.
- **Verification**: Click around quickly through tabs and buttons: do they feel responsive and snappy?

### Safe Area / Overscan
- **Plain English**: Invisible protective padding around the screen edges so buttons and text never hide behind a phone's camera notch, rounded corners, home-swipe bar, or get cropped off on a living-room TV.
- **Aliases**: safe area, overscan, title-safe margin, notch inset, Dynamic Island inset, edge-to-edge
- **Common Symptoms**: The Back button is stuck right under the iPhone camera island / home bar so I can't tap it; On my TV, the edge of the coin counter is chopped off; Swiping near the bottom edge accidentally minimizes the game on Android
- **Example Prompt**: Push all interactive buttons and counters cleanly inside the screen's safe zone so phone notches, swipe bars, and TV borders can never cut them off, while keeping the background art full-screen.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Inset all interactive HUD and critical text within Screen.safeArea (Unity) / DisplayServer.get_display_safe_area() (Godot) / USafeZone (UE5) / env(safe-area-inset-*) (Web) on mobile (supporting Android 16 mandatory edge-to-edge + iOS Dynamic Island & home indicator), and honor 5% title-safe margins on 10-ft TV/console while letting full-bleed background canvases extend edge-to-edge.
- **Tradeoff**: Inset margins reduce usable screen real estate on compact phones; keep background artwork full-bleed while insetting controls only.
- **Verification**: Check extreme aspect ratios; Check the four corners on phone and TV views—is every button easy to tap and read?

### Responsive Anchoring
- **Plain English**: Pinning every UI panel to smart edges, corners, or centerlines so your menus and HUD automatically rearrange gracefully across square tablets, wide monitors, ultrawides, Steam Deck, and tall phones without stretching or overlapping.
- **Aliases**: UI anchoring, adaptive layout, aspect-ratio scaling, multi-resolution layout, constraint layout
- **Common Symptoms**: Everything looked fine on my monitor, but on a phone or ultrawide screen all the buttons overlapped or floated into the middle of nowhere; Resizing the Mac window squished the icons and pushed the Save button off-screen
- **Example Prompt**: Pin every panel and button using flexible edge and center anchors so the interface reshapes smoothly across phones, laptops, TVs, and ultrawide screens without stretching or colliding.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Author relative anchor presets (RectTransform anchors + CanvasScaler Match Width/Height / Godot Control Anchors + Containers / UE5 CanvasPanel + ScaleBox / CSS Grid+Flex+clamp()), clamp primary gameplay HUD inside 16:9 safe column on 21:9/32:9 ultrawides, switch to thumb-zone ergonomics (>= 44 pt iOS / >= 48 dp Android) on 1-ft viewports, and verify zero overflow across 390×844, 1280×800, 1920×1080, 2560×1080, and 3840×2160.
- **Tradeoff**: Single rigid layouts fail extreme portrait-vs-landscape aspect swings; define breakpoint layout modes (10-ft / 2-ft / 1-ft) sharing one view model.
- **Verification**: Try resizing the game window narrow and wide—does everything stay cleanly aligned?

### Nine-Slice (9-Slice) Scaling
- **Plain English**: A clever trick for stretching ornate button frames or parchment boxes to any size without warping their fancy corners—the 4 corners stay crisp and unstretched while only the flat edges and middle expand.
- **Aliases**: 9-slice, nine-patch, 9-patch, sliced sprite borders, scale-9
- **Common Symptoms**: When we made that button wider for longer text, the rounded corners / gold filigree stretched out ugly and blurry; Every dialogue box size has a different border thickness
- **Example Prompt**: Convert the frame borders to corner-locked scaling so wide buttons, tall modals, and short labels all share the exact same crisp corners and border thickness with zero stretching.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Define exact pixel border insets (left, right, top, bottom) in Unity Sprite Editor (Image.Type.Sliced + pixelsPerUnitMultiplier), Godot NinePatchRect (patch_margin_*), UE5 SlateBrush DrawAs = Box (Margin), or CSS border-image-slice — preserving uniform corner radius and consistent hairline stroke width across arbitrary localized text expansion (+40%).
- **Tradeoff**: Center-tile patterns stretch unless switched to Tiled center mode; decorative asymmetric crests should be separate overlay nodes rather than stretched inside slice margins.
- **Verification**: Compare a tiny button next to a wide dialogue box—do the corners and borders match cleanly?

### Localization (i18n / l10n)
- **Plain English**: Building the game from day one so every piece of text, date, number, and layout can switch smoothly into other languages—handling longer German words, Japanese/Chinese/Korean characters, and right-to-left Arabic without clipping or breaking.
- **Aliases**: i18n, l10n, internationalization, translation, pseudo-localization, RTL
- **Common Symptoms**: When we switched to German / French / Japanese, text spilled out of buttons or turned into blank square boxes; Numbers and plurals look grammatically broken in other languages; We had to edit 50 different screens just to fix one word
- **Example Prompt**: Move all visible text into clean language tables, formatted numbers automatically per region, and stress-test every screen with extra-long stretched text and right-to-left layouts so future translations fit without cutting off or showing missing-character boxes.
- **Owning Roles**: `localization_lead`, `ui_designer`
- **Guidance**: Externalize 100% of user-facing strings to immutable semantic keys (hud./dlg./store.), ban string concatenation in favor of Unicode MessageFormat 2.0 / ICU plural+gender rules and CLDR number/currency formatters, enforce hybrid CJK MSDF subset + dynamic fallback fonts (<= 2–8 MB UI VRAM) with UAX #14 Kinsoku Shori* line-breaking and UAX #9 FSI/PDI BiDi isolates for RTL, and gate every layout in M2 with +40% en-XA and ar-XB pseudo-localization (scripts/narrative_l10n_pipeline.py).
- **Tradeoff**: Allowing +40% text growth requires flexible wrapping containers and slightly more whitespace in English layouts.
- **Verification**: Run expanded and RTL locales; Switch to the test stretched language—do all buttons and labels still fit neatly?

### Accessibility (Colorblind modes, Subtitles, Remapping, Screen Reader)
- **Plain English**: Built-in options that let players with different vision, hearing, motor, or comfort needs enjoy the entire game—clear icons alongside colors, readable speaker-tagged captions, customizable buttons, spoken menu narration, and motion/speed comfort toggles.
- **Aliases**: a11y, colorblind modes, colorblind, color blind, subtitles, captions
- **Common Symptoms**: Players who are colorblind can't tell rare vs common items or safe vs danger zones apart; Subtitles flash by too fast or don't say who is speaking; I can't hold down a button or drag smoothly—can I switch to tap or remap the controls?
- **Example Prompt**: Add full accessibility support: every color cue also has a distinct shape or label, subtitles stay readable with speaker names, every button can be remapped or switched from hold-to-tap, menus can be navigated with zero mouse, and screen-reader narration hooks are wired.
- **Owning Roles**: `ux_researcher`, `ui_designer`, `playtester_accessibility_ergonomist`
- **Guidance**: Enforce normative Microsoft XAGs 101–123, WCAG 2.2 AA (>= 4.5:1 / >= 3:1, SC 2.4.11, 2.5.7 drag-free alternatives, 2.5.8 target size), EU EAA / EN 301 549, and ITU-R BT.1702 (<= 3 Hz) PSE safety: Redundant non-hue signifiers (shape/pattern/badge/text) verified under Protanopia/Deuteranopia/Tritanopia + grayscale; - Speaker-ID + [non-speech] captions (<= 42 CPL, max 2 lines, <= 20 CPS, adjustable backdrop); - Full action remapping + Hold-to-Toggle + 0.42s/0.12s directional repeat + deterministic 2D focus graph (audit-focus-graph); - XAG 106 screen-reader/UI narration hook (Kokoro-82M / OS accessibility tree) + XAG 108 non-judgmental assist sliders.
- **Tradeoff**: Settings menus grow complex unless organized under a dedicated top-level Accessibility preset page surfaced at first boot.
- **Verification**: Complete tasks with alternate inputs and muted sound; Try playing one menu purely with keyboard/controller and muted sound—can you complete everything smoothly?

### Animation Rest-State Hitbox Measurement
- **Plain English**: Waiting until every entrance slide, fade, or bounce animation finishes completely before measuring button sizes, clickable areas, or health bars so automated UI tests never trip over mid-flight motion.
- **Aliases**: animation rest state hitbox, settled ui measurement oracle, pre settlement subpixel flake
- **Common Symptoms**: Automated touch-target tests randomly fail by 0.0001 pixels while buttons are still sliding in; HUD bar tests read the wrong health width mid-animation
- **Example Prompt**: Wait for all UI entrance and tween animations to reach finished rest state before measuring button hitboxes or sampling HUD bar fill ratios.
- **Owning Roles**: `qa_lead`, `autonomous_qa_engineer`, `ui_designer`
- **Guidance**: Gate browser and engine UI assertions on completed animations (element.getAnimations() all playState === finished or explicit ui_settled === true in state metadata) before reading bounding boxes, elementFromPoint hits, or HUD pixel ratios.
- **Tradeoff**: Adds a short deterministic wait or animation-fast-forward step while eliminating sub-pixel mid-tween false failures.
- **Verification**: Assert gameplay_perception.py audit-hud-parity --require-settled fails when running animations are reported and passes once settled.

### Dynamic Negative-Padding Touch Targets
- **Plain English**: Invisibly widening the tappable cushion around compact buttons up to comfortable thumb size on touchscreens—splitting tight gaps evenly between neighbors and clipping cleanly to scroll boxes—then restoring exact bounds on mouse and controller.
- **Aliases**: dynamic negative padding touch target, invisible hit padding expansion, 48dp touch raycast padding
- **Common Symptoms**: Small icons on phones are super hard to tap accurately with a thumb even though they look neat; Expanding hitboxes on mobile broke hover highlights with a mouse on PC
- **Example Prompt**: Expand compact touch controls to >= 48 dp (>= 44 pt iOS) using dynamic negative raycastPadding clipped to scroll masks, restoring exact authored padding on mouse and gamepad.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Grow negative raycastPadding height-before-width into free space (50/50 split between adjacent siblings), clip against parent ScrollRect/RectMask2D bounds, keep press scale >= 0.95 so buttons never shrink off a stationary thumb, and restore authored padding on non-touch schemes.
- **Tradeoff**: Preserves clean compact visual typography on small screens while preventing missed taps and overlapping neighbor hits.
- **Verification**: Measure effective tap bounds across 320x568 and 390x844 viewports verifying >= 44 pt hit rects, zero sibling overlap, and exact mouse restoration.

## Game Design & Systems

### Core Gameplay Loop
- **Plain English**: The fun repeatable heartbeat of your game—the short cycle of action → satisfying feedback → reward → next choice that players happily repeat dozens of times every session.
- **Aliases**: core loop, 30-second loop, micro-loop, primary gameplay loop
- **Common Symptoms**: Players finish one action and then stand around wondering what to do next; The game has lots of side features, but the main minute-to-minute activity isn't grabbing people; It takes 10 minutes of chores before you get to do the fun part
- **Example Prompt**: Tighten the main repeatable activity so each action pays off right away and naturally invites the next step without awkward dead air.
- **Owning Roles**: `systems_designer`, `game_director`
- **Guidance**: Model via MDA + DDE (systems_designer): lock the atomic 30-second verb loop (intent -> action -> immediate multisensory feedback -> tangible world/progression delta -> obvious next invitation), strip extraneous friction between beats, and validate unaided second-cycle re-engagement in M3a First Playable before building outer features.
- **Tradeoff**: Over-compressing loops removes breathing room; pair tight micro-loops with meaningful session pacing (#21).
- **Verification**: Observe unaided second cycle; Play through two full cycles in a row—does finishing one immediately make you want to start the next?

### Meta-Loop
- **Plain English**: The bigger-picture journey connecting separate play sessions—like unlocking new tools, restoring your shop over weeks, building villager friendships, or expanding your collection so each day feels meaningful.
- **Aliases**: meta loop, macro-loop, metagame, long-term progression loop
- **Common Symptoms**: The main activity is fun once, but there's no reason to come back tomorrow; What I earn during a round doesn't actually change my long-term choices; The long-term unlocks feel like a tedious grind instead of exciting goals
- **Example Prompt**: Connect what you earn in each session to visible multi-day goals—like shop upgrades, new unlocks, and evolving relationships—so every play session leaves a lasting mark.
- **Owning Roles**: `systems_designer`, `game_director`
- **Guidance**: Wire session outputs cleanly into D1 / D7 / D30 macro-goals (systems_designer + economy_designer), ensuring at least 2 visible parallel horizons (short 15-min milestone + multi-day aspirational unlock), smooth T(n) = C(n)/I(n) time-to-upgrade pacing, and clean zero-spend earnability (PRODUCTION.md).
- **Tradeoff**: Over-dominant extrinsic meta-loops can make the core loop feel like a chore ("reward displacement"); keep the core verb intrinsically satisfying.
- **Verification**: Trace progress across sessions; Finish a session and check your next milestone: do you feel excited about what you're working toward next?

### Risk-Reward Curve
- **Plain English**: Balancing danger or effort against payoff—safe paths give steady modest rewards, while bold gambles or harder techniques offer bigger payoffs if you pull them off.
- **Aliases**: risk vs reward, risk-reward tradeoff, push your luck
- **Common Symptoms**: Everyone just plays super safely and ignores the exciting high-skill moves because they aren't worth the risk; There's one obvious cheesy trick that pays way more than anything else
- **Example Prompt**: Tune the payoffs so taking a bolder creative or tactical risk genuinely rewards you more than playing it strictly safe, without punishing mistakes unfairly.
- **Owning Roles**: `systems_designer`, `game_director`
- **Guidance**: Model expected value ($EV = P(\text{success}) \cdot R - P(\text{fail}) \cdot C$) across safe vs risky strategies (systems_designer + economy_designer); ensure strictly positive skill-scaled marginal upside without letting reckless RNG gambling dominate skilled play, and verify zero dominant 1-verb cheese via Monte Carlo sweeps.
- **Tradeoff**: Punishing failure too harshly drives players back to boring safe grinding; telegraph stakes clearly before commitment.
- **Verification**: Compare expected returns; Try both the safe approach and the ambitious approach—does the extra reward feel worth the leap?

### Difficulty Curve
- **Plain English**: How challenge ramps up over time—starting gentle while you learn the ropes, gradually asking more skill as you get comfortable, and avoiding sudden brick-wall spikes or long boring stretches.
- **Aliases**: challenge curve, difficulty progression, difficulty spike
- **Common Symptoms**: Level 3 suddenly turns into an impossible brick wall out of nowhere!; The first two hours are so easy I'm falling asleep, or the very first mission crushes new players
- **Example Prompt**: Smooth out the challenge ramp so early moments teach one idea cleanly, mid-game builds steadily, and sudden unfair difficulty spikes are eliminated (with optional comfort assists available anytime).
- **Owning Roles**: `systems_designer`, `game_director`
- **Guidance**: Decompose encounters via Ubisoft Rational Design atomic parameters (timing_ms, range_m, simultaneous_threats, input_chord) onto weighted difficulty matrices (systems_designer + level_designer), keeping challenge inside Csikszentmihalyi's Flow Channel and tracking retries-per-encounter telemetry (telemetry_analyst) alongside optional non-judgmental XAG 108 Assist sliders.
- **Tradeoff**: A flatly smooth monotonic climb causes fatigue; modulate the overall upward trend with a Sawtooth Wave (#21).
- **Verification**: Track retries per encounter; Play across three consecutive stages—does each step feel like a fair step up?

### Rubber-Banding
- **Plain English**: (Design meaning) Secretly giving trailing racers/opponents a boost—or slowing the leader down—so matches stay close to the finish line. (Network meaning) Characters snapping backward online due to lag corrections.
- **Aliases**: adaptive difficulty, catch-up AI, DDA
- **Common Symptoms**: If I fall behind early, it's hopeless—or the computer cheats and rockets past me on the final lap no matter how perfectly I drive!; Leading by miles gets boring while falling behind feels impossible to recover from
- **Example Prompt**: Replace unfair AI speed-cheating with fair, visible catch-up mechanics so close finishes feel earned rather than rigged.
- **Owning Roles**: `systems_designer`, `game_director`
- **Guidance**: Enforce context disambiguation (game_knowledge.py _context()): route racing/difficulty/AI cues to systems_designer (Rubber-banding (difficulty)), online/ping/wifi cues to netcode_backend_engineer (Rubber-banding (network)). For design DDA: reject opaque AI speed-cheats that punish mastery and reward sandbagging; prefer transparent catch-up mechanics (drafting/slipstream, bounded encounter director caps, last-HP mercy gates, or explicit player-chosen XAG 108 assists).
- **Tradeoff**: Strong catch-up creates dramatic finishes for casual party play but alienates mastery-driven players if it feels rigged.
- **Verification**: Compare results at fixed skill; Play one round aggressively and one round from behind—does winning feel genuinely earned?

### Pacing (Sawtooth Wave: Tension & Release)
- **Plain English**: Varying the emotional energy like rising-and-falling waves—building tension toward an exciting peak, then giving players a calm breather to enjoy their reward before climbing slightly higher next time—so excitement never turns into exhaustion.
- **Aliases**: sawtooth wave, tension and release, intensity curve, pacing curve, Kishotenketsu, breather beats
- **Common Symptoms**: The game is nonstop chaos from start to finish and I'm exhausted after 10 minutes; There's no buildup or payoff—everything just stays at one flat energy level
- **Example Prompt**: Shape the flow into clear tension-and-release waves: after each intense challenge or milestone, you now get a brief calm breather to savor the payoff before the next bigger beat builds.
- **Owning Roles**: `systems_designer`, `game_director`
- **Guidance**: Structure level and campaign cadence using Valve AI Director Sawtooth Waves (build → peak → decompression refuge → higher build) paired with Nintendo 4-beat Kishōtenketsu (Ki safe intro → Shō develop → Ten twist → Ketsu payoff) across level_designer, systems_designer, narrative_designer, and audio_director (adaptive music breathers).
- **Tradeoff**: Too-long breather stretches feel like dead pacing; anchor quiet beats with cozy/tactile micro-rewards or narrative payoffs.
- **Verification**: Track retries per encounter; Play a 10-minute stretch—does the rhythm feel engaging rather than exhausting or flat?

### Emergent Gameplay
- **Plain English**: Cool, surprising situations that happen naturally when simple game rules interact in unexpected ways—letting players invent clever solutions the creators never had to script one by one.
- **Aliases**: emergence, unscripted play, creative solutions, sandbox moments
- **Common Symptoms**: Every puzzle or encounter only has one rigid scripted answer—it feels like I'm on rails; I want players to be able to combine tools/items in clever ways and surprise themselves
- **Example Prompt**: Instead of locking puzzles to one scripted answer, connect the underlying world rules so tools and elements react consistently everywhere—meaning creative player combinations actually work.
- **Owning Roles**: `systems_designer`, `game_director`
- **Guidance**: Build orthogonal rule interactions (systems_designer "Chemistry Engine" / multiplicative N × M state tags) rather than brittle one-off if (item == X && target == Y) scripts, and validate with playtester_chaos_breaker + autonomous_qa_engineer that emergent combos stay fun without causing progression soft-locks or economy dupes.
- **Tradeoff**: Higher playtest/edge-case surface area; enforce hard progression and invariant guards so cleverness can't break quests.
- **Verification**: Find two viable solutions; Try solving the situation two completely different ways and see if both respond naturally!

### Systemic Design
- **Plain English**: Designing a game around consistent, shared rules (like weather making roads wet, wet making cloth darker, time-of-day shifting NPC routines) so the whole world responds cohesively instead of faking one-off moments.
- **Aliases**: interacting systems, chemistry engine, rule-driven world, simulation-first design
- **Common Symptoms**: All our features feel like separate mini-games that ignore each other; When it rains or I give a villager a makeover, nobody else in the village seems to notice or react
- **Example Prompt**: Connect the game's systems to one shared world state so changes ripple naturally across the game—weather, schedules, dialogue, and visuals all react to the same reality.
- **Owning Roles**: `systems_designer`, `game_director`
- **Guidance**: Share canonical world-state buses/facts (time_of_day, weather, character_look_v3, relationship_tier, surface_tag) across gameplay, AI/barks (RuleDB), audio, and visuals (systems_designer + game_programmer + narrative_designer) with deterministic fixed-tick evaluation and reversible state inspection.
- **Tradeoff**: Cross-system coupling can create unexpected cascades; guard every cross-system write with explicit invariants and automated regression replays.
- **Verification**: Replay interactions in reverse order; Trigger a change in one system and watch the village respond—does the world feel more alive and connected?

### Procedural Content Generation (PCG)
- **Plain English**: Teaching the computer smart design rules so it can automatically generate fresh maps, foliage, quests, or layouts from a repeatable "seed number"—giving endless variety while guaranteeing every layout is playable.
- **Aliases**: PCG, procedural generation, seeded levels, random dungeons, procedural placement
- **Common Symptoms**: Every run feels identical—can the maps/encounters rearrange themselves freshly each time?; The randomly generated map trapped me in a room with no exit or spawned an impossible jump!; I want players to be able to share a map code and get the exact same layout
- **Example Prompt**: Build a rule-guided layout generator using repeatable seed codes and tested it across 1,000 generated variations automatically to guarantee zero dead-ends or impossible jumps while keeping every run fresh.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `level_designer`, `environment_artist`
- **Guidance**: Implement deterministic cross-platform seeded RNG (PCG32/Xoshiro256**/SplitMix64 keyed by hash(world_seed, chunk, subsystem)) paired with Dormans Mission-before-Space lock-key DAGs, Bridson Poisson-Disc clearance spacing (>= 1.2–3.0 m), and a mandatory >= 1,000-seed automated BFS/NavMesh solvability + statistical diversity sweep (scripts/engine_qa_pipeline.py audit-pcg).
- **Tradeoff**: Pure randomness creates bland "oatmeal" layouts; blend handcrafted hero set-pieces with constrained procedural connectors.
- **Verification**: Compare seeded layouts for overlap; Try three new seeds—do they feel varied yet consistently fair and readable?

### Wave Function Collapse (WFC)
- **Plain English**: A smart puzzle-piece generator that looks at how your hand-crafted tiles connect (roads meet roads, walls meet corners, coastlines meet water) and fills out an entire map where every single seam snaps together cleanly.
- **Aliases**: WFC, constraint-based tile generation, adjacency solver
- **Common Symptoms**: Randomly placed rooms and roads don't line up—streets dead-end into solid walls and cliffs float in midair; Can we generate whole villages/dungeons automatically from a small set of matching modular pieces?
- **Example Prompt**: Set up a puzzle-piece matching generator so every generated path, wall, and corner snaps cleanly to its neighbors with zero broken seams, and automatically retries if a layout ever paints itself into a corner.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `level_designer`
- **Guidance**: Use pinned tools/gamedev-ecosystem/WaveFunctionCollapse (MIT) or MarkovJunior (MIT) with explicit socket-adjacency tables, weighted tile frequency caps (preventing boring flat spam), deterministic backtracking/chunk-retry on contradiction states, and post-collapse engine_qa_pipeline.py audit-pcg start-to-exit reachability + corridor_width >= 2 * agent_radius validation.
- **Tradeoff**: Over-constrained socket rules trigger frequent contradictions; budget bounded retries and seed fallback cleanly.
- **Verification**: Walk across a generated map—do all roads and walls connect cleanly?

### Metroidvania Gating
- **Plain English**: Letting you spot intriguing closed doors, high ledges, or locked areas early on that you can't reach yet—until you unlock a new tool, skill, or key later and excitedly loop back to open them.
- **Aliases**: ability gating, key-and-lock progression, backtracking gates, utility gating
- **Common Symptoms**: Players keep walking into a closed area with no clue why they can't get through yet, or they get permanently trapped behind a one-way gate!; I want unlocking a new tool or ability to open up cool secrets in places you already visited
- **Example Prompt**: Map out your unlockable gates so players spot intriguing blocked paths early with clear visual hints, earn the right tool before needing it, and can never accidentally lock themselves out.
- **Owning Roles**: `level_designer`, `systems_designer`
- **Guidance**: Encode progression as a formal lock-and-key directed acyclic graph (DAG) (level_designer + systems_designer): verify every key/ability lies strictly upstream of its required gate (0 circular deadlocks or key-behind-its-own-door softlocks), pair every gate with an unmistakable visual signifier matching the unlocking ability, and test reverse backtracking + playtester_chaos_breaker sequence-break resilience.
- **Tradeoff**: Excessive backtracking without shortcuts/fast-travel feels tedious; place unlockable loop-back shortcuts and map gate-markers.
- **Verification**: Check a locked gate before and after unlocking the tool—does the hint make it obvious what to come back with?

### Chokepoints
- **Plain English**: Narrow passages (like a bridge, doorway, or alley) that funnel everyone through one tight space—great for building dramatic holdout tension, or bad if players/NPCs accidentally clog and get stuck on each other.
- **Aliases**: bottlenecks, funnel lanes, narrow pinch points
- **Common Symptoms**: NPCs and enemies pile up in doorways and block me from walking through!; The battle arena feels chaotic with no natural place to defend, or too narrow with zero flanking room
- **Example Prompt**: Adjust doorway and corridor widths so characters never jam against each other, while keeping intentional pinch points paired with side routes so you always have room to maneuver.
- **Owning Roles**: `level_designer`, `systems_designer`
- **Guidance**: Enforce Recast/Detour clearance minimums (level_designer): >= 1.2 m single-agent doorway (> 2 * agentRadius), 1.6–2.0 m two-agent pass corridor, >= 3.0 m combat arteries; pair intentional tactical chokepoints with figure-8 / 3-lane flanking bypasses so combat doesn't collapse into frustrating stalemate spam, and wire RVO2/crowd avoidance (gameplay_ai_pcg_engineer).
- **Tradeoff**: Eliminating all narrowings removes spatial contrast; alternate tight Refuge thresholds with wide Prospect arenas.
- **Verification**: Walk through the narrowest doorways with NPCs nearby—does everyone glide past without getting stuck?

### Sightlines
- **Plain English**: Careful placement of buildings, arches, and clearings so the instant you step into a room or turn a corner, your eye immediately catches the big landmark or destination ahead without needing a glowing arrow.
- **Aliases**: lines of sight, visual framing, entry vista, landmark framing, prospect and refuge
- **Common Symptoms**: Players keep getting lost and walking in circles unless I plaster huge quest arrows all over the screen; You walk out of the train station and just stare at a blank wall instead of seeing the town
- **Example Prompt**: Open up the view right as you step into each area so the main landmark or doorway sits straight in front of you—no big floating arrow required.
- **Owning Roles**: `level_designer`, `systems_designer`
- **Guidance**: Apply Kevin Lynch & Prospect-Refuge framing (level_designer): frame primary destination Landmarks / Weenies inside the 60°–90° entry camera cone within the first 3 s of threshold entry; break long flat corridors with alternating sightline shields (also aiding occlusion culling/streaming seams); pass the "Zero-HUD, Flat-Lit" greybox wayfinding test before handing off to environment_artist.
- **Tradeoff**: Unbroken ultra-long sightlines expose draw-call/LOD pop-in; pair framed vistas with mid-ground occlusion bends.
- **Verification**: Track unaided arrivals; Turn off HUD markers and walk out of the starting doorway: can you spot where to go within three seconds?

### Leading Lines
- **Plain English**: Natural visual paths built into the scenery—cobblestone lanes, strung lanterns, fence rows, flower beds, or carpet runners—that gently pull your eye straight toward where you should look or walk next.
- **Aliases**: guiding lines, visual breadcrumbs, architectural flow lines
- **Common Symptoms**: The courtyard feels aimless—players don't naturally notice the side path leading to the parlour; How do I subtly guide players toward the door without putting ugly neon arrows everywhere?
- **Example Prompt**: Align the cobblestones, lantern strings, and warm light pools so they subtly draw your eye right toward the entrance without using any UI arrows.
- **Owning Roles**: `level_designer`, `systems_designer`
- **Guidance**: Coordinate level_designer + environment_artist + art_director to compose converging floor trims, lantern/lighting pools, railing angles, and value-contrast paths pointing into critical thresholds while keeping distracting non-playable alleys visually quieter (lower contrast/saturation).
- **Tradeoff**: Over-obvious linear tracks make exploration feel artificial; soften secondary discovery trails into subtle partial cues.
- **Verification**: Enter the square naturally without checking the map—does your attention drift straight down the path?

### Environmental Storytelling
- **Plain English**: Telling a room's or character's backstory through lived-in props and details instead of long walls of text—like dusty moving boxes and an old hand-brace on a workbench telling you the previous shopkeeper's hands grew stiff.
- **Aliases**: world storytelling, show don't tell, visual lore, indexical storytelling
- **Common Symptoms**: There's way too much reading and exposition—I want players to just feel the history of this place by looking around; The rooms look sterile like an empty furniture showroom instead of lived-in
- **Example Prompt**: Trim exposition text and place lived-in clues directly in the scene so the room tells its own story at a glance.
- **Owning Roles**: `level_designer`, `systems_designer`, `narrative_designer`
- **Guidance**: Follow Worch & Smith indexical storytelling (narrative_designer + level_designer + environment_artist): anchor 3–5 intentional storytelling vignettes per key space (subject to PRODUCTION.md Autonomy Mode & owner creative seed), replacing "push" lore walls with "pull" spatial details readable at gameplay camera distance while preserving collision clearances (-colonly/UCX_).
- **Tradeoff**: Subtle details can be missed by fast players; never hide mandatory progression instructions purely in decorative props.
- **Verification**: Ask players to infer events; Look around the space for 15 seconds without reading any menus—can you tell who lived here and what happened?

### Onboarding / FTUE (First-Time User Experience)
- **Plain English**: A brand-new player's very first 5 to 15 minutes—introducing one core action at a time through safe hands-on play so newcomers feel confident and hooked instead of buried under pop-up manuals.
- **Aliases**: onboarding, FTUE, first-time user experience, first 5 minutes, tutorial flow
- **Common Symptoms**: New players get confused in the first 5 minutes and quit before reaching the fun part; Nobody reads my 6-screen tutorial pop-up—they just mash Close and then get lost
- **Example Prompt**: Replace upfront instruction walls with a gentle hands-on opening that teaches one action at a time right inside the moment so newcomers immediately get to play.
- **Owning Roles**: `systems_designer`, `game_director`, `ux_researcher`
- **Guidance**: Apply Hodent Gamer's Brain + Sweller Cognitive Load + Cowan 4 ± 1 (ux_researcher + systems_designer): teach one verb per beat via safe hands-on practice ("teach by doing"), eliminate upfront text walls, target <= 3.5 min time-to-first-core-verb, instrument per-step FTUE drop-off funnels (telemetry_analyst), and pre-screen strictly isolated with playtester_casual_newcomer (spoiler_docs_consulted: []) before real human RITE (>= 85% unassisted completion, SUS >= 78).
- **Tradeoff**: Heavy hand-holding annoys returning/experienced players; allow clean skip/fast-track on secondary hints while keeping core beats playable.
- **Verification**: Measure unaided first success; Hand the game to someone fresh (or start a clean save)—do they naturally figure out the first core action within a few minutes?

### Skill Ceiling vs. Skill Floor
- **Plain English**: Skill Floor is how easy it is for a beginner to start having fun right away; Skill Ceiling is how deep and rewarding the game stays after 50 hours for experts who master advanced combos, timing, or creative expression.
- **Aliases**: skill floor, skill ceiling, easy to learn hard to master, mastery depth
- **Common Symptoms**: Beginners keep failing on the basics and feel frustrated; After an hour I've seen every trick and there's nothing deeper to master; I want it super welcoming for casual players, yet deeply expressive for perfectionists
- **Example Prompt**: Keep the basics super welcoming so newcomers succeed right away, while adding deeper layers and subtler rewards for players who want to master every detail.
- **Owning Roles**: `systems_designer`, `game_director`
- **Guidance**: Separate low-floor accessibility (generous input forgiveness, XAG 108 assists, forgiving baseline success thresholds) from high-ceiling mastery (systems_designer: cancel windows, layered expression depth, optional precision bonuses, mastery rank tiers), verified via playtester_casual_newcomer (floor check) AND playtester_genre_savant (ceiling & benchmark comp check) in paired audits.
- **Tradeoff**: Raising ceiling via hidden obscure mechanics alienates casuals; make advanced techniques discoverable through natural experimentation.
- **Verification**: Plot expert and beginner errors; Try playing casually first and then trying for a perfectionist run—does it feel rewarding at both levels?

### Power Creep
- **Plain English**: When newer updates, characters, or items keep getting stronger than older ones, quietly making early favorites feel useless and turning old challenges into pushovers.
- **Aliases**: stat inflation, obsolete old items, balance drift
- **Common Symptoms**: Every new item we add makes all the starter gear totally pointless; Late-game numbers got so huge that early challenges are completely broken
- **Example Prompt**: Balance the new items as distinct creative alternatives with their own strengths rather than strictly stronger upgrades, so your earlier favorites stay fun and useful.
- **Owning Roles**: `economy_designer`, `systems_designer`
- **Guidance**: Enforce horizontal power budgets (economy_designer + systems_designer): define fixed normalized item-budget envelopes (sidegrades via distinct utility/synergy/aesthetic niches rather than strictly higher scalar stats), audit new additions against historical power baselines in economy_systems_harness.py audit-economy, and cap multiplicative stacking.
- **Tradeoff**: Players still want new releases to feel exciting; differentiate new items via novel playstyles, synergies, or unique visual finishes rather than raw number inflation.
- **Verification**: Compare an early item with a newer unlock—does each still have a clear reason to shine?

### Economy Sinks & Faucets
- **Plain English**: Faucets are every way players earn coins or items (jobs, harvests, quests); Sinks are every way players spend them (decor, seeds, outfits, crafting). Balancing the two keeps coins feeling rewarding—never starving beginners or piling up uselessly for veterans.
- **Aliases**: faucets and sinks, currency balance, virtual economy, inflation control, gold sink
- **Common Symptoms**: Players run out of money immediately and feel forced to grind forever; After a week, players have 500,000 coins and nothing meaningful left to spend them on; Wait—if I buy X, craft Y, and sell it back, I make infinite free money!
- **Example Prompt**: Balance how fast you earn coins against meaningful things to spend them on—keeping early purchases comfortable, giving long-term players fun aspirational goals, and closing any accidental infinite-money loopholes.
- **Owning Roles**: `economy_designer`, `systems_designer`
- **Guidance**: Model Fisher MV = PQ (economy_designer): pair scaling faucets with proportional/progressive sinks targeting a steady-state Net Faucet/Sink ratio of 0.95–1.05, strictly isolate Earned vs Premium vs Mastery currencies, run integer-weight math (zero float drift), and verify 0 positive-sum buy -> craft -> sell arbitrage cycles + Markov pity parity (< 1.5% error) + smooth T(n) = C(n)/I(n) via scripts/economy_systems_harness.py audit-economy and markov-pity. Escalate any real-money pricing or EU CPC virtual-currency changes to owner + policy_analyst.
- **Tradeoff**: Flat sinks crush new players while failing to drain wealthy veterans; scale optional prestige/cosmetic/decor sinks proportionally.
- **Verification**: Play through a few days of earning and spending—do rewards feel steady and worthwhile?

### Two-Write Pending-Marker Offline Purchase Probe
- **Plain English**: Testing that the save file is truly writable and recording a safe pending-receipt bookmark before charging the player—then locking duplicate charges across crashes and starting new perks strictly from the current cycle onward.
- **Aliases**: two write pending marker purchase, offline iap crash window probe, non retroactive entitlement anchor
- **Common Symptoms**: What if the phone crashes right after a player pays offline before the save file updates?; Buying a bonus pack halfway through a day accidentally paid out rewards for past hours
- **Example Prompt**: Protect client-first offline purchases with a two-write grant-neutral persistence probe, a pending-marker crash lock, literal true provider checks, and non-retroactive cycle timestamps.
- **Owning Roles**: `account_engineer`, `economy_designer`, `security_engineer`
- **Guidance**: Before invoking billing, verify save writability by rewriting prior bytes then staging a zero-grant pending item marker; accept only synchronous literal true/{ok:true} results (rejecting thenables), block duplicate grants/charges across crash reload, and anchor entitlements to the completed cycle index.
- **Tradeoff**: Adds two fast local writes before checkout while preventing lost purchases, double charges, corrupt-save overwrites, and retroactive payout exploits.
- **Verification**: Simulate crashes before callback, after provider debit, and on corrupt saves, asserting zero double charges, zero lost grants, and zero retroactive payouts.

## Production

### Vertical Slice
- **Plain English**: One short, playable chunk of the game (usually 10–20 minutes) built all the way to final shippable quality—real art, UI, audio, saves, and feel—proving the whole game works before building the rest of the content.
- **Aliases**: M3b, shippable sample, first playable showcase
- **Common Symptoms**: We have 20 half-finished areas, none of which look or feel like the real finished game yet; Before we spend months building the whole world, let's make one short section look, sound, and play like a finished release
- **Example Prompt**: Lock one focused 15-minute vertical slice through shippable art, feel, audio, accessibility, and atomic saves to validate the quality bar before scaling full content production.
- **Owning Roles**: `game_director`, `systems_designer`, `release_engineer`
- **Guidance**: Anchor to M3b Stage-Gate (game_director): lock 1 representative slice exercising all core systems + the "boring 10%" (boot/PSO warm-up, pause/remap/accessibility, atomic save/reload, -24/-18 LKFS audio, WCAG 2.2 AA UI), run full 5-playtester panel (engine_qa_pipeline.py audit-playtest --require-full-panel), measure real unit production cost per asset/scene to ground M4 budget math (Budget >= Unit Cost * Count + 20%).
- **Tradeoff**: Polishing a slice early feels slower than greyboxing lots of rooms, but prevents catastrophic mid-production rework.
- **Verification**: Play through the full 15-minute vertical slice end-to-end (boot, controls, audio, HUD, pause/remap, atomic save/reload) and verify all M3b quality gates pass.

### Greybox / Whitebox
- **Plain English**: Building a playable level first out of simple untextured geometric blocks (like LEGO bricks) so you can test walking distances, room sizes, camera angles, and fun before spending weeks painting fancy 3D buildings.
- **Aliases**: blockout, graybox, whitebox, metric gym, primitive blockout, Clay/Greybox/Whitebox (Blockout)
- **Common Symptoms**: We spent days making gorgeous 3D buildings, and now the hallway feels too tight and the camera gets stuck!; Can we quickly test how this neighborhood feels to walk through before making final art?
- **Example Prompt**: Build a quick simple-block layout of the space so we can walk through it right now and check room sizes, sightlines, and flow before spending time on final 3D art.
- **Owning Roles**: `level_designer`, `game_director`
- **Guidance**: Enforce level_designer Metric Gym & Greybox First: build 0.25–4 m grid CSG/ProBuilder/Sculta (formerly Forma)/TrenchBroom blockouts color-coded by spatial function (floor, climbable, cover, objective, boundary), prove 100% NavMesh reachability (audit-pcg) and 3-second zero-HUD sightlines, and freeze immutable collision envelopes (-colonly/UCX_) before environment_artist starts final art dressing. (Cross-referenced with Group 5.)
- **Tradeoff**: Untextured blocks look stark to non-coders; explain upfront that proportions and fun come before paint.
- **Verification**: Walk around the blockout—do the hallways and distances feel comfortable?

### Prototype
- **Plain English**: A fast, rough, throwaway experiment built to answer one big risky question quickly ("Is painting makeup in 3D actually fun?") without wasting time on polish, menus, or final art.
- **Aliases**: technical spike, playable proof of concept, toy prototype, M1/M2 proof
- **Common Symptoms**: Before we commit to this whole mechanic, let's test the rough idea as fast as possible to see if it's even fun; Don't make it pretty yet—just prove whether the idea works
- **Example Prompt**: Build a fast, rough playable test focused purely on proving whether this mechanic feels good—ignoring final polish for now.
- **Owning Roles**: `game_director`, `systems_designer`, `release_engineer`
- **Guidance**: Run M1/M2 time-boxed spike (game_director + systems_designer + game_programmer) with a single falsifiable hypothesis, explicit pass/fail exit metrics, and strict quarantine from production debt (never ship prototype spaghetti without deliberate clean-room rewrite/refinement if accepted).
- **Tradeoff**: Keeping messy prototype code silently in main creates long-term stability debt; explicitly decide Keep & Harden vs Discard & Rewrite after review.
- **Verification**: Try it for two minutes: does the core idea spark joy, or should we tweak/drop it before investing more?

### Pre-Alpha / Alpha / Beta / Gold Master
- **Plain English**: The four classic rungs of finishing a game: - Pre-Alpha (M1–M3): Proving the core game & Vertical Slice work. - Alpha (M5): All major features and playable start-to-finish flow exist (still polishing art & squashing bugs). - Beta (M6): Content and text are locked; focus is strictly bug-fixing, translation QA, performance, and store certification. - Gold Master / RC (M6–M7): The final signed, verified build ready to ship to players.
- **Aliases**: production milestones, release stages, Alpha, Beta, ZBB, Gold Master
- **Common Symptoms**: How close are we actually to launching? What should we be working on right now vs later?; Should we still be adding new mechanics right now, or only fixing bugs?
- **Example Prompt**: Map the current milestone explicitly to the M0–M7 stage-gate checklist, locking in-scope deliverables and parking out-of-scope additions until the current gate is green.
- **Owning Roles**: `game_director`, `release_engineer`
- **Guidance**: Map cleanly to studio Stage-Gates (M0–M7 in PRODUCTION.md & studio/done_contract.json), verified deterministically via scripts/done_contract.py evaluate (>= 9.0/10) and scripts/engine_qa_pipeline.py audit-gate: enforce Zero-Bug Bounce (ZBB: 0 S0/S1) at M5, Content/String Freeze + T-4w Pre-Cert (TRC/XR/Lotcheck/Store) at M6, and Single-Binary Promotion from 1 pinned Git SHA (release_engineer).
- **Tradeoff**: Adding new features during Beta blows up localization, QA, and cert timelines; gate stage transitions with Default-FAIL evidence.
- **Verification**: Run scripts/done_contract.py evaluate against the current M0–M7 stage criteria and verify every milestone exit gate scores >= 9.0 before advancing.

### Feature-Complete
- **Plain English**: The milestone where every planned mechanic and screen works end-to-end—no brand-new gameplay systems get added afterward, so the team can concentrate purely on content polish, balance, and fixing bugs.
- **Aliases**: feature lock, code freeze, system lock
- **Common Symptoms**: When do we stop adding new mechanics and just focus on polishing what we have?; Every time we add one more 'small feature', three old features break right before testing
- **Example Prompt**: Verify every planned core system is playable end-to-end and lock new feature additions so remaining effort focuses on content polish, balance, and bug fixing.
- **Owning Roles**: `game_director`, `release_engineer`
- **Guidance**: Enforce game_director M5 Feature Lock: tag all planned systems in done_contract.json, route any late feature request through explicit Design Razor + Cut Order trade-off (requires owner sign-off and cutting an equal-cost item or moving to post-launch LiveOps), and shift CI to stabilization/regression gating (qa_lead, ci_expert).
- **Tradeoff**: Hard feature lock requires saying "save that great idea for Patch 1.1" so 1.0 actually ships cleanly.
- **Verification**: From here forward we won't add new mechanics to this release—instead we'll polish the feel, finish content, and squash bugs, saving new ideas safely for a future update.

### Scope Creep
- **Plain English**: The sneaky habit of adding "just one more cool idea" over and over until a focused, finishable game swells into an overwhelming project that never ships.
- **Aliases**: feature bloat, mission drift, unplanned expansion
- **Common Symptoms**: Ooh, what if we also add fishing, housing multiplayer, a rhythm mini-game, and 12 more towns right now?; We keep working hard every week, yet the finish line keeps moving farther away
- **Example Prompt**: Filter every mid-production feature request through the Design Razor in PRODUCTION.md, parking non-essential ideas in a post-launch backlog to protect the ship date.
- **Owning Roles**: `game_director`, `release_engineer`
- **Guidance**: Trigger game_director's Design Razor (single binary filter question in PRODUCTION.md) + Cut Order + M4 Unit-Cost capacity check (Budget >= Unit Cost * Count + 20%). Present owner with an explicit trade-off card whenever an off-pillar request arrives: (A) Defer to post-launch backlog, (B) Swap out an equal-cost item from current scope, or (C) Explicitly expand timeline/budget.
- **Tradeoff**: Guarding scope feels restrictive in brainstorming moments, so capture great off-scope ideas visibly in a "Post-Launch / Future Update" parking lot rather than rejecting them harshly.
- **Verification**: To keep the core game sharp, would you like me to (1) park it cleanly for a post-launch update, or (2) swap it in by cutting another lower-priority item?

### LiveOps
- **Plain English**: Keeping a launched game fresh and healthy over time—running seasonal events, rotating featured items, tuning balance gently, and watching stability dashboards without forcing players to re-download the whole game every week.
- **Aliases**: live operations, seasonal events, content cadence, live service
- **Common Symptoms**: How do we run seasonal festivals, new cosmetics, or rotating banners after launch without breaking everyone's saves?; I want a way to instantly pause a buggy event or banner without waiting a week for App Store review
- **Example Prompt**: Set up safe live-update plumbing—so you can rotate seasonal events cleanly on schedule, download tiny updates instead of huge patches, and flip an instant emergency pause switch if anything ever misbehaves, all while protecting player saves.
- **Owning Roles**: `game_director`, `release_engineer`
- **Guidance**: Coordinate game_director + release_engineer + economy_designer + telemetry_analyst + account_engineer (M7): bank N+1/N+2 content patches on fixed cadence (e.g., 42-day cycles), enforce server-authoritative Remote Config / Feature Flags / Kill Switches (< 5 min emergency disable), small delta OTA updates (<= 150 MB), >= 99.5% crash-free canary circuit-breakers (1% -> 5% -> 25% -> 100%), and Net Faucet/Sink (0.95–1.05) + SRM telemetry guardrails. Escalate monetization/event pricing to owner + policy_analyst.
- **Tradeoff**: LiveOps requires durable backend uptime, content throughput, and strict save backward-compatibility (N -> N-1).
- **Verification**: Toggle a live event schedule and emergency kill-switch in staging and verify hot-config updates apply cleanly without corrupting active player saves.

### Hotfix
- **Plain English**: A tiny, surgical emergency update pushed out quickly after release to fix a serious crash, save bug, or broken quest—without dragging in unfinished future work.
- **Aliases**: emergency patch, urgent fix, cherry-pick release, rollback-safe patch
- **Common Symptoms**: Players just hit a game-breaking crash in the live build—we need to fix ONLY this bug right now without shipping our half-finished next update!; Why did fixing one tiny typo make players download a 10 GB patch?
- **Example Prompt**: Isolate just this single bug fix onto a clean emergency patch branched directly from the live version—leaving all unfinished future work out—verified that existing saves stay 100% intact, and keep the download tiny so players update in seconds.
- **Owning Roles**: `game_director`, `release_engineer`
- **Guidance**: Execute release_engineer trunk-based release/x.y cherry-pick workflow: isolate minimal diff from pinned shipping SHA, preserve 1 MB SteamPipe chunk alignment (release_compliance_pipeline.py audit-steampipe) & 16 KB Android ELF alignment (audit-elf-alignment) so delta patches stay tiny, run synthetic crash-symbolication round-trip + save-compatibility (N-1 <-> N rollback safety) + qa_lead targeted regression before staged canary (1% -> 5% -> 25% -> 100%).
- **Tradeoff**: Skipping regression checks in panic causes "hotfix-for-the-hotfix" cascades; always gate on minimal automated smoke + save migration check.
- **Verification**: Build a minimal cherry-picked release/x.y patch from the pinned shipping SHA and verify delta patch size, zero regressions, and clean save compatibility.

## Studio Core (Fun and motivation)

### Flow
- **Plain English**: Alternate challenge and recovery
- **Aliases**: flow state
- **Common Symptoms**: bored or overwhelmed
- **Example Prompt**: Address Flow so the player sees clean results verified by: Log abandonments by segment.
- **Owning Roles**: `systems_designer`
- **Guidance**: Alternate challenge and recovery
- **Tradeoff**: uneven pacing
- **Verification**: Log abandonments by segment

### Discoverability / secrets
- **Plain English**: Hint at optional paths
- **Aliases**: hidden secrets
- **Common Symptoms**: players miss secrets
- **Example Prompt**: Address Discoverability / secrets so the player sees clean results verified by: Compare discovery on repeat visits.
- **Owning Roles**: `systems_designer`
- **Guidance**: Hint at optional paths
- **Tradeoff**: spoilers
- **Verification**: Compare discovery on repeat visits

### Variable reward
- **Plain English**: Bound reward variance
- **Aliases**: random rewards
- **Common Symptoms**: rewards feel predictable
- **Example Prompt**: Address Variable reward so the player sees clean results verified by: Simulate drought lengths.
- **Owning Roles**: `economy_designer`
- **Guidance**: Bound reward variance
- **Tradeoff**: unfair streaks
- **Verification**: Simulate drought lengths

### Intrinsic vs extrinsic motivation
- **Plain English**: Support satisfying actions without prizes
- **Aliases**: intrinsic motivation, extrinsic motivation
- **Common Symptoms**: only playing for rewards
- **Example Prompt**: Address Intrinsic vs extrinsic motivation so the player sees clean results verified by: Compare voluntary replay without rewards.
- **Owning Roles**: `economy_designer`
- **Guidance**: Support satisfying actions without prizes
- **Tradeoff**: weaker incentives
- **Verification**: Compare voluntary replay without rewards

### Meaningful choice
- **Plain English**: Expose distinct consequences
- **Aliases**: consequential choices
- **Common Symptoms**: choices feel fake
- **Example Prompt**: Address Meaningful choice so the player sees clean results verified by: Replay alternatives and compare outcomes.
- **Owning Roles**: `systems_designer`
- **Guidance**: Expose distinct consequences
- **Tradeoff**: branch cost
- **Verification**: Replay alternatives and compare outcomes

### Player agency
- **Plain English**: Preserve decisions in world state
- **Aliases**: player control
- **Common Symptoms**: decisions ignored
- **Example Prompt**: Address Player agency so the player sees clean results verified by: Verify persistence after reload.
- **Owning Roles**: `systems_designer`
- **Guidance**: Preserve decisions in world state
- **Tradeoff**: narrative complexity
- **Verification**: Verify persistence after reload

### Player expression
- **Plain English**: Offer expressive combinations
- **Aliases**: customization
- **Common Symptoms**: characters feel identical
- **Example Prompt**: Address Player expression so the player sees clean results verified by: Check combinations in play.
- **Owning Roles**: `systems_designer`
- **Guidance**: Offer expressive combinations
- **Tradeoff**: asset cost
- **Verification**: Check combinations in play

### Sandbox / toybox
- **Plain English**: Offer reversible interactions
- **Aliases**: toybox
- **Common Symptoms**: experimentation discouraged
- **Example Prompt**: Address Sandbox / toybox so the player sees clean results verified by: Observe free exploration.
- **Owning Roles**: `systems_designer`
- **Guidance**: Offer reversible interactions
- **Tradeoff**: weak direction
- **Verification**: Observe free exploration

### Ambient life
- **Plain English**: Schedule background routines
- **Aliases**: living world
- **Common Symptoms**: town feels empty
- **Example Prompt**: Address Ambient life so the player sees clean results verified by: Observe repeated visits.
- **Owning Roles**: `level_designer`
- **Guidance**: Schedule background routines
- **Tradeoff**: simulation cost
- **Verification**: Observe repeated visits

### Points of interest density
- **Plain English**: Space discoveries by travel time
- **Aliases**: poi density
- **Common Symptoms**: long empty stretches
- **Example Prompt**: Address Points of interest density so the player sees clean results verified by: Time gaps between landmarks.
- **Owning Roles**: `level_designer`
- **Guidance**: Space discoveries by travel time
- **Tradeoff**: crowding
- **Verification**: Time gaps between landmarks

### Golden path
- **Plain English**: Highlight required transitions
- **Aliases**: critical path
- **Common Symptoms**: main goal unclear
- **Example Prompt**: Address Golden path so the player sees clean results verified by: Trace first completion.
- **Owning Roles**: `level_designer`
- **Guidance**: Highlight required transitions
- **Tradeoff**: reduced exploration
- **Verification**: Trace first completion

### Breadcrumbing
- **Plain English**: Place cues at junctions
- **Aliases**: breadcrumb trail
- **Common Symptoms**: wrong turns
- **Example Prompt**: Address Breadcrumbing so the player sees clean results verified by: Count navigation errors.
- **Owning Roles**: `level_designer`
- **Guidance**: Place cues at junctions
- **Tradeoff**: linear feel
- **Verification**: Count navigation errors

### Teach by doing
- **Plain English**: Require practice in safe space
- **Aliases**: interactive tutorial
- **Common Symptoms**: tutorial text skipped
- **Example Prompt**: Address Teach by doing so the player sees clean results verified by: Check independent reuse.
- **Owning Roles**: `ux_researcher`, `systems_designer`
- **Guidance**: Require practice in safe space
- **Tradeoff**: forced pacing
- **Verification**: Check independent reuse

### Social presence
- **Plain English**: Show nearby activity
- **Aliases**: co presence
- **Common Symptoms**: multiplayer feels lonely
- **Example Prompt**: Address Social presence so the player sees clean results verified by: Verify visibility preferences.
- **Owning Roles**: `systems_designer`
- **Guidance**: Show nearby activity
- **Tradeoff**: privacy concerns
- **Verification**: Verify visibility preferences

### Collections / completionism
- **Plain English**: Show attainable set progress
- **Aliases**: completionism, collectibles
- **Common Symptoms**: missing collection goals
- **Example Prompt**: Address Collections / completionism so the player sees clean results verified by: Validate completion paths.
- **Owning Roles**: `systems_designer`
- **Guidance**: Show attainable set progress
- **Tradeoff**: checklist fatigue
- **Verification**: Validate completion paths

### Daily rhythm / day-night routines
- **Plain English**: Schedule time dependent activity
- **Aliases**: day night routines
- **Common Symptoms**: world feels static
- **Example Prompt**: Address Daily rhythm / day-night routines so the player sees clean results verified by: Simulate a full cycle.
- **Owning Roles**: `systems_designer`
- **Guidance**: Schedule time dependent activity
- **Tradeoff**: missed events
- **Verification**: Simulate a full cycle

### Photo mode
- **Plain English**: Offer paused free framing
- **Aliases**: photo camera
- **Common Symptoms**: cannot frame screenshots
- **Example Prompt**: Address Photo mode so the player sees clean results verified by: Check camera bounds.
- **Owning Roles**: `systems_designer`
- **Guidance**: Offer paused free framing
- **Tradeoff**: revealed geometry
- **Verification**: Check camera bounds

### Replayability
- **Plain English**: Vary meaningful decisions
- **Aliases**: replay value
- **Common Symptoms**: second run feels identical
- **Example Prompt**: Address Replayability so the player sees clean results verified by: Compare consecutive runs.
- **Owning Roles**: `systems_designer`
- **Guidance**: Vary meaningful decisions
- **Tradeoff**: balance cost
- **Verification**: Compare consecutive runs

## Studio Core (Interface)

### Progressive disclosure
- **Plain English**: Reveal advanced settings on demand
- **Aliases**: layered menus
- **Common Symptoms**: too many options
- **Example Prompt**: Address Progressive disclosure so the player sees clean results verified by: Time novice and expert tasks.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Reveal advanced settings on demand
- **Tradeoff**: hidden features
- **Verification**: Time novice and expert tasks

### Information scent
- **Plain English**: Name destinations by outcome
- **Aliases**: navigation labels
- **Common Symptoms**: unclear menu labels
- **Example Prompt**: Address Information scent so the player sees clean results verified by: Measure first click accuracy.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Name destinations by outcome
- **Tradeoff**: long labels
- **Verification**: Measure first click accuracy

### Gestalt principles
- **Plain English**: Group related actions spatially
- **Aliases**: gestalt grouping
- **Common Symptoms**: controls look unrelated
- **Example Prompt**: Address Gestalt principles so the player sees clean results verified by: Ask users to sort controls.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Group related actions spatially
- **Tradeoff**: extra space
- **Verification**: Ask users to sort controls

### Fitts's law
- **Plain English**: Enlarge frequent targets
- **Aliases**: fitts law, target size
- **Common Symptoms**: buttons hard to hit
- **Example Prompt**: Address Fitts's law so the player sees clean results verified by: Measure misclick rate.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Enlarge frequent targets
- **Tradeoff**: lower density
- **Verification**: Measure misclick rate

### Hick's law
- **Plain English**: Group choices by intent
- **Aliases**: hicks law, choice overload
- **Common Symptoms**: slow menu decisions
- **Example Prompt**: Address Hick's law so the player sees clean results verified by: Time decisions.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Group choices by intent
- **Tradeoff**: extra navigation
- **Verification**: Time decisions

### Recognition over recall
- **Plain English**: Keep actions visible
- **Aliases**: recognition over memory
- **Common Symptoms**: users forget commands
- **Example Prompt**: Address Recognition over recall so the player sees clean results verified by: Test after a break.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Keep actions visible
- **Tradeoff**: clutter
- **Verification**: Test after a break

### Consistency / standards
- **Plain English**: Reuse interaction conventions
- **Aliases**: ui consistency
- **Common Symptoms**: controls keep changing
- **Example Prompt**: Address Consistency / standards so the player sees clean results verified by: Compare equivalent screens.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Reuse interaction conventions
- **Tradeoff**: less flexibility
- **Verification**: Compare equivalent screens

### Mental model
- **Plain English**: Align actions with expected outcomes
- **Aliases**: user expectations
- **Common Symptoms**: unexpected behavior
- **Example Prompt**: Address Mental model so the player sees clean results verified by: Ask users to predict results.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Align actions with expected outcomes
- **Tradeoff**: legacy constraints
- **Verification**: Ask users to predict results

### Wayfinding
- **Plain English**: Orient players at junctions
- **Aliases**: navigation cues
- **Common Symptoms**: cannot find exit
- **Example Prompt**: Address Wayfinding so the player sees clean results verified by: Count backtracks.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Orient players at junctions
- **Tradeoff**: overguidance
- **Verification**: Count backtracks

### Minimap / compass
- **Plain English**: Expose heading and scale
- **Aliases**: minimap, compass
- **Common Symptoms**: lost bearings
- **Example Prompt**: Address Minimap / compass so the player sees clean results verified by: Verify orientation after rotation.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Expose heading and scale
- **Tradeoff**: screen use
- **Verification**: Verify orientation after rotation

### Waypoints / markers
- **Plain English**: Prioritize reachable goals
- **Aliases**: waypoints, map markers
- **Common Symptoms**: cannot find objective
- **Example Prompt**: Address Waypoints / markers so the player sees clean results verified by: Check paths across floors.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Prioritize reachable goals
- **Tradeoff**: clutter
- **Verification**: Check paths across floors

### Focus states / controller navigation
- **Plain English**: Define directional focus neighbors
- **Aliases**: controller navigation, focus states
- **Common Symptoms**: focus gets stuck
- **Example Prompt**: Address Focus states / controller navigation so the player sees clean results verified by: Traverse every menu without a mouse.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Define directional focus neighbors
- **Tradeoff**: maintenance
- **Verification**: Traverse every menu without a mouse

### Readable text at distance (legibility)
- **Plain English**: Scale by viewing distance
- **Aliases**: legibility, text size
- **Common Symptoms**: text too small
- **Example Prompt**: Address Readable text at distance (legibility) so the player sees clean results verified by: Read at couch distance.
- **Owning Roles**: `ui_designer`, `ux_researcher`
- **Guidance**: Scale by viewing distance
- **Tradeoff**: overflow
- **Verification**: Read at couch distance

## Studio Core (Production and quality)

### A/B captures
- **Plain English**: Lock camera seed and exposure for paired captures
- **Aliases**: ab captures, comparison captures
- **Common Symptoms**: unclear visual change
- **Example Prompt**: Address A/B captures so the player sees clean results verified by: Verify identical control frames.
- **Owning Roles**: `qa_lead`
- **Guidance**: Lock camera seed and exposure for paired captures
- **Tradeoff**: setup time
- **Verification**: Verify identical control frames

### Blind review
- **Plain English**: Randomize unlabeled variants
- **Aliases**: blind evaluation
- **Common Symptoms**: reviewer bias
- **Example Prompt**: Address Blind review so the player sees clean results verified by: Reverse order and compare ratings.
- **Owning Roles**: `qa_lead`
- **Guidance**: Randomize unlabeled variants
- **Tradeoff**: lost context
- **Verification**: Reverse order and compare ratings

### Reference matching (photo targets)
- **Plain English**: Match camera and light before comparison
- **Aliases**: reference matching, photo targets
- **Common Symptoms**: look differs from reference
- **Example Prompt**: Address Reference matching (photo targets) so the player sees clean results verified by: Check held out viewpoints.
- **Owning Roles**: `art_director`
- **Guidance**: Match camera and light before comparison
- **Tradeoff**: overfitting
- **Verification**: Check held out viewpoints

### Look development
- **Plain English**: Review assets under shared lighting
- **Aliases**: lookdev, look development
- **Common Symptoms**: style inconsistent
- **Example Prompt**: Address Look development so the player sees clean results verified by: Compare across representative environments.
- **Owning Roles**: `art_director`
- **Guidance**: Review assets under shared lighting
- **Tradeoff**: limited scene coverage
- **Verification**: Compare across representative environments

### Playtesting
- **Plain English**: Observe unaided representative tasks
- **Aliases**: playtest, user testing
- **Common Symptoms**: unclear player behavior
- **Example Prompt**: Address Playtesting so the player sees clean results verified by: Record success and failure by cohort.
- **Owning Roles**: `qa_lead`, `ux_researcher`
- **Guidance**: Observe unaided representative tasks
- **Tradeoff**: sample bias
- **Verification**: Record success and failure by cohort

### Crash reporting
- **Plain English**: Capture sanitized symbolicated failures
- **Aliases**: crash analytics
- **Common Symptoms**: unexplained crashes
- **Example Prompt**: Address Crash reporting so the player sees clean results verified by: Trigger controlled test crash and verify redaction.
- **Owning Roles**: `autonomous_qa_engineer`
- **Guidance**: Capture sanitized symbolicated failures
- **Tradeoff**: privacy risk
- **Verification**: Trigger controlled test crash and verify redaction

### Bisecting regressions
- **Plain English**: Bisect reproducible good and bad revisions
- **Aliases**: git bisect, regression bisection
- **Common Symptoms**: unknown breaking change
- **Example Prompt**: Address Bisecting regressions so the player sees clean results verified by: Recover a seeded breaking revision.
- **Owning Roles**: `autonomous_qa_engineer`
- **Guidance**: Bisect reproducible good and bad revisions
- **Tradeoff**: flaky builds
- **Verification**: Recover a seeded breaking revision

### Visual regression testing
- **Plain English**: Compare deterministic renders within calibrated tolerances
- **Aliases**: image regression, pixel diff
- **Common Symptoms**: visual regressions
- **Example Prompt**: Address Visual regression testing so the player sees clean results verified by: Seed visible drift and verify rejection.
- **Owning Roles**: `autonomous_qa_engineer`
- **Guidance**: Compare deterministic renders within calibrated tolerances
- **Tradeoff**: platform noise
- **Verification**: Seed visible drift and verify rejection
