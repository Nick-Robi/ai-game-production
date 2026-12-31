# Group 07: Physics, Collision & Simulation

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **36**.

## Bodies & Colliders

### Rigid Body
- **Plain English**: A solid object that does not bend or squish, and lets the game's gravity, pushes, and bumps move and tumble it naturally—like a wooden crate, a dropped lipstick tube, or a kicked barrel.
- **Aliases**: rigidbody, dynamic body, simulated object, physics prop
- **Common Symptoms**: Make the crates fall over and roll when I bump into them; The barrel just hangs in mid-air after I knock out the table under it; Stacked boxes jitter, vibrate, or explode across the room when touched
- **Example Prompt**: Turn the crates into real physical objects that react to gravity and bumps, balanced their weight so stacks stay steady instead of shaking, and let them settle completely still when resting.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Assign dynamic rigid-body simulation running strictly in fixed timestep (60 Hz / 120 Hz) with built-in render interpolation (Rigidbody.interpolation = Interpolate in Unity; physics_interpolation = true in Godot). Configure realistic mass ratios (keep stacked/contacting mass ratios <= 1:10 to avoid solver explosion), explicit sleeping thresholds (sleepThreshold / linear+angular sleep velocity) so resting props consume 0 CPU and stop micro-twitching, appropriate inertia tensor (derived from convex hull, not concave mesh), and velocity/depenetration clamps. Never move a dynamic rigid body by overwriting transform.position directly.
- **Tradeoff**: Delivers emergent physical tumbling automatically, but uncapped stacks and extreme mass ratios cause solver jitter and CPU spikes.
- **Verification**: Try pushing into a stack and see if the weight feels right—too heavy or too light?

### Kinematic Body
- **Plain English**: A solid moving object—like an elevator, sliding door, rotating carousel, or hinged mirror lid—that follows an exact planned path and can push other things around, without ever getting knocked off course by bumps or gravity.
- **Aliases**: kinematic rigidbody, animatable body, moving platform body, script-driven collider
- **Common Symptoms**: The moving platform falls down or tilts sideways when the player steps on it; When the sliding door closes, the player clips through it instead of being pushed out; The elevator teleports in jerky steps and drops the player through the floor
- **Example Prompt**: Set the moving platform and doors to follow their exact path smoothly while carrying and gently pushing characters out of the way—so stepping on them won't tip them over or let you slip through the floor.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Configure as kinematic/animatable body (Rigidbody.isKinematic = true moved via MovePosition/MoveRotation in FixedUpdate; Godot AnimatableBody3D with sync_to_physics = true; Unreal Mobility = Movable with physics sweep; Three.js Rapier RigidBodyType.KinematicPositionBased). Compute implicit linear/angular platform velocity per fixed tick so standing players and dynamic props inherit surface velocity cleanly without penetration or slip. Pair with CharacterController carry-velocity transfer and interpolation.
- **Tradeoff**: Guarantees exact platform/door paths without tipping, but requires explicit velocity transfer so standing characters do not slip off.
- **Verification**: Ride it up and down and let me know if standing on it feels locked-in.

### Static Body
- **Plain English**: Permanent, immovable scenery like floors, walls, cliffs, and buildings that never move, costing almost zero performance while reliably blocking everything that touches them.
- **Aliases**: static collider, world geometry collider, immovable collider
- **Common Symptoms**: The whole floor dropped into the void when I pressed play!; Adding lots of decorative walls made the game super slow; The walls shifted slightly when a heavy prop hit them
- **Example Prompt**: Lock all permanent walls, floors, and terrain as immovable world solids so nothing can budge them and the game stays fast even in detailed rooms.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Author immovable world architecture as static bodies (StaticBody3D in Godot; collider without Rigidbody and marked Static in Unity; Mobility = Static in UE5; Fixed rigid body in Rapier/Jolt static broad-phase layer). Keep static colliders in the dedicated static broad-phase tree (never moving static colliders at runtime, which forces expensive BVH rebuilds and breaks sleep states; promote any movable door/prop to a Kinematic Body).
- **Tradeoff**: Lowest CPU and broad-phase cost for permanent terrain/walls, but moving static colliders at runtime triggers expensive tree rebuilds.
- **Verification**: Walk along the walls and corners to check there are no invisible gaps.

### Soft Body
- **Plain English**: An object that bends, squishes, sags, or wobbles when pushed—like a fluffy pillow, flowing skirt, bouncy slime, curtain, or makeup puff—instead of staying stiff like wood or metal.
- **Aliases**: deformable body, squishy physics, elastic mesh, cloth & jello simulation
- **Common Symptoms**: The cushion/curtain/slime looks rock-hard when you poke or walk into it; Her skirt and ribbons look frozen like cardboard when she turns around; The squishy object exploded into spaghetti triangles when it hit a wall
- **Example Prompt**: Give the fabric and soft props gentle flex and wobble so they drape and squish naturally when you move or bump them, with safety limits so they never stretch wildly or snag through the character.
- **Owning Roles**: `game_programmer`, `technical_animator`
- **Guidance**: Select the lightest solver meeting visual fidelity and hardware budget (PRODUCTION.md mobile/desktop thermal floor): use proxy bone chains / Verlet Integration / SpringBone (~4.1 µs/char) for ribbons/hair/tails, XPBD cloth (MagicaCloth 2, Chaos Cloth, Godot SoftBody3D, or prototype nedo-unity-cloth) for hero skirts/drapes, or tetrahedral/pressure XPBD soft bodies for squishy props. Enforce >= 1.5 mm body clearance, distance/strain limits, sub-stepping (2–4 XPBD substeps), capsule proxy colliders (never raw high-poly meshes), teleport ResetDynamics guards, and LOD disable thresholds (LOD2+ fallback to baked skinning). Cross-link Cloth simulation (TSV L279).
- **Tradeoff**: Adds tactile cloth, cushion, and jelly motion, at significantly higher solver CPU cost and clipping risk than rigid proxies.
- **Verification**: Spin around quickly and check if the movement feels soft and clean.

### Character Controller
- **Plain English**: The invisible, purpose-built movement body that guides how a playable character or walking NPC glides over floors, climbs stairs, stops on steep slopes, and slides smoothly past walls—giving crisp video-game control instead of clumsy tumbling like a falling crate.
- **Aliases**: kinematic character motor, player capsule motor, character body
- **Common Symptoms**: My character tips over sideways like a bowling pin when hitting a rock; I get snagged on tiny curb steps or get stuck glued to walls when walking diagonally; My character slides down gentle hills even when I'm not pressing anything
- **Example Prompt**: Set up a dedicated character movement body so your hero stays upright, steps smoothly over low curbs and stairs, slides cleanly along walls instead of snagging, and holds steady on gentle slopes.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Implement a dedicated kinematic capsule motor (Unity CharacterController or custom KinematicCharacterMotor; Godot CharacterBody3D with move_and_slide(); UE5 UCharacterMovementComponent / Mover 2.0; Jolt CharacterVirtual) locked to level_designer Metric Gym specs (agentRadius 0.35–0.40 m, agentHeight 1.8–2.0 m, stepOffset / walkableClimb 0.30–0.40 m, slopeLimit <= 45°, skinWidth 0.02–0.05 m, grounded snap raycast, ceiling headroom check before step-up, and collide-and-slide iterative depenetration). Decouple from dynamic Rigid Body tipping while applying controlled push impulses to dynamic props on contact. Cross-link Step-up / step offset (L18), Slope handling (L19), Corner correction (L16).
- **Tradeoff**: Provides crisp responsive stair-climbing and slope footing, sacrificing automatic rigid-body tumbling and requiring manual prop push forces.
- **Verification**: Walk up the stairs, brush against walls, and test a steep hill to see how natural the footing feels.

