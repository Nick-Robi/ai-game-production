# Group 08: Game AI & Navigation

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **36**.

## Decision Making

### Finite State Machine (FSM)
- **Plain English**: Giving a character a clear list of separate "moods" or modes—like Idle -> Walking -> Talking -> Sitting (or Patrol -> Chase -> Attack -> Stunned)—where they can only be in one mode at a time and switch cleanly when a clear rule happens.
- **Aliases**: fsm, state machine, npc states, behavior modes
- **Common Symptoms**: The guard keeps twitching rapidly back and forth between chasing me and walking away!; The villager started walking away while still stuck in their sitting/talking pose; I just want a simple enemy/villager with 3 or 4 clear behaviors
- **Example Prompt**: Organize the character's behavior into clean, one-at-a-time modes with a small buffer zone before switching—so they finish sitting or chasing cleanly without twitching back and forth on the edge of their range.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Author a clean, data-driven FSM (for 2–6 clear states) with explicit Enter() / Tick(dt) / Exit() lifecycle hooks. Route initial state entry through ChangeState() so Enter() always executes, queue transitions requested during Enter/Exit (preventing double-exit re-entrancy), and add hysteresis (distinct enter/exit thresholds, e.g., chase < 10 m, leash > 14 m) plus minimum state dwell time (0.3–0.5 s) so agents never flicker at threshold boundaries. Promote to HFSM or Behavior Trees when transitions stop fitting cleanly on one screen.
- **Tradeoff**: Simple, fast, and easy to debug for 2-6 states, but transitions explode into spaghetti as behavior complexity grows.
- **Verification**: Walk in and out of their range and check if their mood shifts feel steady.

### Hierarchical State Machine (HFSM)
- **Plain English**: Grouping related character moods inside bigger folders—for example, putting Stroll, Browse Stall, and Sip Tea inside a Daily Routine folder, so if it starts raining or the player greets them, one single rule interrupts all three cleanly without copying the rule everywhere.
- **Aliases**: hfsm, nested state machine, sub-states, ue5 statetree
- **Common Symptoms**: When I greet or stun an NPC during certain actions, they ignore me because that one sub-action forgot the interrupt rule; My character has way too many tangled arrows between states and every fix breaks another mode
- **Example Prompt**: Group the character's activities under overarching modes—like 'Daily Routine' and 'In Conversation'—so interruptions like player greetings, rain, or stuns cleanly pause whatever small task they were doing without forgetting any edge case.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Refactor flat spaghetti FSMs into an HFSM (or UE5 StateTree / Godot LimboHSM), lifting shared exits (Dead, Stunned, DialogueEngaged, WeatherShelter, Alerted) onto parent super-states so every child state inherits interruptibility automatically. Guarantee ordered bottom-up Exit() and top-down Enter() execution on cross-branch transitions with deterministic fixed-tick timestamps.
- **Tradeoff**: Shares global interrupts cleanly across grouped sub-states, adding moderate transition-order complexity over flat FSMs.
- **Verification**: Interrupt NPCs mid-substate with greetings, stuns, and weather shifts and verify parent-state transitions restore or reset cleanly without orphaned flags.

### Behavior Trees (BT)
- **Plain English**: A prioritized checklist that an AI reads from top to bottom—like "First, if I'm hurt, heal; otherwise if I see the player, fight; otherwise patrol"—so higher-priority emergencies can smoothly interrupt lower-priority chores, and behaviors can be mixed and reused across many characters.
- **Aliases**: behavior tree, bt, priority task tree, reactive ai tree
- **Common Symptoms**: The enemy keeps chasing me forever even after I hid behind a wall!; The NPC restarts their animation every split second instead of finishing their walk; I want guards, bosses, and villagers to share reusable habits but react in strict priority order
- **Example Prompt**: Build a clear priority checklist for the NPCs so urgent moments—like spotting you or taking shelter—immediately override routine habits, while completed or interrupted actions clean up properly instead of looping or stubbornly chasing after losing sight.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Build or extend the engine's native BT (LimboAI in Godot, com.unity.behavior in Unity, BehaviorTree/StateTree in UE5, or zero-GC C#/TS runtime from ai-behavior-trees-utility-ai). Enforce strict lifecycle semantics: ReactiveSelector for top-level priorities, ReactiveSequence when a leading guard condition must abort a running action on loss (CanSeePlayer? -> Chase), idempotent Reset() clearing local timers while preserving persistent Cooldown deadlines, staggered decision ticks (5–15 Hz) decoupled from 60 Hz movement, and zero per-tick allocations. Verify with headless probe-leaf unit tests asserting exact tick/reset counts.
- **Tradeoff**: Highly modular and strictly prioritized for reactive AI, but deep trees can be verbose for nuanced multi-factor scoring.
- **Verification**: Execute headless unit tests on selector, sequence, and decorator branches asserting exact tick, abort, and reset counts on condition flips.

### Utility AI
- **Plain English**: Letting a character weigh all their current options on a 0–100% gut-feeling scale—like "How tired am I? How close is the café? How much do I like this player? Is it raining?"—and naturally pick whatever feels most appealing right now, instead of stiff robot if/else rules.
- **Aliases**: utility scoring, response curves, needs-based ai, sims-style scoring
- **Common Symptoms**: My villagers / companions feel super robotic and predictable—they always do the exact same thing in the exact same order; I want NPCs to weigh multiple things at once—like weather, friendship level, hunger, and distance—to pick what feels natural; The AI keeps flip-flopping every second between two almost-equal choices!
- **Example Prompt**: Give the characters a flexible 'want-meter' that balances distance, mood, weather, and needs all at once—with a gentle commitment bonus so once they pick a cafe or tactic, they stick with it naturally instead of flip-flopping indecisively.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Implement Dave Mark normalized [0, 1] response curves (linear, quadratic, logistic/sigmoid, logit) combined via multiplicative geometric-mean compensation (score = prod + (1 - prod) * mod * prod, preserving exact 0 vetoes while preventing multi-factor collapse). Add an inertia / hysteresis bonus (+0.05–0.12 on positive scores only—never reviving a 0-vetoed action!) or temperature-clamped softmax (T ≈ 0.15–0.25) for variety, stable entity_id tie-breaking, and a toggleable dev score overlay showing top-3 options. Prefer BT-outside / Utility-inside hybrids unless modeling open-ended life-sim villagers.
- **Tradeoff**: Produces organic, non-robotic multi-factor decisions, requiring hysteresis bonuses and debug overlays to prevent indecisive flip-flopping.
- **Verification**: Observe villager or combatant decisions over 10 minutes with hysteresis enabled and confirm smooth goal commitment without rapid flip-flopping.

