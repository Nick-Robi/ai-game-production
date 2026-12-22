# Group 09: Engine Architecture, Patterns & Performance

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **54**.

## Core Loop & Timing

### Game Loop
- **Plain English**: The game's steady heartbeat—dozens of times per second it reads your controller or mouse, updates what happened in the world, plays sounds, and draws the next picture on screen.
- **Aliases**: main loop, simulation loop, heartbeat loop, update-render cycle
- **Common Symptoms**: Things happen out of order when I press a button; the camera shakes because the character moves after the camera looks at them; the game freezes whenever a menu or dialog opens
- **Example Prompt**: Organize the game's heartbeat into a strict order—read your input first, move characters and physics second, move the camera third, and draw the picture last.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Define an explicit, deterministic phase order per frame: Input Poll -> Fixed Simulation Tick(s) (physics, AI, combat, timers) -> Late/Camera Update -> Animation Pose Eval -> Render Interpolation -> Present. Strictly decouple simulation logic from renderer/UI callbacks so headless fast-forward bots (1000x speed) and pause states work cleanly without hanging OS message pumps or audio threads.
- **Tradeoff**: Explicit deterministic phase order prevents camera jitter and input races, requiring strict discipline not to mix render and sim work.
- **Verification**: Try spinning the camera while running and pausing mid-action—the motion should feel solid with no awkward one-frame snaps.

### Fixed-Timestep Update (Physics Tick)
- **Plain English**: Running movement, gravity, and collisions on a strict metronome (always the exact same tiny slice of time per step) so your jump height and physics behave identically on a fast gaming PC and a slower laptop or phone.
- **Aliases**: fixed timestep, fixed tick, physics tick, simulation tick, 60 Hz tick
- **Common Symptoms**: I jump higher on my desktop than on my laptop; characters fall through floors when the game slows down; replays drift and play out differently every time
- **Example Prompt**: Lock movement and physics to a steady internal metronome so jumps, gravity, and timing behave the exact same way no matter how fast or slow the device's screen refreshes.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Lock simulation/physics to a constant step (dt = 1/60s = 16.666 ms, or 1/120s = 8.333 ms for tight action/combat) separate from display refresh. Move all forces, jump arcs, cooldowns, hitboxes, and collision sweeps into the fixed step; validate invariance across 30/60/120 Hz via scripts/economy_systems_harness.py audit-3cs and dual-run hash parity via scripts/engine_qa_pipeline.py verify-replay.
- **Tradeoff**: catch up spikes
- **Verification**: Replay across render rates; Try the same jump sequence on both high and low graphics modes—you should land in the exact same spot.

### Variable-Timestep Update (Render Frame)
- **Plain English**: Updating purely visual details—like camera smoothness, menus, particles, and drawing the picture—as fast as your screen can refresh so everything looks silky smooth without changing gameplay rules.
- **Aliases**: variable timestep, render frame, frame update, visual tick
- **Common Symptoms**: My 120Hz screen still looks choppy like 60 FPS; camera turning feels steppy instead of buttery smooth; UI animations lag behind my mouse cursor
- **Example Prompt**: Separate what gets drawn on screen from the underlying gameplay rules, so high-refresh screens get silky-smooth camera pans and menus while game speed stays completely fair and steady.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Keep cosmetic visuals, UI tweens, camera look-interpolation, and render submission on the variable frame loop (Update / _process / Tick / requestAnimationFrame), reading interpolated simulation transforms (lerp(prev, curr, alpha)) and never mutating deterministic gameplay state from render frames.
- **Tradeoff**: Delivers silky 120-240 Hz visual smoothness, but running gameplay math here causes frame-rate-dependent jumps and bugs.
- **Verification**: Compare gameplay speed and camera smoothness across 60 Hz, 120 Hz, and 144 Hz displays to verify smooth visuals with identical simulation speed.

### Delta Time (dt)
- **Plain English**: A stopwatch measuring the exact tiny gap between the previous picture and this one, used to scale smooth motion so a character walks the same real-world distance per second whether the screen runs fast or slow.
- **Aliases**: frame delta, dt, elapsed frame time, unscaled delta time
- **Common Symptoms**: Everything moves in slow motion when FPS drops; my character teleports through walls after I alt-tab back in; smooth camera follow feels tighter at high FPS and looser at low FPS
- **Example Prompt**: Make visual movement measure real elapsed time and add a safety cap so alt-tabbing or waking the device never launches characters across the map, and smooth camera follows feel identical at any frame rate.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Multiply rate-based visual motion by frame dt, clamp incoming raw OS dt (<= 0.1–0.25 s, <= 0.1 s on Web visibilitychange) to prevent alt-tab/suspend teleportation and physics spiral-of-death, and replace naive lerp(a, b, k * dt) with frame-rate-independent exponential damping 1 - exp(-lambda * dt). Separate scaled gameplay dt from unscaled UI/pause dt.
- **Tradeoff**: Decouples visual motion speed from frame rate, requiring hard max-dt clamps so alt-tab spikes never teleport characters through walls.
- **Verification**: Alt-tab, drag the window, and simulate a 2-second OS freeze; confirm dt clamping prevents teleportation and keeps smooth damping frame-rate independent.

### Accumulator Pattern
- **Plain English**: A smart time-jar that collects uneven slices of screen time and pours out exact, equal simulation steps, while smoothly blending the character's visual position between the last step and the next so there is zero micro-judder.
- **Aliases**: timestep accumulator, Fiedler loop, render interpolation alpha, sub-stepping accumulator
- **Common Symptoms**: The frame rate counter says 60 FPS, yet moving objects still look subtly stuttery/jittery; physics stutters on a 144Hz or 75Hz monitor; the game locks up completely if a single frame lags (spiral of death)
- **Example Prompt**: Add a smooth time-blending layer between the physics metronome and your screen.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Implement the Fiedler fixed-timestep accumulator (accumulator += min(raw_dt, MAX_FRAME_DT); while (accumulator >= FIXED_DT) { prev = curr; step(FIXED_DT); accumulator -= FIXED_DT; } alpha = accumulator / FIXED_DT; render(lerp(prev, curr, alpha));). Cap max catch-up substeps per frame (<= 4–5) to prevent spiral-of-death stalls on slow hardware.
- **Tradeoff**: catch up spikes
- **Verification**: Replay across render rates; Even when your monitor's refresh rate doesn't divide evenly into the physics rate, characters should now glide cleanly with no micro-judder.