### AABB (Axis-Aligned Bounding Box)
- **Plain English**: The simplest invisible rectangular cardboard box drawn strictly straight along North-South-East-West-Up-Down around an object, used by the game to very quickly check if two things are even close enough to touch.
- **Aliases**: axis aligned box, world-aligned bounds, aabb
- **Common Symptoms**: When I rotate a long diagonal fence or table, I bump into invisible air far away from its corners; Checking collisions across hundreds of props is slowing down the frame rate
- **Example Prompt**: Reserve fast axis-aligned bounding boxes for broad-phase overlap checks and fit rotated props with tight oriented bounds so players only collide with visible geometry.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Use AABB (Bounds in Unity, AABB in Godot, FBox in UE5, THREE.Box3 in Three.js) exclusively for ultra-fast broad-phase culling, frustum checks, and axis-aligned architectural rooms/crates (6 scalar comparisons per overlap test). Never use an unrotated world-space AABB as the final gameplay narrow-phase hitbox for rotated slender props (fences, swords, benches, vehicles)—promote rotated thin solids to OBB, Capsule Collider, or Convex Hull to eliminate ghost air corners.
- **Tradeoff**: Fastest possible overlap test, but loose axis-aligned corners over-estimate rotated diagonal objects.
- **Verification**: Rotate angled furniture and props in collider-debug view to verify world-aligned boxes are reserved for broad-phase while narrow collision hugs rotated edges.

### OBB (Oriented Bounding Box)
- **Plain English**: An invisible rectangular box that rotates right along with the object inside it—like a tilted ramp, slanted sign, vanity table, or diagonal sword—so bumping it matches its real edges even when turned at an angle.
- **Aliases**: rotated box collider, local box collider, oriented box
- **Common Symptoms**: That angled table / diagonal bridge / tilted picture frame has invisible padding around it; I need a simple rectangular collider that rotates properly with my furniture
- **Example Prompt**: Replace the loose invisible bounds with a snug rectangular collision shape that turns at the exact same angle as the furniture, so you can walk right up to angled tables and compact edges without hitting empty air.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Use local-space rotated box primitives (BoxCollider on rotated transform in Unity; BoxShape3D in Godot; UBoxComponent in UE5; OBB / SAT or Rapier rotated cuboid in Three.js) resolved via Separating Axis Theorem (SAT) / GJK-EPA in narrow-phase. Prefer OBB over Concave / Mesh Collider for rectangular furniture, doors, compact lids, ramps, and walls (10–50× faster narrow-phase and zero thin-triangle tunneling).
- **Tradeoff**: Fits rotated rectangular crates and vehicles tightly, at higher separating-axis math cost than AABBs.
- **Verification**: Walk tightly alongside rotated tables and diagonal crates to confirm contact occurs directly on visible edges without phantom empty-air collisions.

### Bounding Sphere
- **Plain English**: An invisible ball centered on an object—the fastest possible shape to test in any direction, great for rolling balls, pickup ranges, or quick "is anything near me?" checks.
- **Aliases**: sphere collider, proximity bubble, radius check
- **Common Symptoms**: I want an invisible bubble around items so the player can pick them up from any side; The rolling ball/orb catches on flat ground or wobbles weirdly when it rolls
- **Example Prompt**: Wrap the rolling orbs and pickup ranges in smooth invisible spheres so balls roll cleanly without snagging and nearby interaction checks stay instant from every direction.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Use SphereCollider / SphereShape3D / USphereComponent / THREE.Sphere for isotropic rolling projectiles/orbs, early-out proximity tests ((p1 - p2).sqrMagnitude <= (r1 + r2)^2, avoiding sqrt), and broad-phase bounding approximations. Avoid using a single sphere for tall humanoids or flat tables where vertical/horizontal aspect ratios exceed 1.5:1.
- **Tradeoff**: Rotation-invariant and ultra-fast distance test, but wastes huge empty volume around long thin objects.
- **Verification**: Roll spherical props down slopes and trigger radial proximity checks to verify smooth rolling with zero snagging and consistent radius detection.

### Capsule Collider
- **Plain English**: An invisible pill shape (a cylinder with rounded domes on top and bottom) used around standing characters and limbs so their feet glide up stairs and their shoulders smoothly slide past doorframes instead of snagging on sharp corners.
- **Aliases**: pill collider, character capsule, rounded cylinder collider
- **Common Symptoms**: My character gets caught on doorframes, table corners, or stair edges; Characters' arms or feet poke way inside walls, or they stop way too far from doorways
- **Example Prompt**: Fit your character and limbs with smooth rounded pill-shaped collision bounds sized to your doorways and stairs, so you glide past corners and walk up steps cleanly without getting hooked on edges.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Standardize humanoid movement and spring-bone body blockers on CapsuleCollider / CapsuleShape3D / UCapsuleComponent sized to level_designer metrics (radius = 0.35–0.40 m, height = 1.80–2.00 m, pivot at feet y = 0, center at y = height / 2). Ensure all doorways (>= 1.2 m) and corridors (>= 2 × agentRadius + clearance) respect the capsule radius. For cloth/hair spring-bone colliders (torso, head, thighs, upper arms), use lightweight analytical capsule arrays rather than skinned mesh colliders.
- **Tradeoff**: Glides smoothly over stairs and corners without snagging edges, approximating torso/legs rather than exact limb silhouettes.
- **Verification**: Walk, sprint, and slide against wall corners and stair risers to confirm smooth gliding with zero edge-catching or step-snagging.