### GOAP (Goal-Oriented Action Planning)
- **Plain English**: Instead of scripting every step by hand, telling an AI what goal it wants (like "Have a hot cup of tea" or "Flush player out of cover") and what tools exist in the room, so it creatively chains its own multi-step plan on the fly—even improvising if you steal its favorite tool!
- **Aliases**: goap, emergent action planner, precondition-effect planner
- **Common Symptoms**: I want smart sandbox enemies or villagers who improvise clever multi-step plans when the environment changes; If I lock the front door or hide the axe, the AI just breaks instead of finding another way to reach its goal
- **Example Prompt**: Instead of locking the AI to one rigid script, give it goals and a menu of world actions so it can figure out multi-step plans on its own—and smoothly improvise a backup route if you block a door or remove an item, without ever freezing.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Use backward A* search over compact bitfield world-state structs (zero heap allocation, <= 16–32 world-state atoms) where each action defines preconditions, effects, and dynamic cost. Strict performance guard: time-slice planner queries (<= 1–2 replans/frame across the entire crowd), cache plans until a precondition invalidates, bound search depth (<= 6–8 steps), and attach a deterministic fallback action when no plan exists so agents never freeze. Use GOAP only where emergent multi-step improvisation adds visible gameplay value over a cleaner BT/HTN.
- **Tradeoff**: Enables emergent sandbox improvisation when tools or paths change, at higher planning CPU cost and harder designer predictability.
- **Verification**: Block a planned doorway or remove a required world item mid-plan and confirm the planner synthesizes a valid fallback plan within bounded CPU time.

### HTN (Hierarchical Task Network)
- **Plain English**: Teaching an AI designer-approved multi-step playbooks that break big goals into smaller steps—like "Host a Salon Visit" -> ("Greet Guest" -> "Walk to Chair" -> "Chat While Painting" -> "Admire Mirror")—so squads and bosses execute coordinated, predictable multi-step plans very fast.
- **Aliases**: htn, htn planner, hierarchical task planner
- **Common Symptoms**: I want bosses or enemy squads to run clever multi-step combos and coordinated maneuvers, without unpredictable random chaos; GOAP is too unpredictable and hard to tune—I want structured multi-step plans that run super fast
- **Example Prompt**: Set up structured multi-step playbooks for the AI so squads and bosses can chain coordinated tactics smoothly—falling back cleanly to alternate plays when conditions change, while staying fast and predictable to tune.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Implement forward-decomposition HTN planner (Compound Tasks -> ordered Methods with precondition checks -> Primitive Tasks with simulated world-state effects during planning). Cap recursion depth (<= 8), enforce deterministic method ordering, time-slice replanning on world-state invalidation, and emit plan-trace debug logs showing chosen method branches. Ideal for squad flanking plays, multi-phase bosses, and structured multi-step NPC routines.
- **Tradeoff**: Executes fast, coordinated designer-authored squad playbooks, sacrificing GOAP's completely freeform emergent chaining.
- **Verification**: Run coordinated squad encounters while disrupting mid-task preconditions and confirm clean decomposition fallback without stalling.

### Blackboard Architecture
- **Plain English**: A shared whiteboard in an AI's head (or shared by a whole squad) where its eyes and ears write down simple facts—"Saw player by the fountain 3 seconds ago", "Health is low", "Raining outside"—so its brain can read those notes cleanly without re-checking the world every split second.
- **Aliases**: ai blackboard, shared ai memory, fact store
- **Common Symptoms**: Every enemy checks line-of-sight ten times a frame from different scripts, causing huge lag and contradictory reactions; One guard spotted me, why doesn't the squad member standing right next to him know where I was last seen?
- **Example Prompt**: Give each character (and nearby teammates) a clean shared memory board where their senses post fresh facts like 'last seen spot' and 'heard a noise,' with automatic fade-out over time—cutting lag and keeping their reactions consistent.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Separate Perceive -> Blackboard -> Decide -> Move strictly. Implement typed, allocation-free per-agent + per-squad Blackboards (typed struct fields or enum-indexed fixed slots—ban Dictionary<string, object> boxing in hot loops!). Tag dynamic facts with timestamps and TTL expiry (last_known_pos, last_seen_tick, confidence_01) so stale facts decay instead of causing omniscient wall-tracking. Make every BT/Utility/FSM condition read exclusively from the Blackboard—zero raw physics raycasts inside decision leaves!
- **Tradeoff**: Decouples AI sensing from decision nodes cleanly, but untyped or unmanaged keys become hidden global state bugs.
- **Verification**: Inspect typed blackboard keys across sensory and decision nodes to confirm zero orphaned keys, stale writes, or uninitialized lookups.

### Rule-Based AI
- **Plain English**: A smart deck of "when these conditions match, do or say this" cards—sorted so the most specific match always wins—like a villager noticing it's raining and you're wearing a new look and it's their birthday, picking the exact special reaction instead of a generic hello.
- **Aliases**: expert rules, rule database, contextual bark rules, if-then rule engine
- **Common Symptoms**: NPCs repeat the same generic greeting even when huge story events or weather changes just happened!; I want characters to comment naturally on my outfit, the weather, the time of day, and who is standing nearby
- **Example Prompt**: Wire a smart matching system that checks the weather, time of day, your current look, and recent events to pick the most specific, fitting reaction or line—with cooldowns so characters don't repeat themselves.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Implement a Ruskin / Valve Left 4 Dead-style RuleDB matcher (coordinating with narrative_designer for game/narrative/ barks): query facts from the Blackboard + world state, match rules by highest criterion specificity (most matched predicates wins), apply per-rule cooldowns, once-per-session flags, and deterministic tie-breaking, and resolve in O(R) or indexed-bucket lookup (< 0.05 ms).
- **Tradeoff**: Transparent and instant for scripted triggers and barks, but rigid priority maintenance breaks down on complex tactical spaces.
- **Verification**: Trigger repeated contextual barks and reactions in sequence and verify cooldowns and recency weights prevent immediate duplicate lines.