### Frame Pacing
- **Plain English**: Delivering every picture on screen at an even, rhythmic beat—because 60 evenly spaced pictures per second feels much smoother than 90 pictures that arrive in uneven clumps.
- **Aliases**: frame delivery, frame cadence, even frame times, micro-stutter elimination
- **Common Symptoms**: My FPS counter says 60 but it feels choppy/uneven; panning the camera feels hitchy even though FPS is high; 30 FPS mode feels way worse than console 30 FPS games
- **Example Prompt**: Smooth out uneven frame delivery intervals with consistent frame pacing so slow camera pans glide evenly without rhythmic micro-stutters.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`, `technical_artist`
- **Guidance**: Measure present-to-present intervals (P50, P95, P99, 1% low, 0.1% low) via PresentMon/Perfetto/Metal Trace rather than average FPS. Align frame caps to integer divisors of display refresh (16.67 ms / 33.33 ms / 25.0 ms in 120 Hz VRR), cap render queue depth (maxQueuedFrames = 1–2), and gate via python scripts/engine_qa_pipeline.py audit-frametimes.
- **Tradeoff**: queue latency
- **Verification**: Record present-interval histograms during a 60-second camera pan and verify 99th-percentile frame delivery stays even without rhythmic micro-stutters.

### V-Sync
- **Plain English**: Waiting for the monitor to finish drawing one complete picture before swapping to the next, eliminating ugly horizontal "ripped/torn" lines across the screen when panning quickly.
- **Aliases**: vertical sync, vertical synchronization, screen tearing fix, swap interval
- **Common Symptoms**: There's a horizontal tear/rip across the screen when I turn the camera fast; turning on the tearing fix made my controls feel mushy/delayed; my laptop fan screams in the pause menu because FPS shoots to 900
- **Example Prompt**: Add clean screen-sync controls and cap menu frame rates so fast camera turns won't rip horizontally and your fans stay quiet in menus.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Expose explicit user-configurable V-Sync (Off / On / Adaptive) plus an independent menu/gameplay FPS limiter so menus never run uncapped at 900 FPS burning GPU power. Warn on standard double-buffered V-Sync latency penalty (+16.67 ms to +33.33 ms input-to-photon lag and 60 -> 30 cliff drop); pair with VRR detection or frame-pace limiter 1–2 FPS below refresh where supported.
- **Tradeoff**: Eliminates ugly horizontal screen tearing completely, at the cost of added input latency and sudden drops to half refresh rate if frames miss.
- **Verification**: Toggle it in Display Settings if you prefer lower control delay over zero tearing.

### G-Sync / FreeSync
- **Plain English**: Letting the monitor match the game's exact pace frame by frame instead of forcing rigid 30 or 60 FPS steps—giving you tear-free visuals and snappy controls even if frame rate dips slightly from 60 to 52.
- **Aliases**: VRR, variable refresh rate, adaptive sync, HDMI VRR, Apple ProMotion
- **Common Symptoms**: Slight frame dips from 60 to 55 suddenly drop all the way to 30; I want zero screen tearing without the sluggish delay of V-Sync; support 40 FPS balanced mode on 120Hz TVs / handhelds / iPhones
- **Example Prompt**: Configure the display pipeline to cooperate with modern variable-refresh monitors, TVs, and ProMotion phones so small dips stay completely smooth without sudden half-speed drops or extra input lag.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Configure swapchains for VRR compatibility (DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING / Vulkan PRESENT_MODE_MAILBOX_KHR / Metal CADisplayLink ProMotion preferred frame rate range), disable hard V-Sync cliffs when VRR is detected, cap FPS slightly below display max (refresh - 3 Hz) to remain inside the VRR window, and optionally support 40 Hz (25.0 ms) balanced mode inside 120 Hz VRR containers.
- **Tradeoff**: Combines tear-free motion with minimal input latency on supported displays, requiring graceful fallback for fixed-refresh screens.
- **Verification**: Test small frame-rate dips on a VRR monitor with framerate cap slightly below max refresh and confirm tear-free smoothness without VSync half-rate drops.

### Triple Buffering
- **Plain English**: Keeping an extra blank canvas ready behind the scenes so the graphics chip never sits idle waiting for the monitor, preventing abrupt 60-to-30 FPS drops while keeping the picture tear-free—at the cost of a sliver of extra display delay and graphics memory.
- **Aliases**: 3-buffer swapchain, mailbox presentation, triple-buffered vsync
- **Common Symptoms**: FPS halves from 60 straight to 30 whenever one frame takes a hair too long; controls feel a tiny bit behind what's on screen; video memory is tight on mobile/low-spec devices
- **Example Prompt**: Tune the screen's behind-the-scenes drawing queue so occasional heavy moments don't snap the frame rate straight down to half speed, while keeping controls responsive and memory safe.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Choose swapchain buffer count intentionally per platform: 2 buffers (Double Buffering + low-latency sync / Reflex / maxQueuedFrames = 1) when input-to-photon latency or VRAM ceiling is critical (competitive combat, 8 GB UMA / mobile), vs 3 buffers (Mailbox / triple-buffered swapchain) to eliminate 60 -> 30 V-Sync cliff halving on throughput-bound scenes while bounding latency via frame-pacing waitable swapchains.
- **Tradeoff**: Smooths V-Sync frame-rate drops without tearing, adding one extra frame of display latency and extra back-buffer VRAM.
- **Verification**: Drop briefly below monitor refresh rate under heavy VFX and confirm frame rate degrades gracefully instead of snapping to half refresh rate.

### Time Scale / Slow-Mo
- **Plain English**: A speed dial for the game world—letting you slow down dramatic moments (like a perfect dodge or stylish flourish), pause gameplay completely while keeping menus and camera smooth, or fast-forward a day cycle without breaking physics or audio.
- **Aliases**: time dilation, bullet time, slow motion, global time scale, hit-slow
- **Common Symptoms**: Slow-mo looks choppy/slide-showy; pausing freezes the pause menu animations too; slowing down time breaks character jumps or stretches sounds weirdly
- **Example Prompt**: Set up separate speed dials for the world versus the menus and camera.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Route gameplay timers, cooldowns, and animations through a hierarchical TimeScale stack (GlobalGameplayScale * LocalEntityScale) while keeping UI, pause menus, audio mixers, and optional camera controls on unscaledDeltaTime. Scale fixedDeltaTime proportionally during slow-mo (clamped to safe floor, e.g., >= 0.05x) or keep fixed ticks interpolated so slow motion stays buttery at 60/120 FPS instead of dropping to 12 FPS stepped visuals.
- **Tradeoff**: Creates effortless dramatic bullet-time and pause effects, requiring unscaled UI/audio timers so menus do not freeze when timeScale == 0.
- **Verification**: Slow-motion moments now stay silky smooth without turning choppy, and pausing the action won't freeze menu animations or camera previews.

## Design Patterns

### Entity-Component-System (ECS)
- **Plain English**: Organizing huge numbers of game things (like thousands of leaves, villagers, bullets, or crops) like tidy spreadsheet columns—IDs, pure data traits, and assembly-line processors—so the computer updates huge crowds at blazing speed without slowing down.
- **Aliases**: ecs, Unity DOTS, archetype ecs, sparse-set ecs, mass entity
- **Common Symptoms**: The game crawls whenever there are more than 100 enemies/bullets/plants on screen; my huge crowd/swarm/factory sim lags the CPU; I want thousands of active things in the world without dropping below 60 FPS
- **Example Prompt**: To handle big crowds and swarms without slowing down, reorganize how those repeating objects are stored behind the scenes into fast assembly-line batches.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Scope ECS strictly to high-entity-count simulation bottlenecks (> 500–1,000 active homogeneous entities: bullets, boids, traffic, crops, crowd agents) using Unity DOTS/Entities, UE5 Mass, Flecs/EnTT/Bevy, or pure TS typed-array stores—never forcing full-engine ECS rewrite on low-count narrative/UI objects where authoring speed suffers. Pair with contiguous SoA storage and Burst/SIMD/Job parallel iteration.
- **Tradeoff**: Maximizes CPU cache locality and huge entity counts, at steeper debugging ergonomics and boilerplate than simple scene composition.
- **Verification**: Try spawning a full crowd now—the frame rate should stay steady.

### Data-Oriented Design (DOD)
- **Plain English**: Designing game systems around how the computer actually moves information in neat batches, rather than scattered folders—so the processor spends its time running your game instead of waiting to fetch scattered pieces from memory.
- **Aliases**: dod, data oriented design, memory-first architecture, cache-friendly design
- **Common Symptoms**: The game uses barely any graphics power but still runs slow on CPU; updating lots of simple objects takes way too long; frame times spike whenever many characters are active at once
- **Example Prompt**: Reorganize the busiest game calculations so the computer reads them in one clean sweep instead of hunting across scattered pieces of memory—cutting CPU work dramatically with zero change to how the game plays.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Separate hot per-frame fields (positions, velocities, health, cooldowns) from cold metadata (display names, lore strings, icons), pack hot data contiguously in flat arrays (64-byte cache-line aligned), process linearly in tight branch-minimal loops, and eliminate virtual dispatch / pointer chasing inside per-tick hot paths. Verify with CPU profiler cache-miss / instruction-per-cycle counters.
- **Tradeoff**: layout complexity
- **Verification**: Measure misses per update; Verify with CPU profiler cache-miss / instruction-per-cycle counters.

### Object-Oriented Composition
- **Plain English**: Building game characters, props, and items like LEGO bricks—snapping together reusable behaviors (like "Can Open", "Can Be Painted", "Plays Footsteps") instead of tangled family trees that break whenever you want a quirky hybrid object.
- **Aliases**: component composition, composition over inheritance, modular components
- **Common Symptoms**: Adding one new item type broke three unrelated objects; I want a treasure chest that can also walk and talk, but the system says it has to pick one category; making small tweaks takes forever because everything is tangled together
- **Example Prompt**: Split tangled all-in-one behaviors into reusable LEGO-style building blocks.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Favor shallow composition of focused, single-responsibility components (Health, Interactable, InventoryHolder, WearableSocket) over deep inheritance hierarchies (> 2 levels). Define clear interfaces/contracts between components and reject monolithic "God scripts" (> 500 LOC mixing input, physics, UI, and audio).
- **Tradeoff**: Intuitive modular reuse for varied gameplay entities without deep inheritance, less cache-dense than data-oriented ECS at 10k+ units.
- **Verification**: Now we can mix and match traits—like making any prop interactive, animated, or collectible—without accidentally breaking other objects.

### Scene Graph / Node Tree
- **Plain English**: The parent-child family tree of everything placed in a level—so when a character walks, the hat on their head, the compact in their hand, and the shadow under their feet all move and rotate along with them automatically.
- **Aliases**: scene hierarchy, transform hierarchy, node tree, parent-child hierarchy
- **Common Symptoms**: The hat or sword stays floating behind when the character moves; rotating a room spins the furniture around the wrong pivot point; deeply nested UI or world objects are slowing down every frame
- **Example Prompt**: Tidy up the parent-child attachment tree so held tools, accessories, and room furniture follow their owner cleanly from the right pivot point—and flattened unnecessary nesting to keep updates fast.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Structure clean, shallow transform hierarchies (Root -> Rig/Sockets -> Attachments) with verified local origins/pivots and uniform (1, 1, 1) scale on parent containers (preventing sheared colliders/skewed child rotations). Avoid unnecessary deep nesting (> 6–8 levels) on moving objects to limit cascading world-matrix dirty propagation.
- **Tradeoff**: Natural parent-child transform hierarchy for characters and rooms, degrading cache performance if nested excessively deep.
- **Verification**: Attach held items and accessories to moving characters across deep hierarchies and verify accurate pivot transforms without redundant dirty-tree rebuilds.

### Prefabs / Blueprints
- **Plain English**: A reusable master template (like a cookie cutter) for any tree, lamp, villager, or UI card—so if you fix the color or collision on the master lamp once, every copy of that lamp across the entire game updates automatically.
- **Aliases**: prefab, nested prefab, prefab variant, packed scene, blueprint, template asset
- **Common Symptoms**: I placed 50 streetlamps and now I have to edit every single one by hand; fixing a bug on one enemy didn't fix the other copies in level 2; tweaking one version of a chair accidentally messed up all the other chairs
- **Example Prompt**: Convert repeated props and characters into master templates with safe variants.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Author all repeated world props, characters, interactables, and UI widgets as reusable templates (Unity Prefabs + Prefab Variants, Godot .tscn PackedScenes + Inherited Scenes, UE5 Blueprint Classes + Child BPs, Three.js factory templates) with strict override hygiene so shared fixes propagate cleanly while per-instance tweaks stay preserved.
- **Tradeoff**: Single-source reusable templates speed iteration dramatically, but deep nested overrides can create fragile merge conflicts.
- **Verification**: Now changing the master version updates every copy across the world automatically while keeping each special variant's custom look intact.

### ScriptableObjects / Data Assets
- **Plain English**: Neat recipe cards that store game stats and content—like item prices, makeup shades, weapon damage, or dialogue lists—completely separate from game code, so you can tune balance or add new items without risking code bugs.
- **Aliases**: scriptableobject, data asset, custom resource, data table, tuning asset, config catalog
- **Common Symptoms**: I want to tweak prices/colors/jump numbers without touching code; every copy of the same enemy wastes memory duplicating the exact same stat sheet; balance numbers are scattered everywhere and hard to audit
- **Example Prompt**: Move all item specs and tuning numbers out of hidden logic into clean, shared recipe cards.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Externalize all tuning tables, catalogs, and content definitions into schema-validated declarative files (JSON/YAML/CSV validated by JSON Schema 2020-12 / Zod) bound into typed engine data assets (Unity ScriptableObject, Godot Resource/.tres, UE5 UDataAsset/UDataTable, TS readonly catalogs) keyed by immutable semantic IDs (item.rose_blush, never positional array indices) per .agents/skills/game-data-architecture/SKILL.md.
- **Tradeoff**: Shared read-only designer tuning data saves RAM and enables clean diffs, but accidental runtime mutation persists in-editor.
- **Verification**: Now adjusting prices, colors, or feel is fast, safe, and automatically shared across every instance without wasting memory.

### Object Pooling
- **Plain English**: Keeping a ready-made tray of reusable objects (like sparkles, footsteps, projectiles, or speech bubbles) that get wiped clean and reused instead of constantly throwing them in the trash and building new ones from scratch—preventing sudden gameplay stutters.
- **Aliases**: memory pools, allocation-free frames, pool recycling, pre-warmed pool
- **Common Symptoms**: The game hitches every time sparks, bullets, raindrops, or pop-ups appear rapidly; firing fast weapons or painting fast brush strokes causes tiny freezes; memory climbs during combat then jerks
- **Example Prompt**: Pre-allocate and recycle a pool of projectiles, particles, and floating popups instead of instantiating and destroying them during gameplay.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Pre-allocate bounded pools during scene load for all high-frequency transient entities (projectiles, VFX emitters, audio voices, damage numbers, UI list cells, brush stroke particles). Enforce deterministic reset (OnDespawn wipes velocity, timers, event listeners, visual trails) and cap pool growth with explicit recycle/oldest-evict policies to achieve 0 B/frame managed heap allocations in hot loops.
- **Tradeoff**: retained memory
- **Verification**: Track steady allocations and peak pool size; Rapid sparks, pop-ups, and fast actions should now stay completely stutter-free.

### Event Bus / Pub-Sub
- **Plain English**: A town bulletin board where one system posts "A Quest Just Finished!" and any interested system—the music player, the achievement popup, the quest journal, or a villager—can react automatically without needing direct tangled wiring to each other.
- **Aliases**: event bus, pub-sub, publish-subscribe, message broker, signal bus, event channel
- **Common Symptoms**: Making the music and UI react to a gameplay event broke unrelated scripts; I want achievements, sound effects, and journal updates to all react when something happens without wiring them up one by one; deleted objects still crash when an old event fires
- **Example Prompt**: Set up a clean broadcast channel so gameplay milestones automatically notify the UI, sound, and journal without tangling them together—and safely cleans up whenever a scene changes.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Implement a strongly typed, zero-allocation (struct/pooled) Event Bus / ScriptableObject Event Channel / Godot Autoload Signal Bus / UE5 Gameplay Message Subsystem for cross-domain broadcasts (Gameplay -> Audio/UI/Achievements/Telemetry). Enforce deterministic subscription order, automatic unsubscribe on destroy/unload (preventing listener memory leaks), and re-entrancy guards (preventing infinite event ping-pong).
- **Tradeoff**: Decouples UI, audio, and gameplay systems cleanly, but untracked listeners leak memory and obscure execution order if overused.
- **Verification**: Load, play, and unload 10 consecutive scenes while firing gameplay events and assert zero orphaned listeners or duplicate callback invocations.

### Observer Pattern
- **Plain English**: Asking the health bar or coin counter to "tap me on the shoulder only when the number actually changes," instead of wastefully asking "did it change yet? did it change yet?" 60 times every second.
- **Aliases**: observer, signals, delegates, C# events, reactive data binding, listeners
- **Common Symptoms**: My HUD gets out of sync with my real coins/health; the UI slows the game down because every widget checks everything every frame; updating an inventory slot doesn't refresh all screens showing it
- **Example Prompt**: Wire the HUD and menus to react only when values genuinely change instead of re-checking every single frame.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Drive HUD, inventory, quest trackers, and reactive world states from push-based Observer signals (C# event Action<T>, Godot signal, UE5 DECLARE_DYNAMIC_MULTICAST_DELEGATE, TS typed emitter) instead of per-frame polling (Update()). Pair every Subscribe with symmetric Unsubscribe in OnDisable/_exit_tree/EndPlay/cleanup to eliminate dangling-reference leaks.
- **Tradeoff**: Keeps HUD and audio reactive without polling every frame, requiring disciplined unsubscribe on destroy to prevent dangling leaks.
- **Verification**: Counters stay instantly in sync while saving CPU time.

### Command Pattern (for Undo/Replays)
- **Plain English**: Recording every player action (like a brush stroke, furniture placement, or move) as a tiny self-contained receipt—making Undo, Redo, key remapping, AI bots, and exact bug replays effortless.
- **Aliases**: command pattern, command queue, input command struct, undo/redo stack, action replay log
- **Common Symptoms**: I need an Undo and Redo button for painting/building/decorating; I want players to replay or share their exact moves; I want keyboard, controller, and touch—plus test bots—to drive the exact same actions cleanly
- **Example Prompt**: Ensure every action is recorded as a neat, replayable receipt.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Encapsulate every player/bot mutation as a serializable, deterministic Command struct (tick, command_type, target_id, params) decoupled from physical input hardware. Feed gameplay, undo/redo stacks (with bounded ring history + inverse/snapshot checkpoints), multiplayer input streams, and input_tape.jsonl headless replay tests (scripts/engine_qa_pipeline.py verify-replay) through the exact same command pipeline.
- **Tradeoff**: Enables deterministic replays, undo/redo, and input rebinding naturally, at small per-action command struct allocation cost if unpooled.
- **Verification**: That gives you reliable Undo/Redo, identical behavior across keyboard/controller/touch, and lets automated test bots replay any sequence identically.

### Service Locator
- **Plain English**: A front-desk directory where any part of the game can ask "where is the Audio Manager or Save Manager?"—letting you swap in a silent or fake version for automated testing without rewriting the game.
- **Aliases**: service registry, subsystem locator, runtime service hub
- **Common Symptoms**: Automated tests crash because they try to open real speakers, real saves, or live servers; swapping audio or analytics providers forces edits across dozens of files; startup crashes because one manager looked for another before it existed
- **Example Prompt**: Route core game services like saving and audio through a single organized front desk.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Where DI containers are too heavy, register interface-backed runtime services (IAudioService, ISaveService, ITelemetryService) in a single explicit boot-ordered Service Locator / Engine Subsystem (UGameInstanceSubsystem) with deterministic initialization/teardown order and null/mock implementations for headless CI tests. Avoid hidden global mutation by restricting registration to boot composition root.
- **Tradeoff**: Simple central lookup for global audio/save services, hiding hidden coupling and complicating isolated unit testing compared to DI.
- **Verification**: That keeps startup order predictable and lets automated tests swap in safe test versions cleanly.

### Singleton
- **Plain English**: Making sure there is strictly ONE boss in charge of a game-wide system (like the Calendar Clock or Save Manager) so two competing copies never fight over the truth—used carefully so old state doesn't leak when starting a New Game.
- **Aliases**: global manager, autoload, static instance, shared manager
- **Common Symptoms**: Starting a New Game carries over leftover coins/quests from my previous playthrough; returning to the title screen and loading again creates duplicate music or broken controls; reloading a level crashes with 'two managers found'
- **Example Prompt**: Lock down game-wide managers so only one exists at a time and resets completely whenever you return to the title screen or start a New Game—no leftover music, duplicate buttons, or ghost progress.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Minimize Singletons strictly to genuinely singular lifecycle coordinators (bootstrappers/subsystems); enforce explicit ResetForNewSession() / scene-teardown state clearing, forbid cross-singleton circular init dependencies, and guard against duplicate instances on scene reload (e.g., Unity DontDestroyOnLoad duplication bugs, Godot Autoload state persistence across reloads). Test Title -> Play -> Quit to Title -> New Game loops automatically.
- **Tradeoff**: Trivial one-line global access, but creates hidden state bleed across scene reloads and breaks parallel unit testing.
- **Verification**: Run automated Title -> Play -> Quit to Title -> New Game cycles and verify every service resets cleanly with zero leaked state between runs.

### Factory Pattern
- **Plain English**: A central workshop that knows the exact recipe to assemble any enemy, compact, outfit, or NPC cleanly—so every spawned item arrives fully wired with its look, stats, sounds, and pool hooks in one place.
- **Aliases**: object factory, spawner factory, entity builder, abstract factory
- **Common Symptoms**: Enemies spawned from quests are missing their health bar or sounds compared to ones placed in the level; adding a new item type requires remembering to update five different spawn places; spawned characters sometimes appear in T-pose or without clothes
- **Example Prompt**: Move all object spawning into one consistent assembly workshop so whether a character or item appears from a quest, shop, or level, it always arrives fully dressed, wired up, and ready.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Centralize instantiation and hydration (pooling, prefab/asset resolution, data-asset stat injection, dependency binding, initial state validation) inside dedicated Factory modules (CharacterFactory, CompactFactory, EncounterSpawner). Reject ad-hoc Instantiate()/new calls scattered across gameplay scripts that bypass pool or schema validation.
- **Tradeoff**: Centralizes spawning, pooling, and config validation cleanly, adding light indirection overkill for static one-off objects.
- **Verification**: Spawn identical item and character archetypes via quest rewards, shops, and level loads and assert consistent initialization and valid default components.

### Flyweight Pattern
- **Plain English**: Sharing one heavy master copy of unchanging details (like a tree's 3D shape, bark texture, or an item's icon and description) across thousands of copies, so each individual copy only stores tiny unique facts like its position or current durability.
- **Aliases**: shared intrinsic data, shared mesh/material data, data sharing
- **Common Symptoms**: Placing lots of trees, grass, furniture, or inventory items eats up gigabytes of RAM and crashes mobile devices; memory explodes when the player owns hundreds of items or plants a big garden
- **Example Prompt**: Share one read-only master definition for meshes, textures, and item stats across all world instances so each copy only stores its own transform and runtime state.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Split immutable shared intrinsic data (meshes, textures, material templates, ScriptableObject/Resource static item definitions) from minimal per-instance extrinsic state (transform, color tint, growth stage, stack count) so 1,000+ instances consume kilobytes instead of hundreds of megabytes. Pair with GPU Instancing (InstancedMesh/MultiMesh/GPU Resident Drawer) on the render side.
- **Tradeoff**: Slashes memory by sharing immutable meshes and stats across thousands of instances, requiring strict separation of shared vs per-instance state.
- **Verification**: Spawn 2,000 shared-definition props or items and inspect heap memory to confirm shared read-only assets allocate once while per-instance state stays minimal.

### Dependency Injection
- **Plain English**: Handing each game system the exact tools it needs right when it starts—instead of letting it secretly rummage through global drawers—so features are predictable, easy to swap, and rock-solid under automated tests.
- **Aliases**: constructor injection, explicit wiring, inversion of control
- **Common Symptoms**: Changing one system breaks something seemingly unrelated across the game; we can't test the shop or save system without booting the entire 3D game world; random 'object not found' errors happen depending on which scene I load first
- **Example Prompt**: Hand each system its exact tools up front instead of letting them hunt around the scene at runtime.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Pass explicit interface dependencies (IClock, IRng, ILedger, IInputSource) through constructors or dedicated Initialize(...) methods wired at a single composition root (avoiding hidden FindObjectOfType / global lookup chains). Keep DI lightweight (plain constructor injection or compile-time/zero-reflection containers like VContainer/manual composition—never reflection-heavy runtime scanning that breaks IL2CPP stripping or adds boot latency).
- **Tradeoff**: Makes gameplay systems cleanly testable and modular with explicit contracts, adding light bootstrap wiring overhead.
- **Verification**: That eliminates mystery 'missing piece' crashes when jumping straight into any level and makes headless testing fast.

### State Pattern
- **Plain English**: Putting a character or game screen into one clear mode at a time—like Idle, Walking, Jumping, Painting, or Cutscene—with strict rules for which modes can switch to which, so impossible bug combos (like jumping while paused or talking while falling) can never happen.
- **Aliases**: player state machine, game flow states, explicit state transitions, state object pattern, polymorphic state
- **Common Symptoms**: My character got stuck unable to move after canceling an action; I can still open the shop or move around during a cutscene; combining crouch + jump + menu caused a weird soft-lock
- **Example Prompt**: Replace messy overlapping on/off flags with clean, well-defined modes with strict entry and exit cleanup rules.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Replace tangled boolean flag soup (isJumping && !isTalking && !isPainting && canMove) with explicit State objects (OnEnter, FixedTick, OnExit, allowed transition table) enforcing single-active-state invariants per orthogonal layer (GameFlow FSM, Player Locomotion FSM, UI Modal Stack). Assert illegal transitions loudly in debug/CI and cover every edge in headless transition-matrix unit tests.
- **Tradeoff**: Isolates distinct mode behaviors cleanly in maintainable classes, adding extra boilerplate when a tiny enum suffices.
- **Verification**: Try interrupting actions, opening menus mid-move, or skipping cutscenes—you shouldn't be able to get stuck in hybrid broken states anymore.

### Dirty Flag Pattern
- **Plain English**: Putting a tiny sticky note ("needs refresh!") on something only when it actually changes—so heavy work like re-rendering a painted face texture, recalculating stats, or updating world positions happens only once when needed, instead of wasting power redoing identical work every frame.
- **Aliases**: dirty flag, dirty rect, dirty tile, lazy recomputation, invalidation flag
- **Common Symptoms**: Painting or changing equipment lags even when I'm not moving the brush; opening the inventory or wearing lots of gear drops FPS every single frame; recalculating lighting/UI/stats wastes CPU when nothing changed
- **Example Prompt**: Add smart 'only refresh what changed' tracking so unchanged textures, stats, and layouts aren't rebuilt over and over while you sit still.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Mark derived caches (isDirty = true, or tile bitmasks for partial canvas/texture uploads like dirty-rect SkinCanvas updates) on source mutation and recompute lazily at most once per frame (or on read), immediately clearing the flag. Verify zero redundant rebuilds during idle frames and exact visual/numeric parity after every mutation.
- **Tradeoff**: Skips redundant layout, transform, and stats recalculation until data changes, risking stale visuals if any mutator forgets to mark dirty.
- **Verification**: Painting and menu changes should feel noticeably snappier and keep devices cooler.

## Memory & Profiling

### Garbage Collection (GC) Spikes
- **Plain English**: Brief, rhythmic hiccups where the game suddenly freezes for a split second while the engine pauses everything to sweep up tiny scraps of temporary memory created during gameplay.
- **Aliases**: gc spikes, gc pause, garbage collection hitch, managed allocation stutter, heap stutter, garbage collection
- **Common Symptoms**: Every few seconds the game has a tiny rhythmic hiccup/freeze even in an empty room; moving the mouse or brushing causes periodic micro-freezes; stutters happen every 5–10 seconds like clockwork
- **Example Prompt**: Eliminate per-frame temporary allocations in the gameplay loop and pre-warm reusable buffers so clockwork garbage-collection hitches disappear.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Profile managed heap allocations per frame (Unity ProfilerRecorder GC Allocated In Frame, V8 DevTools Allocation Timeline, Godot C# GC counters). Eliminate per-frame string concatenations, LINQ/closures, boxing, new List<>()/new Vector3(), and unpooled arrays in hot loops to hit strict 0 B/frame steady-state hot-loop allocation. Enable incremental GC where supported (Unity Incremental GC) only as a safety net—never as an excuse for leaking allocations.
- **Tradeoff**: retained memory
- **Verification**: Profile steady-state gameplay allocations over 60 seconds and assert zero per-frame managed heap allocations and zero GC pause spikes.

### Memory Leaks
- **Plain English**: Forgotten leftovers—like old textures, unloaded rooms, or event listeners—that never get thrown away after you leave an area, causing the game to slowly swell up until it slows to a crawl or abruptly crashes after 20–30 minutes (especially on phones or 8 GB Macs).
- **Aliases**: ram leak, vram leak, resource leak, handle leak, growing memory, jetsam crash
- **Common Symptoms**: The game runs great at first, then gets slower and crashes after 20 minutes; entering and leaving rooms/menus a bunch of times makes the app suddenly close on iPhone/Android; RAM usage keeps climbing forever and never goes back down
- **Example Prompt**: Audit scene unload cleanup and unsubscribe all event listeners, textures, and native buffers on exit so memory stays flat across repeated level transitions.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Audit unmanaged GPU/native resources (RenderTexture.Release(), Texture2D/Material .Destroy(), Three.js .dispose(), Godot RefCounted/orphaned nodes, native buffers) and unremoved event subscriptions across repeated scene transitions. Gate with automated 50-cycle scene-reload leak tests and 8–24h endurance soak runners (autonomous_qa_engineer) enforcing <= 5%/hr RSS/VRAM growth slope (strictly flat plateau after warm-up) and mobile RAM caps (<= 2.4 GB iOS/macOS, <= 1.5 GB low-tier Android).
- **Tradeoff**: Tracking RSS/VRAM/handle slopes and unsubscribing listeners prevents hour-long soak crashes, requiring disciplined lifecycle ownership.
- **Verification**: Run 50 consecutive scene load/unload cycles and verify process RSS, GPU VRAM, and listener counts remain flat within noise tolerance.

### Cache Locality / Cache Misses
- **Plain English**: Keeping the ingredients you need right on the kitchen counter within arm's reach (fast CPU cache) instead of walking back to the basement pantry every single second (slow main RAM).
- **Aliases**: cache locality, cache misses, L1/L2 cache friendliness, memory locality, spatial locality
- **Common Symptoms**: CPU is maxed out doing simple math on lots of objects; looping over characters or tiles is unexpectedly slow; performance drops sharply once the world gets bigger even when drawing few things
- **Example Prompt**: Rearrange how active objects sit in memory so the processor grabs whole batches in one reach instead of stalling to fetch scattered items—speeding up busy scenes without changing visuals.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Pack hot per-tick structs sequentially in contiguous arrays (64-byte cache lines), sort active elements tightly (swap-remove dead entries), avoid pointer-chasing linked lists/scattered heap objects in simulation loops, and keep hot struct footprints small (<= 64 B) by splitting cold fields into parallel cold arrays. Validate CPU time drop in Tracy/Superluminal/Unity Profiler.
- **Tradeoff**: layout complexity
- **Verification**: Measure misses per update; Validate CPU time drop in Tracy/Superluminal/Unity Profiler.

### Struct of Arrays (SoA) vs. Array of Structs (AoS)
- **Plain English**: Choosing whether to store character data as separate index cards (one card with Name + Position + Health + Color — AoS) or neat matching lists (all Positions together, all Healths together — SoA), where matching lists let the processor update dozens of objects in one single math stride.
- **Aliases**: SoA, AoS, columnar memory layout, SIMD-friendly layout
- **Common Symptoms**: Physics/AI/particle updates choke when scaling up to hundreds or thousands of items; SIMD/Burst/multithreaded loops aren't getting faster as expected; updating just one property across everything loads tons of unrelated data
- **Example Prompt**: For the heaviest repeating math loop, split the data into neat matching columns so the processor can crunch multiple items at once instead of wading through unrelated info.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Keep general gameplay objects in readable AoS until profiling proves a hot loop is memory-bandwidth/cache-bound; refactor proven hot arrays (particles, cloth vertices, spatial hashes, crowd steering, physics bodies) into SoA (float[] posX, posY, posZ; float[] velX, velY, velZ) for contiguous cache lines and auto-vectorized SIMD/Burst/WASM SIMD throughput.
- **Tradeoff**: SoA boosts hot-loop SIMD and CPU cache throughput dramatically, trading away intuitive per-object grouping for sparse gameplay logic.
- **Verification**: Benchmark hot-loop entity updates over 10,000 items and verify contiguous SoA layout improves cache throughput and CPU frame time.

### Multithreading / Job System
- **Plain English**: Splitting heavy behind-the-scenes chores—like pathfinding, cloth motion, saving files, or loading textures—across all the computer's extra helper cores instead of piling everything onto one overworked main worker.
- **Aliases**: multithreading, job system, worker threads, parallel jobs, Web Workers, Burst jobs
- **Common Symptoms**: My PC has 12 cores but the game only uses one and still lags; saving or calculating AI paths causes a visible freeze; browser tab slows down or disconnects when minimized
- **Example Prompt**: Move heavy background work onto separate helper cores so your main gameplay thread never stalls—and verified with stress tests that the background workers never step on each other or cause random glitches.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Offload independent heavy work (pathfinding, cloth/skinning prep, procedural generation, compression, disk fsync, telemetry flush) to engine job systems (Unity C# Job System + Burst, Godot WorkerThreadPool, UE5 Task Graph, Web Workers + SharedArrayBuffer with COOP/COEP headers) with explicit dependency handles, read-only/write-exclusive buffer fences, and deterministic merge order before simulation commit so zero race conditions or replay desyncs occur.
- **Tradeoff**: synchronization cost
- **Verification**: Run identical deterministic workloads across 1, 4, and 8 worker threads and confirm linear speedups with bit-identical simulation result hashes.

### Async / Threaded Asset Loading
- **Plain English**: Quietly loading outfits, rooms, voices, and textures in the background while the game keeps animating smoothly—so opening a wardrobe, entering a building, or playing a loading spinner never freezes the whole screen solid.
- **Aliases**: async loading, background loading, threaded IO, non-blocking load, Addressables async
- **Common Symptoms**: The loading spinner freezes solid instead of spinning; opening the wardrobe or switching outfits locks the screen for 2 seconds; the whole game hiccups whenever a new character walks onto screen
- **Example Prompt**: Switch asset loading to happen quietly in the background in small pieces instead of pausing the entire game.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`, `technical_artist`
- **Guidance**: Replace synchronous disk/asset loads (Resources.Load, blocking load(), LoadObject) with asynchronous streaming APIs (Unity Addressables.LoadAssetAsync / SceneManager.LoadSceneAsync, Godot ResourceLoader.load_threaded_request, UE5 FStreamableManager::RequestAsyncLoad, Web fetch + createImageBitmap + GLTFLoader.loadAsync) paired with time-sliced GPU upload/PSO warm-up budgets (<= 2–4 ms/frame) and explicit cancellation/unload handles.
- **Tradeoff**: pop in
- **Verification**: Traverse at maximum speed; Loading animations should stay smooth, and opening menus or switching outfits won't freeze the screen.