### Convex Hull
- **Plain English**: An invisible shrink-wrapped shell pulled tight around an oddly shaped moving object (like a curved chair, rock, or ornate perfume bottle) with no inward dents—allowing it to tumble and bounce accurately while staying fast to simulate.
- **Aliases**: convex collider, shrink-wrapped collider, vhacd compound convex
- **Common Symptoms**: My curved prop needs to roll and tip over naturally, but a plain box feels way too clunky; The engine threw an error or froze when I put a detailed mesh collider on a moving object; A hollow archway or U-shaped bowl got blocked by an invisible wall across the opening!
- **Example Prompt**: Build a tight shrink-wrapped collision shell for the moving props so they tumble realistically, and split hollow shapes like arches and open boxes into separate pieces so you can actually walk or reach inside the opening.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Generate simplified convex hulls (<= 64–256 triangles per hull; MeshCollider.convex = true in Unity; ConvexPolygonShape3D / -convcolonly in Godot; UCX_ prefix in UE5) for dynamic rigid-body props. When an object has deliberate cavities (archways, open boxes, bowls, doorways, L-shaped counters), NEVER apply a single convex hull (which shrink-wraps over the opening!)—run V-HACD / CoACD convex decomposition into a compound set of 2–12 primitive boxes/convex hulls (UCX_<Name>_01..N / Godot sibling CollisionShape3Ds).
- **Tradeoff**: Fast stable dynamic collision closely hugging props, but bridges concave openings like doorways or bowls unless decomposed.
- **Verification**: Drop dynamic props onto stairs and test walking through compound-hull arches to confirm realistic tumbling without blocking hollow interior openings.