### Director AI (Macro Pacing AI, e.g., Left 4 Dead)
- **Plain English**: An invisible movie director watching how intense, relaxed, lucky, or tired the player has been lately—gently spawning a burst of excitement when things get quiet, then dialing back for a breather afterward so every session has a memorable rhythm instead of endless flat noise.
- **Aliases**: ai director, pacing director, encounter director, dynamic pacing ai
- **Common Symptoms**: The game either throws non-stop exhausting waves at me until I burn out, or has boring 10-minute stretches where nothing happens; I want the village / dungeon to feel alive and well-paced, giving exciting surprises followed by cozy breathers
- **Example Prompt**: Add an invisible pacing director that tracks how busy or quiet your session has been, building up lively moments and then giving you natural breathers afterward—without ever secretly rigging stats against you.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Implement a Sawtooth Tension-and-Release state machine (BuildUp -> Peak -> PeakFade -> Relax) driven by an explicit, bounded Intensity metric (tracking player stress/combat activity/visit cadence/failures) with transparent caps. Strictly obey systems_designer's anti-rubber-banding rule: adjust encounter pacing, ambient events, weather beats, and breather spacing rather than secretly cheating enemy speeds or nerfing player damage. Log intensity traces for headless pacing audits.
- **Tradeoff**: Keeps tension arcs fresh across replays dynamically, requiring strict fairness clamps so spawning never feels arbitrary or cheap.
- **Verification**: Plot encounter intensity across three full playtest runs and confirm rhythmic build-peak-relax arcs with zero unfair back-to-back spike spawns.

### Dual-Brain AI
- **Plain English**: Giving a game two cooperative brains—a Big-Picture Brain (calmly planning schedules, squad strategies, or distant village errands at low cost) and a Right-Now Brain (handling smooth walking, dodging, facial expressions, and quick reactions right in front of you)—so even huge worlds feel smart without melting your device.
- **Aliases**: two-tier ai, strategic vs tactical ai, macro-micro ai, off-screen vs on-screen ai
- **Common Symptoms**: I want all 40 villagers to live out their whole daily schedule across town, even far away, without lagging the game; I want an enemy squad commander deciding big flanks while individual soldiers react immediately to grenades and cover
- **Example Prompt**: Split the AI into a calm big-picture planner for schedules and distant routines, paired with a quick reflex brain for smooth movement and immediate reactions up close—so the whole town stays alive while keeping your frame rate locked.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Decouple Strategic / Macro Brain (0.2–2 Hz staggered ticks: daily schedules, off-screen abstracted simulation / LOD, squad tactical roles, or async LLM/planner intent where permitted—never blocking main thread) from Tactical / Reactive Micro Brain (10–60 Hz deterministic local FSM/BT/steering/avoidance). Enforce seamless LOD handoff when off-screen abstracted NPCs enter the active streaming bubble (<= 1 frame pose/position reconciliation, zero pop-in inside player FOV).
- **Tradeoff**: Separates crisp moment-to-moment survival from smart long-term planning, adding synchronization complexity between tactical and strategic layers.
- **Verification**: Populate a full town with off-screen and on-screen NPCs and verify background schedules stay synchronized while active frame time stays flat.

## Pathfinding & Movement

### NavMesh (Navigation Mesh)
- **Plain English**: An invisible painted carpet over every walkable floor, bridge, ramp, and doorway that tells AI characters exactly where their feet are allowed to go—and automatically keeps them clear of walls, cliffs, and furniture.
- **Aliases**: navmesh, navigation mesh, walkable floor map, recast navmesh
- **Common Symptoms**: NPCs walk straight into furniture, try to walk through locked walls, or walk off bridges into the canal!; I moved a table / cleared the clutter boxes in the parlour, and now characters still walk around empty air—or get trapped!
- **Example Prompt**: Map out the walkable floor carpet matching your characters' real size and make furniture dynamically carve out space when placed or removed—so villagers walk cleanly through open doorways and never clip into tables or detour around cleared boxes.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`, `level_designer`
- **Guidance**: Bake Recast/Detour NavMesh (NavMeshSurface in Unity com.unity.ai.navigation; NavigationRegion3D in Godot; RecastNavMesh in UE5; recast-navigation-js in Three.js) strictly matching level_designer capsule metrics (agentRadius 0.35–0.40 m, agentHeight 1.8–2.0 m, walkableClimb 0.30–0.40 m, walkableSlopeAngle <= 45°). Use dynamic NavMeshObstacle carving (with carve-move threshold >= 0.1 m and time-sliced stationary delay 0.25 s) for runtime-placed furniture or cleared parlour boxes, and validate 100% spawn-to-objective connectivity via scripts/engine_qa_pipeline.py audit-pcg (confirming corridor width >= 2 × agentRadius).
- **Tradeoff**: Fast, smooth human-like 3D pathfinding over uneven terrain, requiring rebakes or dynamic tile updates whenever obstacles move.
- **Verification**: Place dynamic obstacles across doorways and walk NPCs across tiled boundaries to verify timely carving and zero stuck or clipped agents.

### A* (A-Star) Pathfinding
- **Plain English**: The smart GPS algorithm that finds the quickest route from where a character is standing to where they want to go—peeking toward the destination first so it doesn't waste time exploring dead ends in the opposite direction.
- **Aliases**: a-star, shortest path search, grid/graph pathfinding, pathfinding
- **Common Symptoms**: The character takes crazy long zig-zag detours, or cuts diagonally through wall corners!; When a target becomes unreachable, the whole game freezes for a second while the AI searches everywhere
- **Example Prompt**: Tune the characters' GPS so they pick clean shortest routes without clipping wall corners or freezing when a door is locked—and refresh their route smoothly instead of recalculating every frame.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Run A* over the coarsest valid graph (NavMesh polygons, coarse nav grid, or waypoint graph) with an admissible, consistent heuristic (Octile when diagonals cost √2, Chebyshev when diagonals cost 1, Manhattan for 4-way; never allow terrain cost < 1.0). Ban diagonal corner-cutting (DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES in Godot AStarGrid2D), pre-label connected regions via flood-fill to reject unreachable goals in O(1) (or cap node expansions per search), stagger repaths (0.25–0.5 s or target drift > 1.5 m), and prove admissibility automatically against Dijkstra (h = 0) across 50 random grids.
- **Tradeoff**: Finds optimal shortest paths efficiently with good heuristics, requiring time-slicing when many crowds replan simultaneously.
- **Verification**: Test multi-room routes including locked-door reroutes and confirm shortest corner-cleared paths with staggered path-refresh budgets.