### Level Streaming
- **Plain English**: Seamlessly loading the next neighborhood, shop interior, or road ahead of you as you walk—and quietly putting far-away areas to sleep behind you—so the world feels big and uninterrupted without loading screens or running out of memory.
- **Aliases**: world streaming, seamless open world, chunk streaming, additive scene streaming, cell streaming, level streaming
- **Common Symptoms**: I want an open village where you walk straight into shops with no loading screens; crossing between areas causes a huge stutter or empty void; buildings pop in right in front of my face when I sprint
- **Example Prompt**: Divide the world into smart neighborhood chunks that load quietly ahead of where you walk and unload far behind you, keeping memory low while letting you walk smoothly between streets and interiors without hard loading screens.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`, `technical_artist`
- **Guidance**: Partition large worlds into distance/trigger-driven streaming cells with hysteresis (load radius > unload radius to avoid thrashing on boundaries), HLOD distant proxies, async background IO + time-sliced activation (<= 2 ms/frame), and explicit player-sprint stress testing (traverse at max speed verifying zero void fall-throughs, zero hitches > 33.3 ms, and bounded RAM/VRAM). Pair with loading masking (door animations, hallways) when transitioning dense interiors on low-RAM mobile devices.
- **Tradeoff**: pop in
- **Verification**: Traverse continuously across streaming zone boundaries at maximum player speed and verify zero hitches, missing floors, or unloaded collision.

### Serialization / Deserialization (JSON, Binary, Protobuf)
- **Plain English**: Packing the live game world into a neat suitcase (a save file or network message) so it can be stored on disk or sent online, and unpacking it cleanly later—choosing human-readable suitcases (JSON) for easy editing or super-compact fast suitcases (Binary/Protobuf) for speed and tiny file sizes.
- **Aliases**: serialization, deserialization, save format, JSON, binary encoding, Protobuf
- **Common Symptoms**: Save files are gigantic or take seconds to save/load; an old save broke or crashed the game after we added a new feature; a corrupted save file crashes the game on startup
- **Example Prompt**: Pack saves and game data into a compact, version-stamped format with built-in integrity checks.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`
- **Guidance**: Match format to purpose: JSON + JSON Schema 2020-12 for authoring/config tables; compact versioned Binary / Protobuf / FlatBuffers (schema_version, magic, CRC32C/XXH3 digest) for saves, replays, and network packets. Enforce zero-trust deserialization caps (max bytes, nesting depth <= 16, collection bounds, reject NaN/Inf), hard-block unsafe serializers (pickle, .NET BinaryFormatter, raw unvalidated memcpy), and maintain pure sequential v1 -> v2 -> ... -> vN migrations per .agents/skills/game-data-architecture/SKILL.md.
- **Tradeoff**: JSON is human-diffable for config/debugging while Binary/Protobuf minimize save/packet size and parse CPU at the cost of schema versioning.
- **Verification**: Saving and loading is faster, older saves upgrade safely after patches, and a damaged file won't crash the game.