### Concave / Mesh Collider
- **Plain English**: Using the actual 3D surface triangles of a shape—including all its dents, holes, arches, and curved contours—as the physical wall or touchable surface, ideal for static terrain or painting directly onto a 3D face, but too heavy for tumbling objects.
- **Aliases**: triangle mesh collider, trimesh collider, exact mesh collision
- **Common Symptoms**: My makeup brush / laser pointer isn't touching the exact curve of the character's cheek or nose; I can't walk under the curved bridge arch or into the carved cave; Adding exact mesh collision to every small prop tanked my frame rate
- **Example Prompt**: Use exact surface-hugging collision only where precision matters—like caves, curved terrain, and the face surface your brush paints on—while keeping moving props on fast lightweight shapes so the game stays smooth.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Restrict non-convex MeshCollider (convex = false in Unity; ConcavePolygonShape3D / -colonly in Godot; ComplexAsSimple in UE5; three-mesh-bvh BVH-accelerated trimesh in Three.js) strictly to static terrain, intricate non-moving architecture, or dedicated raycast-only query layers (e.g., SGMaka's 3D face painting MeshCollider on an isolated MakeupSurface layer). Enforce authored simplified collision proxy meshes (10–25% of visual triangle count) with watertight welded normals and backfaces where needed; forbid dynamic Rigid Body + non-convex trimesh pairings (unstable/unsupported in PhysX/Jolt).
- **Tradeoff**: Matches exact static room and terrain geometry, but is too slow and unstable for dynamic colliding rigid bodies.
- **Verification**: Verify static terrain/architecture mesh colliders block penetration accurately while profiling physics step time to confirm zero dynamic concave bodies exist.

### Trigger Volume
- **Plain English**: An invisible walk-through zone—like a doorway sensor, cutscene tripwire, garden plot boundary, or save checkpoint—that doesn't block you at all, but silently notices the moment you step inside or leave so the game can react.
- **Aliases**: sensor volume, overlap zone, area trigger, event box
- **Common Symptoms**: I want music to change / a prompt to pop up / a door to open automatically when I walk near it; I hit an invisible brick wall right where the cutscene or room transition is supposed to start!; Walking into the shop doorway triggers the welcome event twice or never turns off when I leave
- **Example Prompt**: Place an invisible walk-through sensor zone at the doorway so it opens prompts and room events the instant you cross it—with zero invisible wall blocking you and clean cleanup when you step back out.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Configure non-blocking sensor volumes (Collider.isTrigger = true in Unity; Area3D/Area2D in Godot; OverlapOnlyPawn / TriggerBox in UE5; Rapier Sensor collider in Three.js) on a dedicated Triggers collision layer whose mask filters strictly to the intended actor layers (Player, NPC). Ensure at least one participating object holds a kinematic/dynamic body (PhysX/Godot callback requirement), implement idempotent OnEnter/OnExit reference-counted tracking (handling multi-collider actors and teleport/disable edge cases where OnExit is skipped), and never leave isTrigger = false on event zones.
- **Tradeoff**: Cheap event zones for pickups, dialogue, and checkpoints, requiring clear layer masks so stray props do not fire player events.
- **Verification**: Cross doorway and event trigger zones repeatedly (enter, stay, exit) to confirm reliable firing with zero physical blocking and clean exit cleanup.

### Collision Layers & Masks
- **Plain English**: A simple rule chart that decides which groups of things bump into each other and which pass straight through—for example, letting rain drops ignore the player's camera, letting bullets pass through friendly teammates, or keeping makeup brush hits strictly on the face.
- **Aliases**: collision matrix, physics layers, collision channels, layer filtering
- **Common Symptoms**: My camera zooms right into my head whenever a butterfly, pickup, or invisible trigger is behind me; My own projectiles blow up immediately inside my character; The click/brush ray hits an invisible trigger box instead of the object behind it
- **Example Prompt**: Organize objects into clean interaction groups—so your camera ignores triggers and decorative props, clicks go straight to the surface you're aiming at, and characters only collide with solid things that should actually block them.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Define a canonical, version-controlled named bitmask table (single source of truth matching DynamicsManager.asset in Unity, [layer_names] in project.godot, DefaultEngine.ini Trace/Object Channels in UE5, and Rapier collision groups in Three.js): e.g., WorldStatic, WorldDynamic, Player, NPC, Interactable, Trigger, CameraBlocker, Projectile, Ragdoll, MakeupSurface. Enforce symmetric layer-vs-mask audit checks (catching one-sided misconfigurations), pass explicit LayerMask + QueryTriggerInteraction.Ignore to every raycast/shapecast, and exclude Trigger/Pickup/Debris from camera spring-arm collision channels.
- **Tradeoff**: Cuts unnecessary physics pair checks and prevents self-collision bugs, requiring a documented matrix to avoid silent pass-throughs.
- **Verification**: Run a layer-matrix audit checking symmetric collision pairs and confirm raycasts pass explicit LayerMasks ignoring non-target trigger layers.

## Queries & Dynamics

### Raycasting
- **Plain English**: Shooting an invisible, instant laser beam from one spot in a straight line to find the very first solid surface it touches—used for clicking objects with a mouse/finger, checking if your character's feet are touching the ground, or painting directly onto a 3D face.
- **Aliases**: line trace, ray query, laser check, hitscan ray
- **Common Symptoms**: Clicking on the compact / furniture / character doesn't pick the right thing, or clicks right through it; My character thinks they're still floating in mid-air even when standing on the floor; The brush cursor misses the cheek when I rotate the camera
- **Example Prompt**: Aim the invisible targeting beam specifically at the clickable/paintable surfaces while ignoring invisible helper zones, so tapping, hovering, and brush strokes land on the exact spot under your cursor.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Issue targeted Physics.Raycast / RaycastNonAlloc (Unity 0 B/frame GC), PhysicsDirectSpaceState3D.intersect_ray (Godot), LineTraceSingleByChannel (UE5), or THREE.Raycaster accelerated with three-mesh-bvh (Three.js). Always pass an explicit LayerMask, explicit maxDistance, QueryTriggerInteraction.Ignore (unless querying triggers), and hitBackfaces = false (except intentional inside-mesh checks). Cache hits per fixed tick or input event, never allocating hit arrays every frame in hot loops.
- **Tradeoff**: Instant zero-width line queries for hitscan and ground snaps, but thin rays can miss small targets unless widened to shapecasts.
- **Verification**: Click, hover, and shoot across overlapping foreground and background objects to confirm ray hits resolve on the exact surface under the cursor.

### Spherecast / Shapecast
- **Plain English**: Instead of a razor-thin laser beam, pushing an entire invisible ball, pill, or box along a path to see what it would bump into first—used so cameras don't clip through walls, melee swings feel generous, and characters don't snag on narrow cracks.
- **Aliases**: sweep test, thick raycast, capsule cast, box cast
- **Common Symptoms**: The camera still pokes halfway into walls at steep corners; My character's feet fall between tiny floorboards or miss thin stair edges; Clicking small objects or swinging a weapon misses by a hair even though it looked like a hit
- **Example Prompt**: Widen the invisible check from a thin laser into a smooth ball/pill sweep so the camera stays cleanly clear of walls at every angle and footing/interactions don't miss on thin edges or narrow gaps.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Replace fragile razor-thin raycasts with volumetric sweeps (Physics.SphereCast/CapsuleCast/BoxCast NonAlloc in Unity; PhysicsDirectSpaceState3D.cast_motion/rest_info or ShapeCast3D in Godot; SweepSingleByChannel in UE5; Rapier castShape in Three.js). Use a 0.15–0.25 m spherecast for third-person camera spring-arms (preventing near-plane wall clipping), a foot-width spherecast for ground snapping across grates/stairs, and a capsule sweep for dash/teleport clearance validation. Guard against initial-overlap zero-distance hit quirks (which return hit.point = (0,0,0) in PhysX!).
- **Tradeoff**: Catches ledges, walls, and wide melee sweeps reliably without thin-ray misses, at higher sweep cost than single raycasts.
- **Verification**: Orbit the third-person camera through narrow alleys and sweep character feet over thin ledges to confirm zero wall clipping or missed thin surfaces.

### Overlap Query
- **Plain English**: Instantly asking "what is inside this invisible bubble or box right now?"—like checking which villagers are within greeting range, which boxes are near a broom sweep, or which enemies get hit by an explosion.
- **Aliases**: overlap sphere, overlap box, area query, instant proximity check
- **Common Symptoms**: Show me the nearest person or object I can interact with when I press E / tap; The explosion / splash radius missed enemies standing right next to it, or caused a lag spike; Checking what's nearby every frame is making the game stutter on mobile
- **Example Prompt**: Set up an instant, lag-free nearby-object scan that finds the closest interactable person or item inside your reach bubble cleanly every time—even on mobile—without hitching.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Execute zero-allocation overlap tests (Physics.OverlapSphereNonAlloc / OverlapBoxNonAlloc into pre-allocated fixed arrays in Unity; PhysicsDirectSpaceState3D.intersect_shape in Godot; OverlapMultiByChannel in UE5; Rapier intersectionsWithShape in Three.js) filtered by strict LayerMask. Guard against buffer truncation (verify count < buffer.Length or increase pool), run at staggered interaction cadences (10–20 Hz for prompts, exact fixed tick for AoE combat), and sort deterministically by distance + stable entity_id to pick the highest-priority target.
- **Tradeoff**: Cleanly finds all bodies inside an explosion or aura volume, requiring non-allocating buffer APIs to avoid GC frame spikes.
- **Verification**: Trigger crowded AoE and interaction-radius scans against a fixed pre-allocated buffer and assert hit count never silently truncates active targets.

### Swept Collision / Continuous Collision Detection (CCD)
- **Plain English**: Tracking the entire streak a fast-moving object travels between frames—not just its start and end dots—so fast balls, arrows, thrown items, or dashing characters can never magically skip straight through thin walls or floors.
- **Aliases**: ccd, swept collision, continuous physics, continuous collision detection
- **Common Symptoms**: Fast projectiles / thrown objects / dashing characters fly straight through walls or floors!; When I drop a small item from high up, it disappears straight through the tabletop
- **Example Prompt**: Turn on full-path tracking for fast and small moving objects so they check every inch between frames and stop cleanly against thin walls and tabletops instead of passing through them.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Enable selective CCD strictly on small/fast bodies where max_speed / physics_tick_rate >= thinnest_wall_thickness: Unity CollisionDetectionMode.ContinuousSpeculative (cheap, handles dynamic-vs-dynamic) or ContinuousDynamic (fast-vs-fast); Godot 3D RigidBody3D.continuous_cd = true (Jolt/GodotPhysics3D) and Godot 2D CCD_MODE_CAST_RAY (NOTE verified physics-tuning gotcha: Godot 4.7.2 CCD_MODE_CAST_SHAPE failed 2D thin-wall tunnel tests while CCD_MODE_CAST_RAY passed!); UE5 bUseCCD = true; Rapier setCcdEnabled(true). Pair with a hard MAX_SPEED clamp and automated headless tunnel test (physics-tuning pattern). Do NOT blindly enable CCD on slow bulky props (wastes CPU broad-phase sweeps).
- **Tradeoff**: Stops fast bullets and dashes from tunneling through thin walls, at extra broad-phase sweep CPU cost; enable only on fast bodies.
- **Verification**: Try throwing or dashing at the thinnest wall to confirm nothing slips past.

### Discrete Collision Detection
- **Plain English**: The fast, everyday way games check collisions—freezing the world like flipbook pages (usually 60 times a second) and checking if anything overlaps on each snapshot; super fast for walking and normal props, as long as nothing moves faster than its own width per snap.
- **Aliases**: step-by-step collision, standard collision detection
- **Common Symptoms**: Turning on continuous physics for every single crate and pebble tanked the frame rate; Normal walking and slow props feel fine, why would anything ever clip through a wall?
- **Example Prompt**: Keep normal walking and everyday props on fast snapshot collision checks to protect your frame rate, while sizing walls thick enough and capping frame jumps so slow objects stay solid without wasting performance.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Keep Discrete (CollisionDetectionMode.Discrete in Unity; continuous_cd = false in Godot; default UE5 Chaos) as the baseline for >= 90% of bodies whose per-tick displacement v * dt < 0.5 * min(body_radius, wall_thickness). Maintain minimum wall thickness (>= 0.20 m in 3D greybox) and clamp max_physics_steps_per_frame (Godot default 8; Unity Maximum Allowed Timestep) so a single frame hitch never turns discrete steps into giant teleport leaps.
- **Tradeoff**: Very cheap per tick for normal-speed bodies, but fast objects can skip clean through thin geometry between ticks.
- **Verification**: Benchmark physics step cost on slow-moving props and verify zero resting interpenetration or unnecessary CCD overhead on low-speed bodies.

### Tunneling
- **Plain English**: The classic glitch where a fast-moving object (or a falling character during a lag spike) jumps from one side of a thin wall or floor to the other between snapshots without ever realizing it hit the wall.
- **Aliases**: pass-through bug, wall clipping at speed, bullet through paper bug
- **Common Symptoms**: I fell straight through the floor when the game lagged for a second!; The ball went right through the fence / table without bouncing; My character clipped out of bounds when dashing into a thin corner
- **Example Prompt**: Turn on continuous swept collision for fast projectiles and dashing characters, thicken thin walls, and clamp huge frame spikes so fast objects can never pass through solid surfaces.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Diagnose and eliminate tunneling via a 4-layer defense: (1) Clamp frame delta (<= 0.10–0.25 s / max_physics_steps_per_frame); (2) Thicken thin floor/wall static colliders (>= 0.20–0.30 m extruded away from visible face so discrete center-crossing cannot push bodies out the far side); (3) Cap terminal velocity (MAX_SPEED) and enable CCD (ContinuousSpeculative/ContinuousDynamic/CCD_MODE_CAST_RAY) on fast/small bodies or convert bullets to swept raycasts; (4) Add an automated headless tunnel-test assertion firing the fastest body at the thinnest wall (0 pass-throughs).
- **Tradeoff**: Fixing tunneling via CCD, capped MAX_SPEED, and thicker walls eliminates pass-through glitches at modest collision sweep overhead.
- **Verification**: Fire maximum-speed projectiles and dash characters directly at thin walls under simulated frame hitches and assert zero pass-through events.

### Broad-Phase vs. Narrow-Phase
- **Plain English**: The game's smart two-step shortcut for checking bumps: Step 1 (Broad-Phase) quickly tosses out everything across the map that isn't even close; Step 2 (Narrow-Phase) only runs detailed shape-against-shape math on the handful of neighbors actually touching.
- **Aliases**: two-stage collision pipeline, coarse vs exact collision
- **Common Symptoms**: The game slows to a crawl whenever I put 200 props or NPCs in the village; Physics CPU time explodes exponentially as I add more items to the room
- **Example Prompt**: Reorganize collision checks into a fast rough sort followed by exact checks only for touching neighbors—and took unnecessary collision boxes off purely decorative background objects—so adding lots of village details won't slow the game down.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Prevent O(N²) pair checks by ensuring static vs. dynamic broad-phase separation (Jolt dual broad-phase layers; PhysX Multi-Box Pruning / ABP; Godot Jolt BVH), disabling physics on purely decorative props (zero colliders on unreachable background meshes), putting distant/stationary bodies to sleep, keeping narrow-phase primitives simple (Box/Sphere/Capsule/Convex over Concave), and profiling broad-phase vs. narrow-phase ms budgets in Unity Profiler / Tracy / Unreal Insights (<= 1.5–2.0 ms/frame physics ceiling).
- **Tradeoff**: Two-stage pruning scales physics to thousands of bodies cheaply, provided broad-phase structures stay balanced and static bodies stay static.
- **Verification**: Profile physics pair-count scaling with 500+ scene colliders to confirm broad-phase prunes distant pairs before expensive narrow-phase tests.

### Spatial Hashing
- **Plain English**: Dividing the world into an invisible checkerboard of equal-sized squares and dropping each object's name tag into the squares it touches—so finding nearby items, crowd neighbors, or pickups takes one instant glance instead of checking the whole map.
- **Aliases**: uniform grid hash, cell grid lookup, spatial grid
- **Common Symptoms**: Having 100 villagers / collectibles / particles check distance to each other makes the frame rate tank; I need a super fast way to find everything within 3 meters of the player without using heavy engine physics
- **Example Prompt**: Instead of having every character check every other character across the whole village, sort them into invisible neighborhood tiles so each one only checks its immediate block—keeping crowds and nearby scans silky smooth.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Implement an allocation-free flat spatial hash grid (cell_size ≈ 1.5–2.0 × max_query_radius or 2 × largest_agent_diameter) using integer cell hashing (ix * 73856093 ^ iy * 19349663 ^ iz * 83492791) backed by reusable bucket pools (0 B/frame GC). Ideal for uniform-scale crowds, boids/RVO neighbor lookup, 2D/3D bullet hell, and garden/pickup grids. Avoid when object sizes vary by > 10× (where large objects spam dozens of cells—use BVH or hierarchical grids instead).
- **Tradeoff**: O(1) uniform-grid neighbor lookup ideal for uniform particle/crowd sizes, but degrades when tiny and massive colliders mix.
- **Verification**: Benchmark neighbor queries with 500+ crowded agents to confirm O(1) cell lookups stay within frame budget with zero per-frame heap allocations.

### Quadtree
- **Plain English**: Splitting a flat map into 4 quadrants, and splitting busy areas into 4 smaller squares again and again—so empty meadows stay one big cheap chunk while crowded town squares get finely organized for fast lookups.
- **Aliases**: 2d spatial tree, adaptive 2d grid
- **Common Symptoms**: My huge 2D map / top-down world has lots of empty ocean/plains and crowded towns, and checking objects in view is slow; Finding nearby buildings or crops on the world map lags when I zoom out
- **Example Prompt**: Organize the flat world map into nested smart zones—big regions for open space, tight zones for crowded areas—so searching for nearby crops, buildings, or markers stays instant even as the map grows.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Use a bounded-depth Quadtree (max_depth = 6–8, leaf_capacity = 8–16 objects, loose-quadtree 2× overlap factor to reduce boundary re-insertions) for 2D or predominantly planar (XZ) large open worlds with non-uniform object density (terrain chunks, foliage scatter, 2D RTS units, minimap markers). Rebalance incrementally for moving actors or pair static Quadtree + dynamic Spatial Hashing.
- **Tradeoff**: Efficiently adapts to clustered 2D worlds, at extra tree-rebalance overhead when many dynamic entities move every tick.
- **Verification**: Query 2D world markers and crop/building regions across a large map as density grows and confirm sub-millisecond range-query latency.

### Octree
- **Plain English**: The 3D version of a quadtree: slicing a 3D world cube into 8 smaller cubes wherever lots of things cluster (like multi-story buildings, caves, or flying creatures), so vertical 3D searches stay just as fast as flat maps.
- **Aliases**: 3d spatial tree, cubic subdivision tree
- **Common Symptoms**: My multi-story building / underwater / flying 3D level lags when searching for nearby objects or flying paths; Objects stacked vertically on different floors keep getting mixed up in flat map checks
- **Example Prompt**: Organize the 3D space into nested cubes across heights and floors, so multi-story rooms and vertical spaces search cleanly without mixing up floors or slowing down.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Use a sparse Octree (max_depth = 6–8, leaf_capacity = 8–16, loose factor 1.5–2×) for volumetric 3D environments with significant vertical density (3D flight navigation, voxel worlds, multi-story interiors, 3D audio/light probe lookup). Compare against BVH for tightly packed arbitrary triangle geometry (prefer BVH for skewed/moving meshes, Octree for regular volumetric space partitioning).
- **Tradeoff**: Subdivides sparse 3D space cleanly for static queries, but frequent dynamic insertions cost more than dynamic AABB trees/BVHs.
- **Verification**: Query multi-story buildings and stacked vertical volumes to confirm upper-floor entities never leak into ground-floor query results.

### BVH (Bounding Volume Hierarchy)
- **Plain English**: Wrapping nearby objects—or patches of a complex 3D mesh—inside nested snug boxes like Russian nesting dolls, so a ray, brush stroke, or collision check skips 99% of the scene and zeroes straight in on the exact triangle it touches.
- **Aliases**: physics bvh, dynamic aabb tree, bounding volume tree, mesh bvh, bvh physics, physics broad-phase
- **Common Symptoms**: Painting or raycasting onto a detailed 3D face / terrain mesh causes frame drops; My scene has a mix of giant buildings and tiny cups, and collision checks feel sluggish
- **Example Prompt**: Organize the detailed 3D surfaces into nested quick-lookup boxes so your brush strokes and clicks find the exact spot on high-detail models in a tiny fraction of a millisecond with zero stutter.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`, `technical_artist`
- **Guidance**: (Extends existing GPU ray-tracing TSV row L173 BVH / BLAS / TLAS into CPU physics & mesh-query domain.) Use Dynamic AABB Trees / BVH (SAH-built static BVH + refit/incremental dynamic BVH in PhysX, Jolt, Godot, UE5 Chaos, and pinned tools/gamedev-ecosystem/three-mesh-bvh for Three.js WebGL2/WebGPU). For high-poly raycast targets (e.g., 3D face painting / sculpt meshes), build a static or skin-refitted BVH once on load so per-frame pointer raycasts run in O(log T) (< 0.1 ms) instead of O(T) brute-force triangle scans.
- **Tradeoff**: Accelerates physics broad-phase and triangle mesh raycasts to O(log N), requiring refit/rebuild budgets when skinned or moving meshes deform.
- **Verification**: Profile raycasts and brush strokes against high-poly meshes to confirm sub-millisecond BVH traversal with zero frame drops during refits.

### Restitution (Bounciness)
- **Plain English**: How much spring-back an object keeps when it hits a surface—0 drops dead like a wet beanbag or stone, 0.4 gives a realistic wooden thud, and 0.95 bounces almost forever like a rubber superball.
- **Aliases**: bounciness, bounce factor, elasticity
- **Common Symptoms**: Dropped items bounce around the room like rubber balls when they should just land with a solid thud; The ball feels totally dead and stops flat instead of bouncing playfully; Two bouncy things keep bouncing higher and higher forever!
- **Example Prompt**: Dial down the bounce on everyday props so they land with a grounded thud instead of hopping like rubber, while keeping intentionally springy items playful without jittering at rest.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Author surface-paired PhysicsMaterial presets (bounciness / bounce in [0.0, 1.0], strictly < 1.0 to prevent perpetual energy gain) with explicit bounceCombine mode (Average or Minimum for realistic props; Maximum for trampolines/rubber balls) and a bounceThreshold velocity (~0.5–1.0 m/s) below which micro-bounces resolve to 0 so resting objects sleep cleanly.
- **Tradeoff**: Adds lively elastic rebounds for balls and impacts, but high restitution without sleep thresholds causes endless micro-bouncing.
- **Verification**: Drop an item and see if the landing feels right.

### Static & Dynamic Friction
- **Plain English**: The grip between two touching surfaces: Static friction is the sticky resistance that keeps a parked crate or teacup from starting to slide on a slight tilt; Dynamic friction is the rubbing drag that slows it down once it's already sliding (like shoes on carpet vs. socks on ice).
- **Aliases**: surface friction, grip vs slide, coulomb friction
- **Common Symptoms**: Objects slowly creep down gentle slopes even when nobody pushes them; Everything feels like it's sliding on an ice rink!; Crates stick to walls mid-air when I push against them while jumping!
- **Example Prompt**: Tune surface grip separately for standing still versus sliding—so props stay put on slight slopes without creeping, sliding feels natural for wood vs. ice, and characters can't awkwardly glue themselves to walls.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Set distinct staticFriction (>= dynamicFriction, e.g., wood 0.55 / 0.45, stone 0.70 / 0.60, ice 0.08 / 0.04) and explicit frictionCombine (Average default; Minimum for slick ice or zero-friction character sides). Critical character gotcha: assign a zero-friction (0.0 / 0.0, Combine = Minimum) physics material to dynamic character capsule walls so players cannot cling to vertical walls while pressing into them! Cross-link Deceleration / friction curves (TSV L11).
- **Tradeoff**: abrupt stops
- **Verification**: Slide identical rigid bodies across ice, wood, and stone surfaces and verify realistic breakaway thresholds and distinct stopping distances.

### Drag / Air Resistance
- **Plain English**: The invisible air (or water) thickness pushing against moving or spinning things—high drag makes feathers, petals, or underwater objects drift gently and settle quickly; low drag lets thrown stones arc crisply through the air.
- **Aliases**: linear damping, angular damping, air resistance
- **Common Symptoms**: Thrown objects or falling leaves feel floaty like they're on the moon—or conversely never stop rolling/spinning forever!; The floating lantern / balloon drifts away endlessly after a tiny tap
- **Example Prompt**: Adjust the air resistance on falling and rolling objects so heavy props drop crisply while delicate items like petals or drifting props slow down gracefully instead of spinning forever.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Tune linearDamping (Unity 6 renamed drag -> linearDamping, angularDrag -> angularDamping), Godot linear_damp/angular_damp, UE5 LinearDamping/AngularDamping. Use light baseline angular damping (0.05–0.20) so rolling objects settle naturally; switch to quadratic drag F_drag = -0.5 * rho * Cd * A * |v| * v for realistic projectiles/parachutes/water resistance. Verified Godot 4.7 gotcha (physics-tuning): Godot multiplies velocity by max(1 - damp * dt, 0) per tick, so re-calibrate damping if changing physics_ticks_per_second.
- **Tradeoff**: Stabilizes terminal velocity and floaty control curves naturally, but excessive drag makes projectiles and jumps feel sluggish.
- **Verification**: Drop heavy props alongside light petals/feathers and verify terminal velocities and angular damping settle smoothly without endless spinning.

### Angular Velocity
- **Plain English**: How fast an object is spinning and around which axis—like a spinning coin, a tumbling barrel, or a windmill blade turning smoothly at a steady rhythm.
- **Aliases**: spin speed, rotational speed, tumble rate
- **Common Symptoms**: When I knock over a bottle or crate, it spins wildly like a helicopter blade!; The spinning fan / waterwheel / carousel rotates at different speeds on fast vs. slow PCs
- **Example Prompt**: Cap wild spin speeds so knocked-over props tumble naturally instead of helicoptering across the room, and locked spinning scenery like windmills to a steady rhythm regardless of frame rate.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Drive rotational speeds in radians/second inside fixed timestep (angularVelocity in Unity/Godot/UE5/Rapier), enforce maxAngularVelocity clamps (7–15 rad/s for realistic props; higher only for deliberate high-RPM wheels/tops, noting Unity PhysX default cap is 7 rad/s), and verify inertia-tensor alignment so objects don't wobble around off-center pivots.
- **Tradeoff**: Gives realistic spin to thrown props and vehicles, requiring angular damping and max-spin clamps to prevent physics explosions.
- **Verification**: Spin rigid props at peak impulse in fixed-timestep simulation and verify rotational speed clamps cleanly without high-RPM jitter or instability.

### Torque
- **Plain English**: A twisting push that makes something start turning—like twisting open a jar lid, pushing the far edge of a swinging door, or a car engine turning its wheels.
- **Aliases**: rotational push, twisting force, turning effort
- **Common Symptoms**: I want the heavy door / seesaw / hinge lid to swing open with real momentum when pushed, not snap like a robot; My vehicle wheels spin in place or don't have enough twisting strength to climb hills
- **Example Prompt**: Switch the swinging doors and rotating mechanisms to use real twisting force, so pushing near the handle swings them smoothly with believable weight and momentum.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Apply rotational forces via AddTorque / apply_torque / AddTorqueInRadians inside fixed timestep (accounting for moment of inertia via ForceMode.Force vs ForceMode.Acceleration / Impulse), or apply off-center AddForceAtPosition so lever-arm torque tau = r × F emerges physically (e.g., pushing near a door handle opens easily while pushing near the hinge barely moves it). Pair with angularDamping and angular limits on hinges.
- **Tradeoff**: Applies physically intuitive rotational leverage for doors, wheels, and steering, harder to tune directly than kinematic rotation curves.
- **Verification**: Apply off-center impacts near hinged door handles versus near hinges and verify proportional rotational acceleration and believable momentum.

### Impulse vs. Force
- **Plain English**: Two different ways to push something: an Impulse is a single sudden jolt (like kicking a soccer ball, jumping, or an explosion blast); a Force is a steady continuous push over time (like wind, gravity, a rocket thruster, or pushing a shopping cart).
- **Aliases**: instant kick vs steady push, force modes, momentum burst vs continuous thrust
- **Common Symptoms**: My jump / knockback height changes depending on the player's frame rate!; The explosion barely nudged the crate—or the steady wind launched it into orbit in one frame!
- **Example Prompt**: Fix the difference between sudden jolts (like jumps and knocks) and steady pushes (like wind or gravity) so every kick, bounce, and gust behaves identically on both 30 FPS and 120 FPS screens.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Enforce strict separation in fixed timestep: use Impulse (ForceMode.Impulse / VelocityChange in Unity; apply_central_impulse in Godot; AddImpulse in UE5) for instantaneous single-tick events (J = Δp = m * Δv, independent of dt), and Force (ForceMode.Force / Acceleration in Unity; apply_central_force in Godot; AddForce in UE5) for continuous per-fixed-tick loads (F = m * a, integrated over dt). Never apply ForceMode.Impulse continuously inside Update() (frame-rate dependent explosion!) or ForceMode.Force on a single button-press frame (barely moves at 120 Hz!).
- **Tradeoff**: Instant impulses suit jumps and explosions while continuous forces suit thrusters/wind; mixing dt scaling causes frame-rate-dependent bugs.
- **Verification**: Replay identical kicks, jumps, and wind gusts at 30 FPS and 120 FPS and assert matching launch velocities and travel distances.

### Constraints & Joints (Hinge, Spring, Fixed, Ball-and-Socket)
- **Plain English**: Invisible mechanical connectors that tie two solid pieces together while limiting how they can move: Hinge swings like a door or makeup compact lid; Spring stretches and rebounds like a bungee or suspension; Fixed glues parts together until broken; Ball-and-Socket swivels freely like a shoulder, hanging lantern, or chandelier chain.
- **Aliases**: physics joints, hinge joint, spring joint, fixed joint, ball socket joint, physics constraints
- **Common Symptoms**: The hanging sign / lantern / swinging door stretches apart, shakes violently, or spins backwards through its doorframe; I want a rope bridge / swinging shop sign / hinged compact lid that opens smoothly and stops at a natural angle
- **Example Prompt**: Connect the swinging signs, doors, and hanging props with matched hinge and swivel joints plus angle stops and soft damping—so they sway and open naturally without stretching apart, vibrating, or clipping backward through frames.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Configure engine-native constraints (HingeJoint, SpringJoint, FixedJoint, ConfigurableJoint in Unity; HingeJoint3D, Generic6DOFJoint3D, PinJoint3D in Godot; UPhysicsConstraintComponent in UE5; Rapier Revolute/Spherical/Fixed/Spring joints in Three.js) with explicit angular/linear limits, soft spring/damper drives, enableCollision = false between directly linked bodies, break-force/torque thresholds where destructible, balanced mass ratios (<= 1:5 along chains), and 6–12 velocity/position solver iterations (Jolt velocity_steps/position_steps; PhysX defaultSolverIterations). For purely scripted cosmetic hinges (like a 0°..115° compact lid inspected in UI), prefer deterministic Kinematic Body / eased animation over jittery physics hinges. Cross-link Ragdoll / active ragdoll (TSV L28).
- **Tradeoff**: Creates physically interactive doors, chains, and suspensions, but over-constrained or high-mass-ratio chains stretch and jitter.
- **Verification**: Stress-test hinged doors, hanging signs, and ragdoll joints with heavy impacts to confirm zero joint separation, jitter, or backward clipping.

### Buoyancy
- **Plain English**: The upward lift water gives to objects—making wooden boats, ducks, petals, and bobbers float and bob with ripples while heavy stones sink smoothly with underwater drag.
- **Aliases**: water floating, archimedes physics, bobbing water physics
- **Common Symptoms**: Boats and wooden crates sink straight to the bottom of the canal instead of floating!; Floating objects rock violently or shoot out of the water like rockets
- **Example Prompt**: Add multi-point floating physics synced to the water surface so wooden boats and light props bob gently on the ripples, tilt naturally with waves, and settle smoothly without leaping out of the water.
- **Owning Roles**: `game_programmer`, `engine_harness_engineer`
- **Guidance**: Implement multi-point Archimedes pontoon sampling (4–8 hull sample probes querying exact water surface height h(x, z, t) from the matching wave/canal height function) applying clamped submerged-volume upward force F_b = rho * g * V_submerged + strong water linear/angular damping (3–8× air drag) strictly inside fixed timestep. Prevent launch-out instabilities by clamping submersion depth [0, max_depth] and separating visual foam/ripples from physics probe frequency.
- **Tradeoff**: Makes floating objects and boats react believably to waves, at multi-point water sampling CPU cost per floating hull.
- **Verification**: Drop boats and floating crates of varying mass onto animated waves and confirm stable bobbing, realistic tilt, and zero launch-out explosions.

### Destructible Meshes / Voronoi Fracture
- **Plain English**: Pre-cracking a solid object (like a clay pot, crate, glass bottle, or stone wall) along natural jagged fracture lines so the moment it's struck hard enough, it shatters cleanly into tumbling chunks instead of vanishing in a puff of smoke.
- **Aliases**: voronoi fracture, shattering mesh, breakable props, chaos destruction, vat destruction
- **Common Symptoms**: When I smash a crate or drop a glass jar, I want it to break into real pieces instead of just disappearing; Shattering a wall freezes the game for half a second or leaves 500 tiny shards lagging the room
- **Example Prompt**: Pre-crack the breakable props into clean jagged chunks that stay seamlessly whole until hit hard enough, then shatter with a burst of debris that rolls out of your way and fades cleanly so the frame rate stays locked.
- **Owning Roles**: `vfx_artist`, `technical_artist`, `game_programmer`
- **Guidance**: Author pre-fractured Voronoi cell meshes in Blender (Cell Fracture / Geometry Nodes) or UE5 Chaos Geometry Collections, or bake deterministic VAT 3.0 (Vertex Animation Texture) destruction caches (vfx_artist) for mobile/low-tier targets where live multi-body fracture exceeds CPU budgets. Enforce strict gameplay performance guards: cap active debris shards (<= 15–30 physics bodies per break event), put debris on a non-player-blocking Debris collision layer, pool shard prefabs (zero spawn GC spikes), and fade/despawn settled shards after 3–8 s or sleep. Always keep the unbroken intact mesh swapped in until impact threshold is exceeded.
- **Tradeoff**: Delivers dramatic shatter payoff, at steep draw-call, physics-body, and debris cleanup costs unless pooled and slept quickly.
- **Verification**: Fracture hero props repeatedly while monitoring frame time and confirm debris caps/sleep timers hold target FPS with zero physics stalls.

### Verlet Integration
- **Plain English**: A super-stable, lightweight physics shortcut that tracks where connected dots were a moment ago instead of juggling complicated speeds—perfect for flowing hair strands, ribbons, capes, dangling earrings, hanging lanterns, and ropes that never explode even when a character turns sharply.
- **Aliases**: position-based dynamics, pbd / xpbd, verlet rope, spring bone verlet
- **Common Symptoms**: Her ponytails, ribbons, scarf, or hanging ropes glitch out, stretch across the screen, or lag behind when she spins or teleports; Full cloth physics is too heavy for phones—I just want bouncy hair, tassels, and hanging garlands
- **Example Prompt**: Wire the hair, ribbons, and hanging cords to lightweight, ultra-stable strand physics with body blockers and instant reset on camera cuts—so they sway softly when you walk or turn without ever stretching across the screen or slowing down phones.
- **Owning Roles**: `game_programmer`, `technical_animator`
- **Guidance**: Implement fixed-step Verlet / XPBD particle chains (x_next = x + (1 - d) * (x - x_prev) + a * dt^2, followed by 2–4 distance + angle-limit + analytical capsule/sphere collider projection iterations) running in local hips/chest inertia frame (FastSpringBone / VRM 1.0 SpringBone / Godot SpringBoneSimulator3D / UE5 KawaiiPhysics / Burst C# Jobs, targeting <= 5–10 µs/character). Mandate teleport / camera-cut ResetDynamics thresholds (deltaPos > 1.0 m snaps x_prev = x) and per-LOD sub-chain culling so transitions, chair seating, and sprints never snap or stretch strands.
- **Tradeoff**: Ultra-cheap unconditionally stable rope, hair, and spring-bone motion, sacrificing exact rigid-body impulse accuracy.
- **Verification**: Sprint, spin, and teleport characters wearing cloth ribbons or hair chains to confirm smooth sway with zero extreme stretching or explosion.

### CPU-GPU Vertex Wave & Bed-Depth Sync
- **Plain English**: Running the exact same wave formula at mesh corners on both graphics and gameplay code—and adding wave height to both water surface and water depth—so floating objects sit glued to the visible ripples without ever dipping below the riverbed.
- **Aliases**: cpu gpu vertex wave sync, barycentric wave lift sync, wave lifted water depth invariant
- **Common Symptoms**: Floating boats bob slightly out of sync with the visible ocean surface; Shallow water looks like it sinks beneath the dry riverbed during wave troughs
- **Example Prompt**: Synchronize CPU water queries barycentrically with GPU mesh vertex waves and lift both water height and bed depth together so floating props track every visible ripple accurately.
- **Owning Roles**: `game_programmer`, `technical_artist`
- **Guidance**: Evaluate identical vertex wave displacement in shader and CPU barycentric interpolation across mesh triangles; add wave lift to both Height and Depth (Max(0, bedDepth + lift)) so physical bed Height - Depth stays invariant and zero out lift/velocity when bedDepth <= 0.
- **Tradeoff**: Keeps CPU wave lookups simple and deterministic across large water triangles at the cost of sharing vertex grid parameters with the shader.
- **Verification**: Sample live crest and trough timestamps across multiple fixed steps and assert floating hull waterline error <= 1 cm and constant bed elevation.

### Implicit Partial-Submersion Buoyancy
- **Plain English**: A self-stabilizing water lift formula that gently damps partial splashes at any frame rate and caps riverbank climbing speed to the momentum you already had—preventing physics explosions on waves or shores.
- **Aliases**: implicit partial submersion buoyancy, swept trapezoidal immersion, energy bounded bank climb
- **Common Symptoms**: Floating crates and boats violently rocket into the sky when waves splash them; Wading onto a sloped riverbank makes characters suddenly shoot uphill at super speed
- **Example Prompt**: Switch floating objects to implicit partial-submersion buoyancy with swept immersion overlap and energy-bounded riverbank climb so boats bob calmly and never launch into orbit.
- **Owning Roles**: `game_programmer`
- **Guidance**: Replace explicit Euler water springs with implicit damping lift.y = (lift.y + g) / (1 + 0.5 * k * dt^2) - g, compute analytical swept trapezoidal immersion overlap with 0 B GC, bound bank-climb uphill velocity by removed horizontal kinetic energy, and exclude self hulls from wake triggers.
- **Tradeoff**: Slightly damps extreme wave splashes in exchange for unconditional timestep stability across 30/60/144 fps and zero allocation spikes.
- **Verification**: Drop floating bodies from height onto steep waves across 30/60/144 Hz ticks and verify zero divergence, zero NaNs, and bounded bank climb energy.