### Dijkstra's Algorithm
- **Plain English**: Like ripples spreading outward from a pebble dropped in a pond, measuring the true walking distance from one spot to every reachable place on the map—super useful when an AI wants the nearest shelter, chair, or treasure without knowing which one is closest beforehand.
- **Aliases**: dijkstra, multi-goal distance map, breadth-weighted search
- **Common Symptoms**: I want the villager to run to whichever rain shelter / empty bench / shop stall is actually closest by walking—not closest 'as the crow flies' across a river!; I need to know every tile a unit can reach within 5 movement points on a tactical grid
- **Example Prompt**: Switch nearest-spot searches to measure real walking routes instead of straight-line air distance—so characters head to the shelter or bench they can actually reach fastest, not one trapped across the canal.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Use Dijkstra (h = 0, min-heap priority queue, early-exit on first goal match or max movement budget cost <= max_ap) for multi-goal queries ("nearest open bench/cover/shelter"), tactical movement-range overlays, and generating Flow Fields. Reuse pre-allocated frontier/cost arrays (0 B/frame GC) and use Dijkstra as the mathematical ground-truth oracle verifying A* heuristic admissibility.
- **Tradeoff**: Computes exact shortest paths to multiple goals at once, slower than A* for single-target queries because it explores uniformly.
- **Verification**: Query nearest reachable cover or shelter across multi-target maps with blocked bridges and verify agents pick lowest path cost rather than Euclidean nearest.

### Flow Fields / Vector Fields
- **Plain English**: Painting invisible directional arrows across every floor tile pointing toward a shared destination (like a festival stage, town gate, or player base), so hundreds of characters just look down at the arrow under their feet and flow around corners smoothly like water—with almost zero CPU cost.
- **Aliases**: flow field, vector field, crowd direction map
- **Common Symptoms**: Having 50+ enemies / festival guests all pathfind to the same spot at once makes the game lag horribly!; Big crowds all squeeze into a single-file conga line instead of flowing naturally around obstacles
- **Example Prompt**: Instead of running 50 separate GPS searches at once, paint a shared invisible flow map leading to the gathering spot—so big crowds stream smoothly around corners and fountains together without slowing down the game.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Whenever >= 25–50 agents converge on a shared goal, replace per-agent A* with a single Dijkstra Integration Field + Gradient Vector Field computed once per goal-cell change (O(grid_cells) amortized across frames). Bilinearly sample cell vectors for smooth corner rounding, pair with spatial-hash Flocking / RVO separation, and enforce wall-normal pushout on obstacle border cells so crowds never scrape walls.
- **Tradeoff**: Scales effortlessly to hundreds of units sharing one goal, at high per-goal grid memory if every unit needs a unique target.
- **Verification**: Command 100+ units toward a moving shared goal around obstacles and confirm smooth crowd streaming at flat per-frame CPU cost.