### Save State / Checkpoints
- **Plain English**: Taking a reliable, tamper-safe snapshot of everything that matters—your progress, looks, garden, relationships, and quests—so if power cuts out or you close the game mid-save, you never lose your world or wake up to corrupted progress.
- **Aliases**: save system, checkpoints, autosave, atomic save, save slots, cold-restart parity
- **Common Symptoms**: Closing the game or crashing lost my progress or corrupted my save; when I reload, some things (like furniture, makeup, or quests) didn't remember where they were; I want automatic checkpoints without freezing the game when it autosaves
- **Example Prompt**: Build crash-proof saving: the game writes to a temporary file, verifies it's complete, keeps a backup copy, and only then swaps it in—plus tests closing and reopening the game to confirm every detail returns exactly as you left it.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Implement atomic two-phase writes (.tmp -> flush -> OS fsync(file) + fsync(dir) -> atomic rename/ReplaceFileW, IndexedDB/OPFS atomic swap on Web) with rotating .bak last-known-good recovery, ruleset_rev stamping, and clean separation of transient preview drafts vs committed state. Test mid-write process kills, truncated/bit-flipped recovery to .bak, cold-restart state parity, and N -> N-1 rollback compatibility.
- **Tradeoff**: larger transactions
- **Verification**: Interrupt writes and verify all or nothing; Test mid-write process kills, truncated/bit-flipped recovery to .bak, cold-restart state parity, and N -> N-1 rollback compatibility.

### CPU-Bound vs. GPU-Bound
- **Plain English**: Figuring out whether slowness is caused by the game's "brain" having too much thinking to do (CPU-bound: lots of scripts, physics, draw-call paperwork) or the "painter" having too many pixels/effects to paint (GPU-bound: shadows, resolution, fog, sparkles)—so we fix the real culprit instead of guessing blindly.
- **Aliases**: cpu bound, gpu bound, bottleneck diagnosis, main thread vs render thread
- **Common Symptoms**: I lowered the graphics quality / resolution and FPS didn't go up at all!; lowering resolution instantly doubled FPS; the game is lagging and I don't know whether to simplify art or simplify code
- **Example Prompt**: Before cutting any visuals, check whether the slowdown was the game's brain (CPU) or painter (GPU).
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`, `technical_artist`
- **Guidance**: Measure independent CPU game/render-thread frame times vs GPU active pass times before optimizing (resolution-scaling probe: if halving render resolution improves FPS, GPU/fill-rate-bound; if FPS stays flat, CPU/draw-call/script-bound). Route CPU bottlenecks to game_programmer (pooling, DOD, jobs, culling/batching submission) and GPU bottlenecks to technical_artist (overdraw, shaders, shadows, TBDR bandwidth, LOD/HLOD).
- **Tradeoff**: synchronization bias
- **Verification**: Toggle render resolution (50% vs 150%) independently from entity simulation count while logging CPU/GPU frame times to isolate the true bottleneck.

### Frame Time Budget (e.g., 16.6ms for 60 FPS)
- **Plain English**: The strict time allowance the game gets to build each single picture—just 16.6 thousandths of a second for silky 60 FPS (or 10.8 ms on phones so they don't overheat)—split into clear slices for gameplay, shadows, characters, effects, and UI so no single feature hogs the whole pie.
- **Aliases**: frame budget, millisecond budget, 16.67ms budget, 8.33ms budget, 33.33ms budget, 65% sustained mobile budget
- **Common Symptoms**: How much stuff can we safely put in one scene?; the game drops below 60 FPS in busy areas; my phone gets super hot and slows down after 10 minutes
- **Example Prompt**: Break our frame time into strict slices across gameplay, lighting, characters, effects, and UI—leaving thermal headroom for phones—and verified the heaviest scene stays safely inside the 60 FPS budget.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`, `technical_artist`
- **Guidance**: Allocate deterministic per-subsystem ms budgets matching PRODUCTION.md hardware floors (8.33 ms 120 Hz / 16.67 ms 60 Hz desktop / 25.0 ms 40 Hz VRR / 33.33 ms 30 Hz low-tier, and 65% sustained mobile TBDR cap: 10.83 ms for 60 Hz or 21.67 ms for 30 Hz to prevent thermal throttling). Enforce hard p99 ceilings via scripts/engine_qa_pipeline.py audit-frametimes and scripts/mobile_release_pipeline.py audit-mobile-soak.
- **Tradeoff**: less visual headroom
- **Verification**: Compare worst scenes to target; Enforce hard p99 ceilings via scripts/engine_qa_pipeline.py audit-frametimes and scripts/mobile_release_pipeline.py audit-mobile-soak.