### Waypoint Graph
- **Plain English**: Placing invisible stepping-stone pins along streets, patrol loops, scenic paths, or carriage tracks connected by lines, so characters stroll along curated, designer-chosen routes instead of cutting straight across flowerbeds.
- **Aliases**: patrol nodes, connected path nodes, navigation graph
- **Common Symptoms**: Villagers cut diagonally right through my flower garden instead of staying on the cobblestone sidewalk!; The guard / carriage needs to follow a scenic patrol loop and pause at specific lookout spots; The character keeps circling endlessly around a single waypoint dot!
- **Example Prompt**: Set up curated sidewalk stepping-stones and path preferences so villagers stroll neatly along cobblestone paths and pause at scenic spots—without cutting through flowerbeds or walking in endless circles around a stopping point.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`, `level_designer`
- **Guidance**: Author lightweight directed/undirected Waypoint Graph nodes (storing position, arrival_radius >= max(0.35 m, speed * dt) to prevent waypoint orbiting, optional dwell_time, facing_dir, and context_action tag). Combine with NavMesh/steering for local obstacle clearance or encode preferred sidewalks via NavMesh Area Cost Weights (Sidewalk = 1.0, Cobble = 1.5, Garden/Grass = 6.0) so AI naturally prefers authored paths while still recovering cleanly if pushed off-route.
- **Tradeoff**: Ultra-lightweight and hand-curatable for tight corridors, but creates robotic straight-line paths compared to polygon NavMeshes.
- **Verification**: Observe patrolling villagers along curved paths and plaza stops to confirm smooth node transitions with zero corner-cutting or circling loops.

### Steering Behaviors (Seek, Flee, Arrive, Wander, Pursue, Evade)
- **Plain English**: Natural, fluid steering habits that make movement look alive instead of stiff: Seek heads toward a target; Arrive gently slows down to a smooth stop instead of slamming on the brakes; Wander meanders casually; Flee runs away; Pursue/Evade lead ahead of a moving target like a clever dog chasing a thrown ball.
- **Aliases**: reynolds steering, seek flee arrive wander, smooth ai movement
- **Common Symptoms**: NPCs slam into their stopping spot at full sprint and snap to a halt like robots!; The companion walks in jerky straight-line zig-zags or constantly overshoots behind me; Make butterflies / townsfolk / pets meander around casually instead of standing like statues
- **Example Prompt**: Upgrade character movement with smooth arrival braking, gentle turning arcs, and relaxed wandering—so villagers ease to a stop when greeting you and meander naturally instead of snapping like robots.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Implement Craig Reynolds steering primitives with priority truncation (never naive weighted sums that cancel to zero at walls: allocate avoidance budget first, then primary intent): Arrive with explicit slowing_radius (1.5–2.5 m), Wander with jitter-circle projection (continuous smooth arcs, never random frame-by-frame direction flips), Pursue/Evade clamped prediction horizon (<= 1.0 s), and turn-rate limits synced to animation turn-in-place thresholds. Critical gotcha (game-ai): never let both NavMeshAgent and custom steering overwrite the transform simultaneously—read the nav agent's desiredVelocity and feed steered velocity back cleanly.
- **Tradeoff**: Creates fluid lifelike local motion cheaply, but blind steering gets trapped in U-shaped concave obstacles without pathfinding.
- **Verification**: Test arrive deceleration, wander smoothness, and evade turns to confirm natural curving motion with zero robotic snapping or overshoot oscillation.

### Flocking (Boids: Separation, Alignment, Cohesion)
- **Plain English**: Three simple team rules that make groups of birds, fish, fireflies, or bustling crowds move gracefully together: Separation (don't bump into neighbors), Alignment (match neighbors' direction), and Cohesion (stay loosely together as a group).
- **Aliases**: boids, swarm movement, flock ai
- **Common Symptoms**: The flock of seagulls / school of koi fish / swarm of fireflies all stack into one single overlapping blob!; The birds scatter away forever instead of wheeling around the harbor together
- **Example Prompt**: Give the birds, fish, and ambient swarms personal-space, direction-matching, and stay-together instincts—so they swoop and swim in lively natural groups without collapsing into a single overlapping cluster.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Implement Craig Reynolds Boids with Spatial Hashing neighbor queries (O(N), never O(N²) pairwise loops!), tuned weight hierarchy (Separation > BoundaryAvoidance > Alignment >= Cohesion) so personal-space separation always prevents clumping, capped neighborhood count (<= 8 nearest neighbors), and soft leash bounds keeping ambient flocks inside their scenic harbor/garden zone. Run background ambient flocks on Burst jobs / worker threads or GPU compute shaders for 100+ birds/fish.
- **Tradeoff**: Generates believable birds, fish, and crowds with simple rules, requiring spatial hashing to avoid O(N^2) neighbor checks.
- **Verification**: Spawn 60+ birds or fish in an enclosed courtyard and verify cohesive swarming without agents collapsing into a single overlapping point.

### Obstacle Avoidance
- **Plain English**: Giving a walking character invisible "whiskers" sticking out in front so they notice a newly dropped crate, parked cart, or table corner ahead and smoothly step around it instead of mindlessly walking into it forever.
- **Aliases**: feeler avoidance, whisker ray avoidance, dynamic prop dodging
- **Common Symptoms**: The villager walked straight into a cart / chair and kept jogging in place against it forever!; NPCs scrape along every table corner instead of curving cleanly past furniture
- **Example Prompt**: Add forward obstacle feelers plus an automatic 'am I stuck?' check—so characters smoothly sidestep carts and corners, and if a path ever gets blocked, they gracefully pick a fresh route instead of jogging in place.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Combine static NavMesh clearance with short-range forward feeler sweeps (2–3 angled rays or spherecast length = 1.5–2.5 × speed * 0.5 s on WorldStatic | WorldDynamic), prioritized via priority truncation above Seek/Arrive. Pair with a mandatory stuck detector: if progress toward the next waypoint is < 0.5 m over 2.0 s, trigger repath; after 2 failed repaths, gracefully change state (pick an alternate bench/goal or wait politely) so zero NPCs ever soft-lock jogging against a chair.
- **Tradeoff**: Prevents units from scraping into pillars and dynamic props, but short feelers fail in dense mazes without global NavMesh planning.
- **Verification**: Drop temporary carts and props directly in front of moving NPCs and confirm smooth sidestepping plus clean rerouting when fully blocked.

### Local Avoidance (RVO / ORCA)
- **Plain English**: Polite hallway etiquette for crowds: when two characters walk toward each other on a bridge or sidewalk, both smoothly shoulder slightly aside in advance—like real pedestrians—instead of colliding head-on, ghosting through each other, or doing an awkward left-right dance.
- **Aliases**: rvo, rvo2, orca, crowd avoidance, reciprocal collision avoidance
- **Common Symptoms**: Two villagers walking down the street walk right through each other like ghosts—or lock horns head-to-head and get stuck!; A crowd of enemies / shoppers bunches into one messy pile in doorways
- **Example Prompt**: Turn on polite pedestrian passing so walking characters anticipate each other and smoothly step aside on sidewalks and bridges—while giving anyone you're talking to top priority so passersby walk neatly around them.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`, `level_designer`
- **Guidance**: Enable reciprocal velocity-obstacle local avoidance (DetourCrowd RVO in Unity NavMeshAgent.obstacleAvoidanceType / UE5 DetourCrowdAIController / Godot NavigationAgent3D.avoidance_enabled = true via RVO2 ORCA / recast-navigation-js crowd in Three.js). Assign distinct avoidance priorities (e.g., player/seated/speaking NPCs high priority so passersby step around them, never shoving a talking NPC out of frame), ensure doorways meet >= 1.6–2.0 m two-agent pass width where crowds cross (level_designer), and feed velocity_computed safely into the movement motor.
- **Tradeoff**: Eliminates crowd conga lines and ghost clipping politely, at modest per-agent velocity-obstacle solve cost and hallway deadlock tuning.
- **Verification**: Send two 20-agent crowds in opposite directions through a narrow bridge and confirm smooth mutual sidestepping with zero deadlock or interpenetration.