### Flame Graph / Profiler
- **Plain English**: An X-ray heat chart of a single game frame showing wide bars for whatever took the most milliseconds—letting the team pinpoint the exact slow feature in seconds instead of guessing in the dark.
- **Aliases**: flame graph, profiler, CPU profiler, GPU profiler, frame capture, Tracy profiler
- **Common Symptoms**: Something is making the game slow, find out what it is; prove what actually sped up after that optimization; why does this one room / button / cutscene lag?
- **Example Prompt**: Run a frame-by-frame X-ray on the slow area, spotted the exact two features eating over half the frame time, fixed them, and re-measured the exact same walk-through to verify the spike disappeared.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `release_engineer`, `technical_artist`
- **Guidance**: Mandate measurement-first profiling before and after every optimization using target-appropriate capture tools (Tracy, Unity Profiler / Frame Debugger, Unreal Insights [UE 5.9 Insights MCP], Godot Profiler, RenderDoc / PIX / Xcode Metal Trace / Android Perfetto, Chrome DevTools Performance). Export raw frametime CSV/JSON traces and audit deterministically via scripts/engine_qa_pipeline.py audit-frametimes (P50/P95/P99, 0 PSO hitches > 33.3 ms) before claiming a fix.
- **Tradeoff**: measurement bias
- **Verification**: Export raw frametime CSV/JSON traces and audit P50/P95/P99 latency via engine_qa_pipeline.py audit-frametimes while comparing sampled vs uninstrumented overhead.

## Studio Core (Responsiveness and multiplayer)

### Input-to-photon latency
- **Plain English**: Measure device to display queue depth
- **Aliases**: input latency, input lag
- **Common Symptoms**: controls feel delayed
- **Example Prompt**: Address Input-to-photon latency so the player sees clean results verified by: Capture press and first visible change.
- **Owning Roles**: `game_programmer`
- **Guidance**: Measure device to display queue depth
- **Tradeoff**: lower throughput
- **Verification**: Capture press and first visible change

### Systems correctness
- **Plain English**: Define legal transitions
- **Aliases**: correctness properties
- **Common Symptoms**: invalid state transitions
- **Example Prompt**: Address Systems correctness so the player sees clean results verified by: Enumerate reachable states.
- **Owning Roles**: `game_programmer`
- **Guidance**: Define legal transitions
- **Tradeoff**: specification cost
- **Verification**: Enumerate reachable states

### Liveness
- **Plain English**: Bound retries with deadlines
- **Aliases**: progress guarantee
- **Common Symptoms**: requests never finish
- **Example Prompt**: Address Liveness so the player sees clean results verified by: Inject delays and verify termination.
- **Owning Roles**: `game_programmer`
- **Guidance**: Bound retries with deadlines
- **Tradeoff**: premature timeouts
- **Verification**: Inject delays and verify termination