### Off-Mesh Links (Jump/Climb links)
- **Plain English**: Invisible "shortcut bridges" connecting two separate walkable floor areas—telling an AI "you can hop down off this porch, climb this ladder, step across stepping-stones, or pass through this opening door to get from here to there.
- **Aliases**: navlink, navmesh link, jump link, climb link, doorway transition link
- **Common Symptoms**: The enemy / companion won't jump across the small gap or drop off a tiny porch ledge to follow me!; Characters teleport instantly up ladders or slide sideways across gaps without playing a jump/climb animation
- **Example Prompt**: Link the separated ledges, steps, and doorways with special traversal connectors tied to jump and climb animations—so companions and NPCs follow you smoothly over porches and steps instead of stopping dead or teleporting.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`, `level_designer`
- **Guidance**: Place authored NavMeshLink (Unity), NavigationLink3D (Godot), or NavLinkProxy / Smart Link (UE5) connectors across valid level_designer jump/drop/ladder/doorway metrics (explicit bidirectional flag—one-way for high drops!). Bind link traversal to a dedicated animation-synced handoff (AutoTraverseOffMeshLink = false in Unity so custom parabola jump / climb / door-open montage plays cleanly without sliding or snapping, locking link occupancy if single-file like a ladder).
- **Tradeoff**: Lets AI vault ledges, drop down, and open doors seamlessly, requiring synchronized traversal animations so units do not teleport.
- **Verification**: Lead companions over porches, gaps, and ladders and confirm smooth traversal animations without dead stops or jarring teleports.

### Swept-Capsule Voxel Reservation Padding
- **Plain English**: Widening navigation obstacle margins by the character body width plus two grid cells—and checking the full body capsule along every step and endpoint—so walkers steer cleanly past corners without clipping or spinning.
- **Aliases**: swept capsule voxel padding, navmesh actor radius two voxel pad, junction elevation span guard
- **Common Symptoms**: Walkers clip their shoulders through tight railings or spin wildly after brushing a corner; Characters randomly step onto walled-off decorative courtyards
- **Example Prompt**: Pad navigation obstacles by actor radius plus two voxels, stamp closed courtyards solid, and enforce swept-capsule endpoint clearance plus a 240 deg/s turn cap.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `level_designer`
- **Guidance**: Reserve NavMesh obstacle clearances by actor_radius + 2 voxels, verify swept-capsule clearance at 0.25 m intervals plus both start/end points, enforce <= 0.25 m total elevation span across all edges meeting at a junction, and cap walker turn velocity to <= 240 deg/s.
- **Tradeoff**: Slightly narrows ultra-tight decorative alleys while eliminating corner snagging, courtyard leaks, and post-brush 1500 deg/s spin spikes.
- **Verification**: Run automated path sweeps across all spawn-to-goal routes asserting 0 capsule penetrations, <= 0.25 m junction deltas, and <= 240 deg/s yaw rates.

### Pre-Subdivided Spline Fitting (Overshoot Guard)
- **Plain English**: Breaking long straight spans into short 5-meter segments before fitting smooth curves so tracks hug their intended path tightly without swinging sideways or dipping into hillsides.
- **Aliases**: pre subdivided spline fitting, cubic spline overshoot guard, monotonic spline rail sampling
- **Common Symptoms**: Curved rails and roads swing wildly off the map where a tight bend meets a long straightaway; Vehicles drift off their rails or sink into tunnel entrances
- **Example Prompt**: Subdivide long spline spans to <= 5 m before fitting cubic curves and hold tunnel portal floors flat for 4 m so tracks and roads stay glued to the route without wild overshoot.
- **Owning Roles**: `environment_artist`, `game_programmer`
- **Guidance**: Drop near-duplicate control points (<= 0.1 m) and subdivide spans to <= 5.0 m before fitting CubicSpline, resample at 0.25 m arc-length steps (<= 0.25 m route error), hold tunnel floors flat for 4.0 m at portals with 0.25 m wall overlap, and evaluate wheel/rod kinematics from arc distance.
- **Tradeoff**: Adds extra control knots prior to interpolation while eliminating 10–20 m spline overshoot and cumulative mechanical drift.
- **Verification**: Measure maximum lateral and vertical spline deviation against control polyline and assert <= 0.25 m error and <= 0.02 m portal floor seam.

## Perception & Combat AI

### Line of Sight (LoS)
- **Plain English**: Checking whether an AI has an unobstructed view of someone—making sure walls, curtains, bushes, and closed doors genuinely hide you so characters never magically "see through walls.
- **Aliases**: los, sight check, visibility check, can see target
- **Common Symptoms**: Guards spot me right through solid brick walls and closed doors!; An enemy couldn't see me standing right in front of them just because a tiny ankle-high curb blocked my feet!
- **Example Prompt**: Fix the characters' eyesight so solid walls and closed doors reliably block their view—while checking at eye and chest height so low curbs don't make them miss someone standing right in front of them.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Run staged cheap-to-expensive perception on staggered 5–10 Hz timers writing to the Blackboard: (1) squared distance check -> (2) Vision Cone dot product -> (3) multi-point raycast from agent eye height to target head + chest (2–3 sample points, accepting any clear hit so ankle-high curbs don't blind AI while waist cover blocks torso shots) using an explicit SightBlocker layer mask (ignoring triggers, transparent glass/fences if desired, and self). On sight loss, store last_known_pos + timestamp rather than continuing to track live player coordinates.
- **Tradeoff**: Prevents unfair wall-hack AI vision, requiring staggered raycast budgets and foliage/glass layer rules so stealth feels fair.
- **Verification**: Place players behind solid walls, glass windows, and waist-high cover to confirm occlusion raycasts block wall-hacks while allowing valid peeks.

### Vision Cone
- **Plain English**: The pie-slice shape in front of a character's face showing where they can actually see—broad in front, weaker out of the corner of their eye, and blind behind their back—so sneaking up behind someone or approaching from the side feels fair and believable.
- **Aliases**: field of view, sight cone, fov cone, peripheral vision
- **Common Symptoms**: Guards have eyes in the back of their head—they spin around the second I walk quietly behind them!; I want a bright center sight zone where they spot me fast and a softer outer corner-of-the-eye zone
- **Example Prompt**: Tie each character's sight arc to the actual direction their head is facing, with sharp vision straight ahead and slower corner-of-the-eye spotting—so no one has eyes in the back of their head anymore.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Model dual-zone vision cones anchored to the head bone forward vector (not frozen capsule yaw during look-around idles!): e.g., inner acute cone (±35°–45°, 1.0× detection rate, 15–20 m range) + outer peripheral cone (±65°–80°, 0.35× detection rate, 8–12 m range) + optional tight proximity sense (1.2 m physical bump). Test cheaply via dot(headForward, dirToTarget) >= cos(halfAngle) before issuing Line of Sight raycasts. Expose debug cone wireframe for tuning.
- **Tradeoff**: Gives players clear stealth flanking opportunities, needing close-range peripheral radius so players cannot stand silently touching an AI's heels.
- **Verification**: Approach guards from behind, peripheral edges, and dead-ahead while inspecting debug frustums to confirm detection respects angle and range limits.

### Hearing Radius / Spatial Noise Emitter
- **Plain English**: Invisible sound ripples created by noisy actions—like sprinting on gravel, shattering a pot, or ringing a shop bell—that nearby characters can hear through the air and turn to investigate, while soft tiptoes stay quiet.
- **Aliases**: ai hearing, sound emitter, noise radius, footstep noise
- **Common Symptoms**: I can sprint right behind a guard or smash crates loudly and nobody turns around!; Opening a quiet drawer alerts someone three houses away through thick walls!
- **Example Prompt**: Connect footsteps, bells, and loud props to invisible sound ripples that muffle realistically through closed walls—so loud actions make nearby characters glance over or investigate, while sneaking stays genuinely quiet.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Emit lightweight, pooled NoiseEvent structs (position, loudness_radius, tag, source_id, tick) into a central spatial perception broker (zero per-frame audio polling). Query listeners inside loudness_radius via Spatial Hashing, attenuate through closed walls/doors (using level_designer portal/occlusion attenuation factor 0.3–0.5×), and write heard_at + heard_loudness to each listener's Blackboard. Keep AI noise radii decoupled from player audio volume sliders (accessibility mute must never break stealth gameplay!).
- **Tradeoff**: Makes footsteps and distractions feel reactive and systemic, requiring wall-attenuation propagation so sounds do not leak unfairly.
- **Verification**: Test crouch-walking versus sprinting and shattering objects near guards to confirm sound radius and wall attenuation trigger appropriate investigation.

### Suspicion / Alertness Meter
- **Plain English**: The rising "Huh? ... Wait a second! ... Hey!" reaction bar before an AI goes on full alert—giving players a fair split second to duck back behind cover instead of instantly getting caught on the first pixel of peek.
- **Aliases**: awareness meter, detection gauge, alertness states, stealth meter
- **Common Symptoms**: The second one toe pokes around a corner, every enemy instantly knows my exact location—it feels super unfair!; I want guards to pause, say 'who's there?', walk over to check my last spot, and calm back down if I hide
- **Example Prompt**: Replace instant mind-reading detection with a smooth curiosity-to-alert meter—so if you peek out briefly, characters glance over suspiciously first and investigate your last spot instead of instantly sounding the alarm.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Implement a continuous [0.0, 1.0] awareness accumulator with staged states (Unaware [0–0.25] -> Curious/Glance [0.25–0.60] -> Suspicious/Investigate LastKnownPos [0.60–0.99] -> Alerted [1.0]). Scale fill rate by distance, light/crouch visibility, and inner vs. peripheral Vision Cone (~0.25–0.8 s close, 1.5–2.5 s far); apply asymmetric decay after a hold delay (2–4 s out of sight) so searching feels tense but fair. Pair with clear audio/visual/UI signifiers (? -> !, head turn, bark) honoring ux_researcher accessibility cues.
- **Tradeoff**: Telegraphs fair stealth detection with thrilling close-call recovery, adding UI clarity demands so gauges read without clutter.
- **Verification**: Peek briefly from cover then hide and verify alertness rises gradually to investigate last-known position instead of triggering instant omniscient combat.

### Token / Slot System (Attack Tokens so enemies don't attack simultaneously)
- **Plain English**: Giving a group of enemies (or a crowd of villagers trying to greet you or use a bench) a limited set of "turn tickets"—so only 1 or 2 swing at you at once while the others circle menacingly, cheer, or wait their turn instead of everyone hitting you on the exact same instant.
- **Aliases**: attack tokens, aggression tokens, combat slots, engagement rings, combat slot system
- **Common Symptoms**: Five enemies all swing on the exact same frame and delete my whole health bar before I can react!; All ten customers walk into the exact same spot inside each other trying to talk to me at once
- **Example Prompt**: Add a fair turn-ticket and waiting-ring manager so only a readable number of enemies strike at once while others circle cleanly—and in peaceful areas, villagers form tidy personal-space spots around benches and counters instead of piling onto the exact same tile.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Implement a centralized deterministic Token & Engagement-Ring Scheduler (DOOM / Batman: Arkham pattern, owned jointly by systems_designer & gameplay_ai_pcg_engineer): separate melee (poolCap = 1–2) and ranged (poolCap = 1–2) token pools, concentric inner/outer orbital waiting slots (RVO flanking without conga lines), on-camera priority token-stealing with off-camera accuracy/aggression throttling, explicit lease timeouts + automatic release on stun/death/cancel, and identical slot-reservation mechanics for cozy NPC queues (benches, shop counters, salon chairs). Verify activeAttackers <= poolCap across 1,000 fixed ticks via scripts/economy_systems_harness.py audit-3cs.
- **Tradeoff**: Keeps group combat fair and readable while flanking enemies stay active, requiring strict lease timeouts so stunned foes do not deadlock combat.
- **Verification**: Simulate 6 surrounding enemies over 1,000 fixed ticks via economy_systems_harness.py and assert active simultaneous attackers never exceed the token cap.

### Tactical Cover Evaluation
- **Plain English**: Letting an AI scan nearby crates, low walls, and pillars to pick a genuinely smart hiding spot—one that actually blocks incoming shots, isn't right next to danger, and still lets them peek out cleanly.
- **Aliases**: eqs cover query, cover scoring, tactical positioning
- **Common Symptoms**: Enemies crouch on the front side of a crate facing me instead of behind it!; NPCs run all the way across the room past five closer cover spots just to stand next to a barrel
- **Example Prompt**: Teach characters to test cover spots against where threats actually are—making sure the wall sits between them and danger, preferring close uncrowded spots, and leaving them a clean angle to peek out.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`, `level_designer`
- **Guidance**: Implement a spatial EQS (Environment Query System) / grid-point cover evaluator scoring candidate annotated or NavMesh-edge cover nodes by weighted normalized criteria: (1) hard veto if exposed to primary threat's Line of Sight (dot(coverNormal, dirToThreat) < -0.5 + blocked chest ray), (2) proximity & path cost, (3) peek/firing-line availability, (4) flank safety (Influence Maps), and (5) anti-crowding reservation slot (max 1 agent per cover slot). Time-slice EQS queries (<= 1–2 agents/frame) and visualize top-scored green/red cover dots in dev overlay.
- **Tradeoff**: Makes ranged encounters feel intelligent and spatial, at EQS/raycast query cost that must be time-sliced across squads.
- **Verification**: Flank ranged enemies in a multi-cover arena and verify time-sliced cover queries relocate units behind intact directional cover without frame spikes.