### Deadlock freedom
- **Plain English**: Order lock acquisition consistently
- **Aliases**: deadlock, lock ordering
- **Common Symptoms**: threads hang
- **Example Prompt**: Address Deadlock freedom so the player sees clean results verified by: Stress opposite request orders.
- **Owning Roles**: `game_programmer`
- **Guidance**: Order lock acquisition consistently
- **Tradeoff**: contention
- **Verification**: Stress opposite request orders

### Livelock
- **Plain English**: Stagger conflicting retries
- **Aliases**: retry loop
- **Common Symptoms**: busy without progress
- **Example Prompt**: Address Livelock so the player sees clean results verified by: Count completions under contention.
- **Owning Roles**: `game_programmer`
- **Guidance**: Stagger conflicting retries
- **Tradeoff**: longer waits
- **Verification**: Count completions under contention

### Starvation
- **Plain English**: Age low priority work
- **Aliases**: resource starvation
- **Common Symptoms**: jobs never run
- **Example Prompt**: Address Starvation so the player sees clean results verified by: Measure worst queue wait.
- **Owning Roles**: `game_programmer`
- **Guidance**: Age low priority work
- **Tradeoff**: priority inversion
- **Verification**: Measure worst queue wait

### Race conditions
- **Plain English**: Serialize shared writes
- **Aliases**: race condition, data race
- **Common Symptoms**: intermittent state corruption
- **Example Prompt**: Address Race conditions so the player sees clean results verified by: Shuffle thread interleavings.
- **Owning Roles**: `game_programmer`
- **Guidance**: Serialize shared writes
- **Tradeoff**: reduced parallelism
- **Verification**: Shuffle thread interleavings

### Floating-point determinism
- **Plain English**: Constrain arithmetic and precision
- **Aliases**: float determinism
- **Common Symptoms**: cross platform drift
- **Example Prompt**: Address Floating-point determinism so the player sees clean results verified by: Compare device state hashes.
- **Owning Roles**: `game_programmer`
- **Guidance**: Constrain arithmetic and precision
- **Tradeoff**: slower math
- **Verification**: Compare device state hashes

### Large-world coordinates / origin rebasing
- **Plain English**: Shift origin with all dependent transforms
- **Aliases**: origin rebasing, large world coordinates
- **Common Symptoms**: far away jitter
- **Example Prompt**: Address Large-world coordinates / origin rebasing so the player sees clean results verified by: Cross rebasing boundaries and measure drift.
- **Owning Roles**: `game_programmer`
- **Guidance**: Shift origin with all dependent transforms
- **Tradeoff**: sync complexity
- **Verification**: Cross rebasing boundaries and measure drift

### Invariants
- **Plain English**: Assert valid state after transitions
- **Aliases**: state assertions
- **Common Symptoms**: broken assumptions
- **Example Prompt**: Address Invariants so the player sees clean results verified by: Inject illegal state.
- **Owning Roles**: `autonomous_qa_engineer`
- **Guidance**: Assert valid state after transitions
- **Tradeoff**: runtime overhead
- **Verification**: Inject illegal state

### Vacuously true
- **Plain English**: Require exercised preconditions
- **Aliases**: vacuous truth
- **Common Symptoms**: tests pass without running
- **Example Prompt**: Address Vacuously true so the player sees clean results verified by: Remove all inputs and require failure.
- **Owning Roles**: `autonomous_qa_engineer`
- **Guidance**: Require exercised preconditions
- **Tradeoff**: extra fixtures
- **Verification**: Remove all inputs and require failure

### Fuzzing
- **Plain English**: Generate seeded malformed inputs
- **Aliases**: fuzz tests
- **Common Symptoms**: random crashes
- **Example Prompt**: Address Fuzzing so the player sees clean results verified by: Replay minimized failures.
- **Owning Roles**: `autonomous_qa_engineer`
- **Guidance**: Generate seeded malformed inputs
- **Tradeoff**: triage cost
- **Verification**: Replay minimized failures

### Property-based testing
- **Plain English**: Generate inputs against invariants
- **Aliases**: property tests
- **Common Symptoms**: edge cases missed
- **Example Prompt**: Address Property-based testing so the player sees clean results verified by: Seed a boundary fault and require detection.
- **Owning Roles**: `autonomous_qa_engineer`
- **Guidance**: Generate inputs against invariants
- **Tradeoff**: weak properties
- **Verification**: Seed a boundary fault and require detection

### Golden / snapshot tests
- **Plain English**: Compare deterministic fixtures
- **Aliases**: snapshot tests, golden tests
- **Common Symptoms**: unexpected output changes
- **Example Prompt**: Address Golden / snapshot tests so the player sees clean results verified by: Alter one output and verify diff.
- **Owning Roles**: `autonomous_qa_engineer`
- **Guidance**: Compare deterministic fixtures
- **Tradeoff**: brittle snapshots
- **Verification**: Alter one output and verify diff

### Regression gates
- **Plain English**: Gate known repros before merge
- **Aliases**: regression checks
- **Common Symptoms**: old bugs return
- **Example Prompt**: Address Regression gates so the player sees clean results verified by: Reintroduce a fixed fault.
- **Owning Roles**: `ci_expert`
- **Guidance**: Gate known repros before merge
- **Tradeoff**: suite duration
- **Verification**: Reintroduce a fixed fault