### Influence Maps
- **Plain English**: An invisible heat-map blanket laid over the world showing "hot" zones (like fire, heavy danger, loud crowds, or yummy smells) and "cool" safe zones—so AI can naturally steer around dangerous choke points, find quiet cozy corners, or surround a target without hard-coding every room.
- **Aliases**: spatial heat grid, tactical heat map, danger and interest map
- **Common Symptoms**: Enemies keep marching straight through the fire puddle / sniper kill-zone one by one like lemmings!; I want shy villagers to naturally drift toward quiet sunny spots and avoid loud construction areas
- **Example Prompt**: Paint invisible danger and comfort heat-maps across the area so characters naturally route around hazards and kill-zones—or drift toward cozy, quiet spots—without needing hand-drawn rules in every corner.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Maintain coarse, low-resolution 2D/2.5D scalar grids (1–2 m cells) for orthogonal layers (Threat, AllyPresence, Hazard, SocialBuzz, Shade/Shelter), updated incrementally at 2–5 Hz with simple radial falloff + temporal decay (zero per-frame full-map flood). Sample combined linear-weighted layers inside Utility AI, Tactical Cover Evaluation, and A* traversal cost modifiers so AI naturally flanks low-threat corridors or gravitates toward pleasant spots.
- **Tradeoff**: Captures evolving battlefield danger and territory cleanly across squads, at periodic grid update and memory cost.
- **Verification**: Place hazard zones and active gunfire in an arena and verify AI routes around high-threat cells while preferring safe flanking corridors.

### Threat / Aggro Tables
- **Plain English**: An enemy's mental "who is bothering me most right now?" scoreboard—tracking damage dealt, healing, taunts, and closeness, with a sticky threshold so a tank can reliably hold attention without the boss ping-ponging wildly between players every hit.
- **Aliases**: aggro table, hate list, target priority table
- **Common Symptoms**: The boss completely ignores the tank right in its face and runs straight at the healer from one tiny spell—or switches targets wildly every second!; Enemies won't stop chasing a player who ran way across the map even while another player is hitting them
- **Example Prompt**: Give enemies a clear priority scoreboard with a steady focus threshold—so taunts and front-line fighters reliably hold their attention, target switches are clearly telegraphed, and enemies never ping-pong erratically between players.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Implement a per-agent bounded ThreatEntry table (fixed-capacity array, 0 B/frame GC) accumulating weighted damage * threat_mult + heal_threat + taunt_override with passive time decay and leash range eviction. Enforce target-switch hysteresis (classic 110% melee / 130% ranged threat overtake threshold + 1.0–2.0 s minimum lock window except hard taunts) so target changes stay legible, telegraph cleanly, and never ping-pong.
- **Tradeoff**: Makes co-op tanking and target priority predictable and tunable, requiring decay/proximity caps so enemies do not ignore immediate threats.
- **Verification**: Test tank taunts, burst damage, and healer actions in co-op combat to confirm predictable target priority, telegraphed switches, and zero ping-ponging.

## Studio Core (Nature)

### Wind animation (trunk, branch, leaf)
- **Plain English**: Vary sway by hierarchy and stiffness
- **Aliases**: wind animation, wind sway
- **Common Symptoms**: trees move as one
- **Example Prompt**: Address Wind animation (trunk, branch, leaf) so the player sees clean results verified by: Check anchored roots and branch continuity.
- **Owning Roles**: `environment_artist`
- **Guidance**: Vary sway by hierarchy and stiffness
- **Tradeoff**: vertex cost
- **Verification**: Check anchored roots and branch continuity

### Grass blades
- **Plain English**: Cluster tapered blades by distance
- **Aliases**: grass geometry
- **Common Symptoms**: grass looks flat
- **Example Prompt**: Address Grass blades so the player sees clean results verified by: Inspect ground level and aerial views.
- **Owning Roles**: `environment_artist`
- **Guidance**: Cluster tapered blades by distance
- **Tradeoff**: overdraw
- **Verification**: Inspect ground level and aerial views

### Biome / ecotope rules
- **Plain English**: Condition placement on moisture and elevation
- **Aliases**: biome rules, ecotope rules
- **Common Symptoms**: plants in wrong climates
- **Example Prompt**: Address Biome / ecotope rules so the player sees clean results verified by: Sample habitat transitions.
- **Owning Roles**: `environment_artist`, `gameplay_ai_pcg_engineer`
- **Guidance**: Condition placement on moisture and elevation
- **Tradeoff**: hard borders
- **Verification**: Sample habitat transitions

### Tree growth models (space colonization, L-systems)
- **Plain English**: Vary growth by available space
- **Aliases**: l systems, space colonization
- **Common Symptoms**: trees look identical
- **Example Prompt**: Address Tree growth models (space colonization, L-systems) so the player sees clean results verified by: Compare seeded branching and intersections.
- **Owning Roles**: `environment_artist`, `gameplay_ai_pcg_engineer`
- **Guidance**: Vary growth by available space
- **Tradeoff**: generation time
- **Verification**: Compare seeded branching and intersections

### Leaf litter
- **Plain English**: Scatter debris near canopy and shelter
- **Aliases**: fallen leaves
- **Common Symptoms**: forest floor bare
- **Example Prompt**: Address Leaf litter so the player sees clean results verified by: Check path visibility.
- **Owning Roles**: `environment_artist`, `gameplay_ai_pcg_engineer`
- **Guidance**: Scatter debris near canopy and shelter
- **Tradeoff**: clutter
- **Verification**: Check path visibility

### Erosion / hydrology
- **Plain English**: Accumulate downhill drainage
- **Aliases**: hydrology, terrain erosion
- **Common Symptoms**: rivers flow uphill
- **Example Prompt**: Address Erosion / hydrology so the player sees clean results verified by: Trace watershed paths to outlets.
- **Owning Roles**: `environment_artist`, `gameplay_ai_pcg_engineer`
- **Guidance**: Accumulate downhill drainage
- **Tradeoff**: simulation time
- **Verification**: Trace watershed paths to outlets
