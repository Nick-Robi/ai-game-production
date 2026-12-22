# Group 06: Game Feel ("Juice"), Controls & Camera

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **63**.

## Platforming & Input Feel

### Coyote Time
- **Plain English**: A tiny invisible safety net (about a tenth of a second) that still lets you jump right after stepping off the edge of a ledge—named after Wile E. Coyote running briefly off a cliff—so tight jumps feel fair instead of punishing.
- **Aliases**: grace jump, late jump, ledge grace
- **Common Symptoms**: I swore I pressed jump at the edge of the cliff, why did I just fall off?; Jumping off ledges feels super unforgiving and picky; Make platforming jumps feel fairer like Celeste or Mario
- **Example Prompt**: Add a tiny split-second ledge grace window so pressing jump right as your toes leave a platform still launches cleanly instead of dropping you into the pit.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Implement a fixed-tick 80–120 ms (5–7 ticks @ 60 Hz, Celeste 100 ms benchmark) grounded grace timer starting strictly on non-jump ledge departure (was_grounded && !is_grounded && !jumped), consumed immediately on first jump (blocking double-jump exploits), and audited via scripts/economy_systems_harness.py audit-3cs across 30/60/120 Hz.
- **Tradeoff**: excessive > 150 ms grace visibly looks like mid-air jumping and extends gap reach.
- **Verification**: Sweep offsets past the edge and reject expired or double jumps; Try sprinting off a ledge and jumping at the very last instant—does it feel much fairer now?

### Jump Buffering
- **Plain English**: Remembering your jump press for a tiny split-second before your feet actually touch the floor, so you spring right back up on the exact moment of landing instead of having your button press ignored.
- **Aliases**: jump buffer, early jump, landing jump queue
- **Common Symptoms**: When I tap jump a fraction of a second before hitting the floor, the game eats my press and I just stand there!; Chain-jumping across platforms feels unresponsive and clunky
- **Example Prompt**: Teach the game to remember an early jump press right before your feet touch down so you bounce off seamlessly the instant you land—no more eaten jumps.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Queue a single jump intent timer for 100–150 ms (6–9 ticks @ 60 Hz), firing on the first grounded tick within the window and expiring cleanly if ungrounded past deadline (or on stun/death); expose in 3cs_spec.json and sweep landing offsets (-150 ms..+20 ms) via audit-3cs.
- **Tradeoff**: overly long > 200 ms buffers trigger accidental bounces when the player changed their mind mid-fall.
- **Verification**: Sweep landing offsets and verify one launch inside the window and none outside; Try chaining three fast hops in a row and tell me if every press registers cleanly.

### Input Buffering
- **Plain English**: A short memory window for any action button—dodge, attack, interact, tool switch—so if you press the next move just slightly before the current animation finishes, your character executes it right on cue instead of forcing frantic button-mashing.
- **Aliases**: action buffer, combo queue, early-press buffer
- **Common Symptoms**: I pressed dodge right as my attack ended and nothing happened—it feels like the game drops my inputs!; Combos feel finicky unless I mash the button five times; Interacting right after finishing a step feels sluggish
- **Example Prompt**: Add a brief action memory window so pressing dodge, interact, or your next attack just before the current move ends fires smoothly on the very next open beat—no button-mashing needed.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Maintain a latest-intent ring/slot buffer (150–250 ms for combat/action transitions, 100–150 ms for snappy interactions) measured in simulation time (pausing or preserving across hitstop!), overwriting stale entries with newest higher-priority intent and clearing on hit-stun/menu entry (systems_designer + input-systems).
- **Tradeoff**: buffered actions that execute after a surprise enemy hit feel "haunted" if not flushed on state interruption.
- **Verification**: Replay blocked presses and count executions; Try flowing from an action straight into a dodge or next step—does it feel responsive without firing unintended delayed moves?

### Variable Jump Height
- **Plain English**: Letting a quick tap of the jump button perform a nimble little hop while holding the button carries you up to a full high leap—giving you exact height control for tight spaces.
- **Aliases**: short hop, jump hold, jump cut
- **Common Symptoms**: Every jump blasts me to the ceiling—I can't do a small hop over a low fence!; Jumping feels rigid because every leap is always the exact same height
- **Example Prompt**: Tune jumping so a quick tap gives you a tidy short hop and holding the button lifts you to full height.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: On jump release while ascending (v_y > 0), either cut upward velocity (v_y *= 0.45–0.55) or multiply upward gravity (2.0×–3.0× jump-cut gravity) with a guaranteed minimum hop floor (>= 40% full height so micro-taps stay predictable), keeping peak height deterministic across 30/60/120 Hz (audit-3cs).
- **Tradeoff**: overly harsh velocity cuts feel choppy if not eased over 1–2 ticks.
- **Verification**: Compare tap and hold peaks; Try hopping lightly over a low obstacle and then holding to clear a tall ledge—does the height difference feel intuitive?

### Apex Gravity Modifier / Hang Time
- **Plain English**: Gently slowing gravity for a split-second right at the very top of a jump—like a basketball hanging briefly at the rim—and then pulling you down briskly afterward, making landings easier to aim without feeling like you're floating on the moon.
- **Aliases**: apex hang, gravity modulation, fall gravity multiplier, asymmetric jump arc
- **Common Symptoms**: Jumps feel heavy and abrupt at the top—I don't have a split-second to line up my landing; Falling feels way too slow and floaty, like swimming in moon gravity
- **Example Prompt**: Reshape the jump arc so you get a brief, airy moment right at the top to line up your landing, followed by a crisp, snappy descent back to the ground.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Shape jump gravity across three velocity zones (systems_designer + economy_systems_harness.py audit-3cs): base ascent gravity (1.0×), apex hang zone (|v_y| < apex_threshold -> 0.45×–0.65× gravity + slight 1.1×–1.2× horizontal air-speed boost), and fast descent (v_y < 0 -> 1.5×–2.5× fall gravity multiplier capped at terminal velocity). Verify identical jump apex height and hang dwell across 30/60/120 Hz.
- **Tradeoff**: floatiness
- **Verification**: Measure apex dwell and total flight; Jump across a gap—does it feel easier to aim without ever feeling floaty?

### Corner Correction (Edge Nudging)
- **Plain English**: Silently nudging your character a few inches sideways when the very tip of their head barely clips the corner of a platform overhead, so they glide cleanly past instead of slamming to a frustrating dead stop.
- **Aliases**: corner nudging, head bonk nudge, ceiling corner slide
- **Common Symptoms**: My character's head keeps snagging on the tiny bottom corner of overhead platforms and killing my jump!; Jumping up through tight gaps feels annoyingly sticky
- **Example Prompt**: Add gentle corner nudging so if the edge of your character's head barely brushes an overhead ledge during a jump, they slide smoothly past it instead of bonking straight down.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: When upward movement detects an off-center ceiling contact within a narrow outer margin (<= 15–25% of capsule width on left/right edge), probe laterally (<= 0.15–0.25 m) for an unobstructed vertical channel; if clear, smoothly nudge horizontal position around the corner without breaking vertical velocity (game_programmer). Assert zero thin-wall penetration on swept corner tests.
- **Tradeoff**: wall clipping
- **Verification**: Sweep thin ceilings for penetration; Try jumping tight against platform corners—do those annoying dead-stop head snags disappear?

### Ledge Forgiveness
- **Plain English**: Helping your character subtly step or boost onto a ledge when their toes miss making it by just an inch or two—turning heartbreaking "almost made it" misses into heroic landings.
- **Aliases**: ledge snap, foot-clip step-up, mantle grace, toe forgiveness
- **Common Symptoms**: My character's knees practically touched the top of the platform and they still slid down into the pit!; Barely missing a jump by two pixels feels super frustrating
- **Example Prompt**: Add subtle ledge forgiveness so if your character's feet barely miss clearing a platform top by a couple inches, they smoothly boost up onto the edge instead of sliding off.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Probe a bounded vertical toe-clearance margin (0.12–0.30 m below platform top lip when moving toward ledge with clear headroom above); smoothly lift capsule onto the ledge (or trigger a fast 120–200 ms vault/mantle state) while blocking snaps across impassable barriers or steep walls. Test inside and just outside snap radius so unwanted grabs never occur.
- **Tradeoff**: unwanted grabs
- **Verification**: Test inside and outside snap radius; Try making a couple of tight, stretched jumps—do close calls feel heroic instead of punishing?

### Acceleration / Deceleration Curves
- **Plain English**: Controlling how quickly your character builds up to full running speed and how crisply they come to a halt when you let go—deciding whether movement feels zippy and crisp, weighty and realistic, or slippery like socks on hardwood.
- **Aliases**: speed ramp, braking curve, friction curves, run startup and stop, movement inertia
- **Common Symptoms**: Starting to walk feels sluggish like wading through mud; When I let go of the stick, the character keeps sliding forward like they're on ice!; Movement starts and stops so instantaneously it looks robotic and jerky
- **Example Prompt**: Tighten how fast your character picks up speed and how crisply they brake when you release the stick, taking away that icy slide while keeping a natural step-in feel.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Author explicit fixed-tick ground acceleration time-to-top-speed (0.08–0.18 s snappy arcade/cozy; 0.25–0.45 s weighty simulation) and stopping deceleration (0.06–0.15 s crisp; per-surface multipliers for cobble/grass/ice), using dt-independent speed ramps (MoveTowards or exponential curves) rather than frame-rate-dependent lerp; verify identical stopping distances across 30/60/120 Hz via audit-3cs.
- **Tradeoff**: less precision
- **Verification**: Time starts across frame rates; Stop right next to a doorway or rug edge—do you land exactly where you intend?

### Turn-Around Friction
- **Plain English**: Giving your character extra grip the instant you push the stick in the opposite direction while running—so reversing course feels tight and athletic instead of taking a huge wide U-turn like a boat.
- **Aliases**: skid friction, reversal traction, pivot responsiveness, reverse acceleration
- **Common Symptoms**: Trying to turn around quickly feels like steering a heavy cargo ship—I always overshoot!; When I flick the stick backward, the character keeps drifting forward way too long before turning
- **Example Prompt**: Add extra quick-turn grip whenever you flick the stick backward mid-run so your character plants and pivots sharply instead of drifting in a wide arc.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Detect input-vs-velocity opposition (dot(input_dir, horiz_vel) < -0.25) and apply a dedicated 1.8×–3.0× turn-around deceleration/skid multiplier (paired with optional pivot dust puff + brief footstep skid SFX), giving crisp direction reversals without ruining smooth straight-line run acceleration.
- **Tradeoff**: abrupt stops
- **Verification**: Measure stopping distance on ice and stone; Sprint one way and snap straight back—does reversing direction feel crisp and athletic?

### Air Control
- **Plain English**: How much you can steer or nudge your character's path after leaving the ground—enough to fix a landing neatly without letting you change direction mid-air like a flying drone (unless that's the exact arcade style you want).
- **Aliases**: air steering, mid-air maneuvering, air acceleration
- **Common Symptoms**: Once I jump, I'm locked into a rigid curve like a cannonball and can't adjust my landing at all; I can steer so sharply mid-air that jumping gaps doesn't take any skill
- **Example Prompt**: Tune mid-air steering separately from ground running so you can gently adjust your landing spot without feeling either locked like a brick or weightless like a balloon.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Separate air_accel (0.45×–0.85× of ground_accel for forgiving platformers; 0.15×–0.35× for grounded 3D adventure) and air_drag (0.05×–0.25× of ground braking) from ground tuning while capping peak horizontal speed to prevent air-strafe speed exploits. Compare mid-air reversal distance at 30/60/120 Hz.
- **Tradeoff**: trivial gaps
- **Verification**: Compare midair reversal distance; Jump toward a small platform and nudge backward mid-flight—does the control feel balanced?

### Input Deadzone
- **Plain English**: A tiny neutral resting zone right at the center of a controller thumbstick that ignores tiny accidental wobbles or worn-out stick drift—so your character stands still when your thumbs are off the pad, yet smoothly creeps forward as soon as you gently tilt.
- **Aliases**: stick deadzone, analog deadzone, response curve, stick drift filter
- **Common Symptoms**: My character slowly walks sideways or the camera slowly spins even when I'm not touching the controller!; Diagonal movement feels weird and snaps straight left/right/up/down like a plus-sign; I barely touch the stick and the character already lurches at half speed
- **Example Prompt**: Set up a clean circular resting zone for controller sticks so idle drift stops completely, diagonals stay smooth instead of snapping to straight lines, and gentle stick tilts start smoothly from a slow walk.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Apply a scaled radial deadzone (inner = 0.12–0.20, outer = 0.95, never per-axis axial clamping which ruins diagonals!), remap (mag - inner) / (outer - inner) from 0.0 at the rim so motion ramps smoothly from zero, apply a separate response curve exponent (1.5–2.2 for camera/aim precision), and expose inner deadzone (5%–30%) in Accessibility settings (input-systems + ux_researcher).
- **Tradeoff**: lost fine input
- **Verification**: Sweep idle and full stick range; Leave your thumbstick neutral and then nudge it barely diagonally—does it stay rock-steady and ramp smoothly?

### Aim Assist / Magnetism
- **Plain English**: Subtle invisible help that gently curves projectiles or subtly guides your aim toward a target you're almost pointing at—making aiming on a gamepad or touchscreen feel heroic and fair instead of frustratingly twitchy.
- **Aliases**: bullet magnetism, reticle magnetism, rotational aim assist, target guidance
- **Common Symptoms**: Playing with a controller or touch screen feels impossible—my shots miss enemies by a hair every time!; Make aiming on a gamepad feel smooth and confident like big console games, without feeling like it's playing itself
- **Example Prompt**: Add subtle aim guidance for gamepads and touch so near-miss shots and target selection connect cleanly when you're actively aiming, while keeping full manual precision on mouse and adding an adjustable slider in settings.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Separate bullet/interaction magnetism (1.5°–4.0° cone curve inside optimal range, disabled on mouse unless accessibility-enabled) from rotational tracking (gentle active-input-only tracking boost while player is moving right/left stick—zero tracking while hands-off), gated behind distance falloff, target priority weighting, and explicit 0–100% accessibility strength slider (ux_researcher).
- **Tradeoff**: loss of agency
- **Verification**: Compare tracking with assistance disabled; Try targeting a moving object on controller—does it feel naturally confident without pulling control away?

### Sticky Aim
- **Plain English**: Automatically softening your aim speed the moment your crosshair passes over a target—like moving a paint brush over a slightly velvety patch—so you don't overshoot past them when sweeping a thumbstick.
- **Aliases**: reticle friction, aim slowdown, target adhesion
- **Common Symptoms**: When I sweep the camera across a target on controller, the crosshair zips right past them back and forth!; Slow down the crosshair slightly when it's hovering over something I can shoot or click
- **Example Prompt**: Add gentle crosshair slowdown right as your aim passes over a valid target so you can line up precise selections without overshooting back and forth—while still letting a full stick flick break away effortlessly.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Define an outer slowdown envelope (1.2×–1.5× target bounding radius) that scales angular turn sensitivity (0.45×–0.70× base rate) smoothly via radial falloff only while active camera input is applied and unobstructed by Line-of-Sight; automatically break friction if input deflection stays > 0.85 for > 150 ms so players can rapidly flick away to another threat.
- **Tradeoff**: loss of agency
- **Verification**: Compare tracking with assistance disabled; Sweep across two targets side-by-side—does stopping on the one you want feel easy?

### Auto-Snap
- **Plain English**: Briefly snapping your aim directly onto the nearest target inside your view the moment you press the Aim or Interact button—great for relaxed console play, accessibility assist, or crisp close-up focus.
- **Aliases**: ADS snap, snap-to-target, soft lock-on snap, aim snap
- **Common Symptoms**: I want pressing Aim (like Red Dead or GTA) to immediately snap onto the closest target in front of me; Add an easy-mode assist that snaps my cursor onto nearby interactive items or targets
- **Example Prompt**: Wire a crisp snap-to-target assist when you first tap Aim so your view smoothly centers on the closest target right in front of you, then immediately hands fine aiming back to you (with a toggle in settings).
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Implement a bounded, short-duration (80–160 ms eased) snap impulse triggered once on aim_pressed within a strict screen-space cone (<= 12°–18° around reticle) + line-of-sight check + maximum range cap; expose as an explicit XAG 108 accessibility / gamepad toggle (Off / Subtle / Full) and forbid automatic re-snapping while held so players retain manual headshot/zone fine-tuning.
- **Tradeoff**: Removes frustrating near-miss alignment friction on ledges and targets, but overly magnetic snapping steals player agency.
- **Verification**: Tap Aim near a target—does it snap cleanly without fighting your adjustments afterward?

## Combat & Feedback ("Juice")

### Hitstop / Impact Freeze
- **Plain English**: Freezing the attacker and target for a tiny heartbeat (just 3 to 8 hundredths of a second) right at the instant a strike connects—making hits feel thunderously heavy and punchy instead of slicing through thin air.
- **Aliases**: hitstop, hit pause, impact freeze, freeze frames
- **Common Symptoms**: My sword swings feel like hitting people with a wet pool noodle—there's zero weight or punch!; Make heavy hits and parries feel chunky and satisfying like Street Fighter or Hollow Knight
- **Example Prompt**: Add a tiny split-second impact freeze right when strikes connect—brief for light taps, bolder for heavy blows—while keeping your next button presses registered during the pause so controls stay snappy.
- **Owning Roles**: `systems_designer`, `game_programmer`, `vfx_artist`, `gameplay_animator`
- **Guidance**: Pause only impacted entity animation/velocity (30–60 ms light, 60–100 ms medium, 100–160 ms heavy/parry, or brief local time-scale slowdown) while keeping real-time input buffering, camera shake decay, and hit sparks alive (unscaledDeltaTime), guarding overlapping hits with a monotonic _hitstop_id token so rapid multi-hits never lock time_scale permanently at 0. Verify audit-3cs + overlapping hit test (30 ms apart -> time_scale == 1.0 post-expiry).
- **Tradeoff**: input delay
- **Verification**: Compare response ticks during impact; Land a light hit then a heavy hit—do impacts finally feel punchy and weighty?

### Hitflash (White/Color Flash)
- **Plain English**: Briefly illuminating a struck target in crisp white or a bright accent color for a fraction of a second on contact, instantly confirming "yes, your hit landed!" even in chaotic action.
- **Aliases**: impact frame, hit flash, damage flash, white flash, color flash
- **Common Symptoms**: In busy fights, I can't even tell if my attacks actually hit the enemy!; Give enemies a crisp flash when struck so hits read clearly
- **Example Prompt**: Add a crisp, brief flash on hit targets so every landed strike reads instantly—and rate-limited rapid hits with a gentle reduced-flash option so fast combos stay comfortable on the eyes.
- **Owning Roles**: `vfx_artist`, `systems_designer`, `technical_artist`
- **Guidance**: Drive a shader material parameter (_HitFlashAmount, 50–100 ms quick ease-out) using per-instance MaterialPropertyBlock / shader uniform (zero material instantiation GC!), cap luminance delta & area coverage to stay strictly within ITU-R BT.1702-3 <= 3 Hz PSE safety (rate-limiting repeated DoT/multi-hit flashes to <= 2.5 Hz and offering a soft rim-tint mode under Reduced Flash), verified via scripts/shader_vfx_pipeline.py audit-pse.
- **Tradeoff**: flash sensitivity
- **Verification**: Inspect frame captures with reduced effects; Hit a target rapidly—can you read every confirmed hit comfortably?

### Screen Shake / Trauma-Based Camera Shake
- **Plain English**: Nudging and subtly tilting the camera in proportion to how big an impact is—using smooth, decaying wavy motion rather than jarring static buzz—so explosions feel huge while footsteps stay calm, with a slider to turn it down or off.
- **Aliases**: screen shake, camera shake, trauma shake, directional punch shake
- **Common Symptoms**: Explosions and big landings feel totally flat, like nothing actually shook the ground; The camera shake gives me a headache—it looks like random violent static!; Let players turn off screen shake if they get motion sick
- **Example Prompt**: Build a smooth impact-scaled camera shake so light taps give a subtle jolt and big slams deliver a weighty rumble that settles naturally—plus a 0–100% comfort slider in settings.
- **Owning Roles**: `systems_designer`, `game_programmer`, `vfx_artist`
- **Guidance**: Implement Squirrel Eiserloh's Trauma model: accumulate clamped trauma in [0, 1], drive offset & roll strictly by shake = trauma^2 (or trauma^3) sampled from continuous 1D Perlin/Simplex noise (never random() white noise!) on real time (unscaledDeltaTime), writing ONLY to visual camera offset (never simulation transform), multiplied by user Screen Shake Strength (0–100%) accessibility setting (ux_researcher + game-feel).
- **Tradeoff**: motion sickness
- **Verification**: Check aim stability at zero and maximum; Trigger a light hit and a heavy slam—does it add impact without making the screen feel buzzy or dizzying?

### Knockback
- **Plain English**: Physically shoving a struck character backward (and giving the attacker a tiny recoil kick) so impacts visibly transfer force and create breathing room during action.
- **Aliases**: hit impulse, pushback, recoil, launch impulse
- **Common Symptoms**: When I hit enemies, they just stand glued in place like brick walls—there's no sense of force!; Hitting enemies pushes them right into walls and glitches them through the floor
- **Example Prompt**: Add physical pushback scaled to impact weight so light taps stagger briefly and heavy blows knock targets clearly back without ever pushing them through walls.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Apply deterministic velocity impulse (m/s scaled by attack_force / target_mass) over an explicit knockback_decay curve integrated through the character's collision-swept movement controller (never raw transform teleportation—preventing wall OOB clips!), paired with brief attacker micro-recoil and optional hitstop release timing so knockback launches cleanly after the impact freeze.
- **Tradeoff**: Communicates clear physical hit weight and spacing control, but unguarded impulses can launch players into walls or unfair stun-locks.
- **Verification**: Test a heavy blow right next to a wall—does it feel forceful while keeping everyone safely inside the room?

### Hitbox vs. Hurtbox
- **Plain English**: Two separate invisible shapes: a Hitbox is the active danger zone of a sword, spell, or projectile that deals damage, while a Hurtbox is the vulnerable body zone that takes damage—smart games make player attack hitboxes slightly generous and player hurtboxes slightly forgiving so combat feels fair and heroic.
- **Aliases**: attack volume vs damage volume, strike box vs body box, generous hitboxes
- **Common Symptoms**: That enemy attack totally missed me by a foot and still hit me—this game is cheating!; My sword visibly passed right through the monster and didn't register a hit!; Why do my attacks feel tiny while enemy attacks feel huge?
- **Example Prompt**: Separate attack zones from vulnerable body zones and align every enemy danger visual tightly to its true hit boundary, trimming invisible unfair overhang on enemy attacks while making your own swings match their full arc.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Decouple attack Hitbox colliders (enabled strictly during Active fixed-tick windows via AnimNotify) from character Hurtbox capsules and physics movement colliders; enforce 1:1 visual-to-hitbox parity on enemy AoE/VFX (vfx_artist zero deceptive soft-alpha rings!), apply player-favoring fairness margins (player hurtbox ~85–90% of visual torso; player melee hitbox ~105–115% matching swing ribbon), and verify with debug wireframe overlay captures.
- **Tradeoff**: Generous player hitboxes and forgiving hurtboxes create fair, crisp combat feel, but mismatched debug/visual bounds feel cheap.
- **Verification**: Fight a few rounds—do close dodges feel fair and do all your visual hits connect?

### I-Frames (Invincibility Frames)
- **Plain English**: A brief magical immunity window—during a dodge roll or right after taking a hit—where attacks pass safely through you so a single mistake can't instantly drain your entire health bar in one split-second stunlock.
- **Aliases**: invulnerability window, dodge i-frames, mercy invulnerability, post-hit grace
- **Common Symptoms**: I got touched once by an enemy and instantly died in half a second from 10 hits at once!; Dodging through a boss swing still hits me even when I timed it right!; I can't tell when my character is actually safe during a roll
- **Example Prompt**: Add brief safety windows during dodge rolls and right after taking damage—marked with a clean shimmer—so well-timed dodges glide safely through swings and you can never get insta-melted by overlapping hits.
- **Owning Roles**: `systems_designer`, `game_programmer`
- **Guidance**: Author explicit fixed-tick invulnerability windows (post-hit mercy: 600–1,000 ms; dodge i-frames: 150–300 ms active inside roll envelope, scalable by XAG 108 Assist Mode), disable hurtbox overlap cleanly without breaking environmental collision, and pair with unmistakable non-strobing visual cue (gentle alpha/rim shimmer clamped <= 3 Hz PSE) so players read safety instantly (systems_designer + vfx_artist).
- **Tradeoff**: Prevents instant multi-hit frustration during dodges or recovery, but unclear visual cues or excessive duration trivialize danger.
- **Verification**: Test rolling through a wide attack—does the timing feel rewarding and clear?

### Startup / Active / Recovery Frames
- **Plain English**: The three-beat rhythm of every move: Startup is winding back before the hit lands, Active is the brief window where the hit can actually connect, and Recovery is settling back into stance afterward—balancing these three beats gives fast daggers and heavy hammers totally different personalities.
- **Aliases**: action envelope, frame data, wind-up / active / cooldown, commitment windows
- **Common Symptoms**: My attack feels sluggish and takes forever before anything happens—or freezes me way too long afterward!; Light and heavy weapons feel identical, give the big hammer weighty commitment and the dagger snappy speed
- **Example Prompt**: Balance the wind-up, strike, and settle timing of each action so light moves snap out immediately while heavy moves carry a clear wind-up and weighty follow-through.
- **Owning Roles**: `systems_designer`, `game_programmer`, `gameplay_animator`
- **Guidance**: Quantify every player and enemy action strictly in milliseconds (ms) / fixed ticks (60/120 Hz, never variable render frames) inside versioned JSON tuning tables (startup_ms, active_ms, hitstop_ms, recovery_ms, cancel_open_ms), synchronized 1:1 with gameplay_animator AnimNotify tracks and vfx_artist/audio_director cues, validated via python scripts/economy_systems_harness.py audit-3cs <3cs_spec.json>.
- **Tradeoff**: predictability
- **Verification**: Measure first encounter recognition; Try alternating fast and heavy moves—do they feel distinctly paced and fair?

### Animation Canceling
- **Plain English**: Letting you interrupt the tail end of one move—like breaking off the slow follow-through of a swing—by pressing dodge, jump, or block so combat feels razor-responsive instead of trapping you watching an animation finish while you get hit.
- **Aliases**: animation cancelling, cancel windows, dodge cancel, jump cancel, recovery cancel, animation canceling
- **Common Symptoms**: I saw the enemy attack coming and mashed dodge, but my character stubbornly finished putting their sword away and got smacked!; The character feels locked into animations and slow to react
- **Example Prompt**: Open clean interrupt windows right after an attack lands so tapping dodge or jump immediately breaks you out of the follow-through pose instead of trapping you in place.
- **Owning Roles**: `systems_designer`, `game_programmer`, `gameplay_animator`
- **Guidance**: Expose explicit data-driven cancel_tags (dodge, jump, combo_next, move) opening strictly on defined fixed ticks after active hitbox expiry (preserving attack commitment while trimming recovery sluggishness), seamlessly dead-blending out via Inertialization (0.10–0.18 s) and immediately flushing active hitboxes/VFX emitters so canceled attacks never leave orphaned danger zones (systems_designer + gameplay_animator).
- **Tradeoff**: skipped recovery
- **Verification**: Replay boundary inputs; Swing and immediately dodge—does breaking out of recovery feel effortless?

### Anticipation & Follow-Through
- **Plain English**: Pulling back slightly before launching an action (Anticipation—like crouching right before a jump) and letting momentum carry slightly past the end before settling (Follow-Through—like knees bending softly on landing), which gives every movement unmistakable cartoon or cinematic life.
- **Aliases**: wind-up and settle, overshoot, animation principles, weight and recoil
- **Common Symptoms**: The character moves like a stiff plastic action figure—actions start and stop dead with no life or weight; Opening a compact / throwing a ball / jumping feels lifeless and mechanical
- **Example Prompt**: Add crisp preparation poses and soft settling motion to jumps, landings, and prop interactions—keeping player controls instant while letting landings and gestures carry believable weight.
- **Owning Roles**: `systems_designer`, `game_programmer`, `gameplay_animator`
- **Guidance**: Balance Jonathan Cooper's Feel vs. Anticipation rule: keep player action anticipation ultra-tight (1–2 ticks 16–33 ms frame-1 pose break so controls feel instant!) while expressing richer anticipation on enemy attacks (300–600 ms readable telegraph) and expressive follow-through/overshoot on landings, stops, and UI/prop reveals (back-out easing, cancelable on player input).
- **Tradeoff**: slower response
- **Verification**: Check silhouettes at action beats; Watch a jump landing and a prop reveal—do they feel livelier without slowing down your controls?

### Squash and Stretch
- **Plain English**: Subtly stretching a character or bouncy object taller as it rockets upward and squashing it slightly wider for a split-second when it lands—like a rubber ball—selling speed, elasticity, and joyful cartoon energy.
- **Aliases**: squash stretch, elastic bounce, volume-preserving deformation
- **Common Symptoms**: Bouncing and jumping feel stiff like dropping a bowling ball—make it bouncier and more playful!; My character looks weirdly paper-thin or stretched like a distorted glitch when they squash
- **Example Prompt**: Add subtle, volume-preserving stretch on takeoff and gentle cushion-squash on landing so movement feels lively and tactile without ever warping the character's proportions.
- **Owning Roles**: `systems_designer`, `game_programmer`, `gameplay_animator`
- **Guidance**: Apply volume-preserving visual-only mesh/sibling-leaf scaling (scale_x = scale_z = 1 / sqrt(scale_y), never scaling structural parent bones which injects matrix shear into child limbs!), keeping deformation subtle (±8%–18% for stylized 3D, ±20%–35% for cartoonish 2D) damped back to (1,1,1) over 80–160 ms (game-feel + technical_animator). Assert exact rest scale (1,1,1) after tween completion.
- **Tradeoff**: mesh distortion
- **Verification**: Compare extreme poses; Hop a few times—does the landing bounce feel playful and natural?

### Telegraphing
- **Plain English**: Giving the player an unmistakable visual and sound warning before a big attack or world event happens—like a glowing wind-up glint, distinct silhouette pose, and rising chime—so dodging or reacting feels earned and fair, never cheap.
- **Aliases**: attack tells, wind-up cues, readable anticipation, danger signifiers, telegraph
- **Common Symptoms**: I keep getting blindsided by attacks that come out of nowhere—I never had time to react!; I can't tell the difference between a light tap and an unblockable boss slam
- **Example Prompt**: Give big actions a clear three-part warning—a bold wind-up stance, an unmistakable glowing danger outline matching the exact impact zone, and a distinct warning chime—so you can read and react even on your first try.
- **Owning Roles**: `systems_designer`, `game_programmer`, `gameplay_animator`
- **Guidance**: Enforce >= 300–500 ms human-reaction telegraph windows on lethal enemy moves combining 3 redundant channels (colorblind- & mute-safe!): (1) high-contrast silhouette wind-up pose (gameplay_animator), (2) crisp shape-coded ground boundary matching exact physics hitbox (vfx_artist Riot Tier 1 readability), and (3) distinctive rising transient SFX (audio_director). Separate cue peak cleanly from active hitbox tick.
- **Tradeoff**: predictability
- **Verification**: Measure first encounter recognition; Try reacting with sound muted and then with sound on—can you read every danger beat clearly?

### Micro-stutter
- **Plain English**: Tiny, irritating split-second hiccups or trembling motion even when the FPS counter says "60 FPS"—caused by uneven frame delivery, unsynced camera updates, garbage-collection pauses, or uncompiled shaders hiccupping on first sight.
- **Aliases**: frame jitter, camera judder, physics-render beat, tiny hiccups, p99 frametime spikes
- **Common Symptoms**: The FPS counter says 60, so why does panning the camera still look subtly juddery and choppy?; Every time a new effect appears for the first time, the game hiccups for a split second!; Walking smoothly feels slightly uneven, like tiny invisible speed bumps
- **Example Prompt**: Track down the subtle choppy feeling even at 60 FPS—syncing the camera to smoothed movement frames, pre-warming first-time visual effects during loading, and clearing tiny memory pauses so panning stays consistently silky.
- **Owning Roles**: `release_engineer`, `game_programmer`, `technical_artist`
- **Guidance**: Diagnose and eliminate all four root causes (game_programmer + technical_artist): (1) Physics-vs-Render mismatch -> enable render interpolation on fixed-tick bodies & update camera in LateUpdate on interpolated transforms; (2) PSO/Shader compilation hitches -> pre-warm shader PSOs on scene load (0 hitches > 33.3 ms); (3) GC spikes -> zero-allocation hot loops (0 B/frame via object pooling); (4) Frame pacing -> track p99 and 1% low frametimes (scripts/engine_qa_pipeline.py audit-frametimes, PresentMon / Perfetto) rather than average FPS.
- **Tradeoff**: profiling overhead
- **Verification**: Repeat cold traversal and count spikes; Slowly orbit the camera while walking—are those subtle speed-bump hiccups completely gone?

### Rumble / Haptics
- **Plain English**: Physical vibrations and crisp micro-taps felt through a gamepad or phone—like a soft brush click, a gentle compact-latch snap, or a deep explosion thump—so your hands feel the texture of the world, not just your eyes and ears.
- **Aliases**: controller vibration, haptic feedback, tactile pulses, DualSense / iOS CoreHaptics
- **Common Symptoms**: Pressing buttons and opening things on my phone or controller feels totally lifeless in my hands; The controller vibrates way too aggressively and buzzes nonstop until my hands go numb
- **Example Prompt**: Add tailored tactile feedback—crisp little clicks for latches and menu snaps, gentle sweeps for actions, and deeper pulses for big moments—paired with an intensity slider and off switch.
- **Owning Roles**: `systems_designer`, `game_programmer`, `audio_director`
- **Guidance**: Map distinct dual-motor (low-frequency rumble for heavy thumps + high-frequency crisp ticks for UI latches/brush detents) or HD haptic envelopes (CoreHaptics AHAP / Android VibrationEffect / SDL 3.2 / DualSense) tightly aligned within ±15 ms of audio/visual transients (audio_director + game_programmer), cap sustained duration to prevent fatigue, and ship an explicit 0–100% Vibration Strength / Off toggle (XAG 115).
- **Tradeoff**: fatigue
- **Verification**: Test intensity settings and opt out; Test clicking a latch and triggering a big action on your controller or phone—does it feel subtly satisfying without buzzing too hard?

### Particle Bursts
- **Plain English**: A short, joyful spray of tiny floating specks—like landing dust puffs, twinkling cosmetics shimmer, or shattered confetti—that pops out at the exact moment something happens and fades away quickly so it never clutters the screen.
- **Aliases**: impact burst, dust puff, sparkle burst, radial emitter
- **Common Symptoms**: Landing from a jump, picking up an item, or completing a makeup look feels visually quiet—add a little celebratory pop!; The dust/sparkle effects stay on screen too long and block my view, or slow down the game
- **Example Prompt**: Add quick, sparkling burst accents on landings, pickups, and completed actions that pop crisply and clear out in under half a second so they add delight without cluttering the screen or slowing down mobile.
- **Owning Roles**: `vfx_artist`, `systems_designer`, `technical_artist`
- **Guidance**: Author pre-pooled, one-shot VFX Graph / Niagara / GPUParticles bursts (6–40 particles by feedback tier) with crisp initial velocity burst, fast drag, rapid opacity fade (<= 250–400 ms screen recovery), near-camera soft fade (0.5–1.5 m), polygon-trimmed alpha cutouts, and hard global/emitter caps verified via scripts/shader_vfx_pipeline.py audit-vfx-budget (<= 4× sustained quad overdraw).
- **Tradeoff**: Deliver instant tactile hit feedback, at the cost of transparent overdraw on mobile if particle size and lifetime are uncapped.
- **Verification**: Try landing and completing an interaction—does the visual pop feel just right?

### Hit Sparks
- **Plain English**: Sharp, directional bursts of bright streaks flying right out of the exact spot where two objects collide—like steel clashing on steel or a glowing burst where a tool strikes—instantly showing where and how hard contact happened.
- **Aliases**: impact sparks, contact flash burst, clash sparks, directional impact streaks
- **Common Symptoms**: Hits feel mushy because nothing visually pops at the exact point of impact; Make blocks, parries, and sword clashes throw crisp directional sparks
- **Example Prompt**: Add sharp directional sparks right at the exact contact point so strikes and clashes spray energy along the impact angle and stay easy to see against both bright and dark backdrops.
- **Owning Roles**: `vfx_artist`, `systems_designer`, `technical_artist`
- **Guidance**: Spawn velocity-aligned stretched-billboard spark streaks oriented along the contact surface normal/reflection vector at exact collision world coordinates (triggered on tick 0 of hitstop so sparks bloom during impact freeze!), layered with premultiplied-alpha dark backing ring for visibility over bright sunlit snow (vfx_artist + audit-pse <= 3 Hz compliance).
- **Tradeoff**: Pinpoint exact contact frames and weapon impact angle, requiring PSE-safe flash clamping and strict max-spawn pooling.
- **Verification**: Test a strike and a block—does the exact hit point read crisply?

### Trail Renderers / Ribbons
- **Plain English**: A sleek, glowing ribbon of motion painted smoothly through the air behind a swinging weapon, dashing character, or gliding brush—making fast movement easy for your eyes to follow and turning quick arcs into sweeping visual poetry.
- **Aliases**: motion ribbon, weapon arc trail, smear trail, dash ribbon
- **Common Symptoms**: Fast swings and dashes happen so quickly I lose track of where the blade or character went!; The sword trail looks jagged like broken flat triangles when swinging fast; Add a graceful glowing ribbon behind the brush / sword / dash
- **Example Prompt**: Add a smooth, tapering motion ribbon following fast swings and dashes—curved cleanly even at high speed and size to match the real reach—so fast arcs read effortlessly.
- **Owning Roles**: `vfx_artist`, `systems_designer`, `technical_artist`
- **Guidance**: Configure spline-subdivided ribbon emitters (Unity TrailRenderer / VFX Graph Strip, Godot RibbonTrailMesh, UE5 Niagara Ribbon) sampled at fixed high-frequency sub-steps (eliminating polygonal kinks on rapid swings!), matching ribbon outer width 1:1 to authoritative swing hitbox reach, tapering alpha/width cleanly over 120–250 ms, and flushing ribbon history on teleports/pool recycles so streaks never stretch across the map.
- **Tradeoff**: Make fast sword arcs and projectiles easy to read across frames, but low sample rates create jagged polygons on rapid swings.
- **Verification**: Perform a quick swipe and a teleport/respawn—does the trail look silky with no stray lines across the room?

## Camera Systems

### Perspective vs. Orthographic
- **Plain English**: Two ways a camera sees depth: Perspective works like a human eye or real camera (far objects shrink naturally toward a horizon), while Orthographic removes shrinking completely so parallel lines stay perfectly straight—creating that crisp, tabletop architectural blueprint or board-game look.
- **Aliases**: 3D depth lens vs flat isometric lens, FOV projection, parallel projection
- **Common Symptoms**: Buildings at the edge of the screen tilt awkwardly outward—I want a neat flat tabletop diorama look!; The scene looks flat like a cardboard cutout, give it natural real-world depth and lens feel
- **Example Prompt**: Calibrate the camera lens type—using a natural, distortion-free 50mm-style depth lens for portraits and exploration (or a clean parallel tabletop lens for overview mode)—so faces and buildings hold flattering proportions.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Lock projection mode per camera context (camera-systems + cinematics-trailer-director): use Perspective with calibrated physical focal lengths (24–35 mm wide establishing, 50 mm natural portrait/studio zero-distortion, 60°–75° vertical / 90° horizontal gameplay) for immersive 3D exploration and face close-ups; use Orthographic (or telephoto 15°–25° narrow-FOV pseudo-ortho when perspective depth/shadows are needed) for miniature diorama/tactical views and 2D pixel-perfect scenes.
- **Tradeoff**: Perspective conveys immersive 3D depth while orthographic gives distortion-free tactical/isometric clarity at the loss of distance foreshortening.
- **Verification**: Check objects near the screen edges—do the proportions look natural without awkward stretching?

### First-Person (FPS)
- **Plain English**: Looking directly through your character's own eyes so you feel completely stepped inside the world—ideal for close-up inspection, immersive exploration, or precision aiming.
- **Aliases**: first-person view, eye-level camera, POV camera
- **Common Symptoms**: Let me look right through the character's eyes instead of floating behind them; Walking in first-person makes me feel seasick because of all the head bobbing!; My view clips into the walls when I lean close
- **Example Prompt**: Set up an eye-level first-person view with comfortable wide-angle adjustment, minimal head bob (with an off switch), and wall clearance so held items never clip into surfaces.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Mount camera at calibrated eye height (1.60–1.70 m), clamp pitch (±85° preventing gimbal inversion), use unscaled mouse/stick input curves (sensitivity decoupled from window scaling), offer FOV 75°–105° + Head Bob Off / Subtle + optional center dot reticle (XAG 115 motion-sickness mitigation), and set near clip plane (0.05–0.10 m) + separate viewmodel depth/FOV layer so held hands/tools never clip walls.
- **Tradeoff**: Maximizes immersion and aim precision, but demands high-FOV comfort guards, crisp viewmodels, and hides character outfits.
- **Verification**: Walk close to a wall and turn swiftly—does the view feel comfortable and steady?

### Third-Person Over-the-Shoulder (OTS)
- **Plain English**: Positioning the camera slightly behind and off to one shoulder of your character so you get to admire your customized outfit and character animations while keeping a clear, unobstructed view straight ahead.
- **Aliases**: OTS camera, third-person follow, shoulder offset camera
- **Common Symptoms**: My own character's head is blocking everything directly in front of me!; I want a cozy third-person camera like Infinity Nikki, Genshin, or Resident Evil where I can see my character and the street ahead clearly
- **Example Prompt**: Frame the camera slightly over your character's shoulder so you can always see your outfit clearly while keeping a clean sightline right down the center of the street—and gently fades the character out if you back into a tight corner.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Configure orbital pivot at upper-chest height (~1.35–1.50 m) with subtle horizontal shoulder offset (0.35–0.60 m right, smoothly mirrorable near tight right walls), 3.0–5.5 m exploration arm length (1.5–2.2 m close-up OTS inspect), clamped pitch (-40°..+70°), SpringArm/Deoccluder collision pull-in, and smooth character-fade (dither alpha) if camera pushes within < 0.8 m.
- **Tradeoff**: Balances character presence with accurate aiming, requiring careful shoulder-swap and tight wall-collision spring-arm tuning.
- **Verification**: Walk through a narrow doorway and look ahead—is your path always clear?

### Top-Down
- **Plain English**: Looking down over the scene from high above—either straight overhead or gently tilted—so you can see the whole room layout, garden grid, or surrounding crowd all at once.
- **Aliases**: overhead camera, bird's-eye view, angled overhead
- **Common Symptoms**: Give me an overhead view so I can see the whole backyard garden / room layout at once; The roof of the house blocks my character whenever I walk inside!
- **Example Prompt**: Set up an angled overhead view that shows your whole layout clearly while automatically fading away roofs and tall foreground walls whenever you step behind them.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Set high-elevation angle (55°–85° pitch; pure 90° flattens character silhouettes—prefer 60°–70° angled overhead for readable faces/walls!), wire automatic roof/foreground-wall cutaway fades along camera-to-player ray, apply framing deadzone + subtle velocity look-ahead, and clamp view edges strictly to room/level rectangle (camera-systems).
- **Tradeoff**: Provides broad tactical awareness and clean readability, while reducing vertical horizon spectacle and close-up facial detail.
- **Verification**: Walk indoors and around the edges of the garden—can you always see your character and surrounding space cleanly?

### Isometric
- **Plain English**: Looking down from a fixed diagonal corner angle—like peeking into an architectural dollhouse—showing the front, side, and top of every building and character simultaneously with crystal clarity.
- **Aliases**: dimetric camera, 3/4 angled diorama camera, tactical isometric
- **Common Symptoms**: Give me that classic diagonal dollhouse view like Animal Crossing interiors, Hades, or Diablo; When I push Up on the stick, my character walks diagonally instead of straight up the screen!
- **Example Prompt**: Position the camera at a classic diagonal dollhouse angle and align your stick directions to match the screen—so pushing up always walks straight up your screen—while fading any foreground walls that step between you and your character.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Lock 45° yaw and 35.264° (true isometric) or 30° (2:1 pixel dimetric) pitch with orthographic or 20°–25° low-distortion telephoto FOV; rotate movement input vector into camera-yaw screen space so pushing Up moves smoothly up-screen rather than awkwardly along world X/Z; pair with wall-cutaway shaders (camera-systems).
- **Tradeoff**: Maintains consistent scale across the screen for strategic clarity, but makes vertical jump height harder to judge without drop shadows.
- **Verification**: Walk around a room corner—do the directions feel completely natural?

### Fixed-Angle
- **Plain English**: Placing cameras in deliberately composed, studio-lit spots—like a beauty vanity mirror angle, a photo booth lens, or a dramatic hallway viewpoint—so every shot looks like a hand-framed painting or photograph without the player having to wrestle camera controls.
- **Aliases**: static camera, security/cinematic camera, station camera, preset showcase angle
- **Common Symptoms**: During the makeup chair / dialogue / storefront showcase, lock the camera into a gorgeous flattering angle so the player doesn't accidentally aim it at the floor; I want classic dramatic fixed camera angles in each room like early Resident Evil or Final Fantasy
- **Example Prompt**: Frame dedicated showcase camera angles for each station and blend smoothly between them so every scene looks studio-composed without requiring manual camera adjustments.
- **Owning Roles**: `game_programmer`, `systems_designer`, `cinematics_trailer_director`
- **Guidance**: Author composed virtual cameras (Unity CinemachineCamera, Godot PhantomCamera3D, UE5 CineCameraActor) with explicit focal lengths (50 mm beauty/portrait, 35 mm room showcase), smooth ease-in-out blend curves (0.35–0.65 s) between stations, rule-of-thirds subject anchors, camera-relative movement hold during angle cuts (preventing instant stick reversal glitches on room-cut!), and ResetDynamics on hard cuts (cinematics-trailer-director).
- **Tradeoff**: Allows handcrafted cinematic framing and tight art control, at the risk of disorienting directional input flips across camera cuts.
- **Verification**: Switch between standing, chair, and preview views—does every angle feel flattering and effortless?

### Side-Scroller
- **Plain English**: Viewing the world straight from the side like a theater stage or comic strip—moving left, right, up, and down—with smart camera framing that shows what's coming ahead and hides empty space outside the level walls.
- **Aliases**: 2D side view, platformer camera, 2.5D side camera
- **Common Symptoms**: Make a side-view camera like Hollow Knight or Mario that doesn't bounce up and down on every tiny little hop!; The camera shows empty black void past the left edge of the level
- **Example Prompt**: Build a smooth side-view camera that looks ahead in the direction you run, stays steady vertically during small hops so the horizon doesn't bounce, and stops neatly at room walls so you never see empty void.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Pair horizontal Look-Ahead + Vertical Platform Snapping (locking Y-axis to last grounded platform height until player lands on a new ledge or exceeds bottom/top safety margin—eliminating dizzying vertical bounce on every jump!) + View-Rect Level Bounds Clamping (clamping frustum edges accounting for zoom, never just center point!) via camera-systems.
- **Tradeoff**: Delivers razor-sharp 2D platforming clarity and simple controls, while constraining world exploration to a single depth plane.
- **Verification**: Run, hop, and climb to a higher ledge—does the framing stay calm and clear?

### Camera Damping / Smooth Follow
- **Plain English**: Letting the camera glide softly behind your character like a steady movie cameraman on wheels—absorbing tiny bumps and abrupt stops so the screen never jerks harshly, while never lagging so far behind that you lose sight of yourself.
- **Aliases**: camera smoothing, camera lag, spring follow, SmoothDamp
- **Common Symptoms**: The camera jerks harshly every time I tap a step or stop suddenly—it's exhausting to watch; The camera feels sluggish and rubbery, trailing way too far behind when I sprint; The camera feels smoother on my 120 Hz monitor than on my 60 Hz laptop!
- **Example Prompt**: Tune the camera's follow smoothness so it glides gently over quick taps and sudden stops—keeping identical steady pacing whether you play at 30, 60, or 120 FPS—without ever trailing sluggishly behind.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Replace frame-rate-dependent lerp(a, b, 0.1) with frame-rate-independent exponential damping (1 - exp(-rate * dt), rate ~ 6–12) or critically damped spring (Vector3.SmoothDamp, smoothTime ~ 0.08–0.18 s) updated strictly in LateUpdate on interpolated physics transforms; verify identical trailing lag at dt = 1/30 and dt = 1/144 (camera-systems).
- **Tradeoff**: over-damping (smoothTime > 0.3 s) induces motion lag and hides edges during sprints.
- **Verification**: Measure settling after sudden stops; Sprint and slam to a halt—does the camera settle softly without feeling laggy?

### Look-Ahead
- **Plain English**: Gently sliding the camera slightly ahead of where you're walking or aiming so you have extra screen space in front of you to spot incoming turns, characters, or hazards early—instead of staring at empty space behind your back.
- **Aliases**: camera lead, camera offset, travel lead
- **Common Symptoms**: I keep running blind into hazards or villagers because the character is dead-center and I can't see what's coming ahead!; When I flip directions quickly, the camera whips violently left and right!
- **Example Prompt**: Shift the camera subtly forward in the direction you travel so you can always see plenty of road ahead—with a gentle cushion so tiny back-and-forth turns never make the camera whip back and forth.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Bias camera target along smoothed velocity vector (look_ahead_dist = 1.0–2.5 m or 10%–18% screen width) gated by a short reversal threshold (150–250 ms sustained movement before flipping side) and slow ease rate (rate ~ 2.5–4.0) so rapid back-and-forth wiggles never cause nauseating camera whip (camera-systems).
- **Tradeoff**: reversal pops
- **Verification**: Reverse at full speed and check visibility; Run down a lane and reverse quickly—can you see well ahead without jarring flips?

### Camera Deadzone
- **Plain English**: An invisible quiet box near the center of the screen where your character can take tiny adjustment steps without dragging the entire background along—preventing dizzying screen jitter whenever you fidget or turn around in place.
- **Aliases**: framing deadzone, soft zone, drag margin, focus box
- **Common Symptoms**: Every tiny little micro-step or turn shakes the whole background back and forth—it makes me dizzy!; Keep the camera calm while I make small adjustments inside a small area
- **Example Prompt**: Add a calm center zone to the camera so small micro-steps and pivots let your character move freely without jostling the whole room around you, while smoothly following as soon as you stride forward.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Configure an explicit screen-space deadzone box (±6%–12% width, ±5%–10% height; CinemachinePositionComposer Dead Zone / Godot Camera2D Drag Margins / custom overflow focus box) where the camera only begins damped tracking once the player exits the deadzone, transitioning smoothly into a hard-clamp boundary so the player never leaves screen.
- **Tradeoff**: Stops micro-jitter during tiny player adjustments, but an oversized deadzone delays forward sightlines during fast direction changes.
- **Verification**: Take a couple small steps left and right—does the world feel much calmer?

### FOV Kick (Speed FOV)
- **Plain English**: Gently widening the camera's field of view by a few degrees when you sprint, dash, or boost—pulling the edges of the world slightly faster past you to create an exhilarating rush of speed without changing actual movement fairness.
- **Aliases**: speed FOV, sprint zoom-out, dynamic FOV, impact FOV punch
- **Common Symptoms**: Sprinting and dashing barely feel any faster than walking—give me a real sense of speed!; The sudden zoom-out when sprinting makes my eyes feel strained
- **Example Prompt**: Add a subtle wide-angle speed swell whenever you sprint or dash so bursts of speed feel exhilarating, then smoothly relaxes back when you slow down—with a comfort toggle to lock FOV flat if preferred.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Modulate vertical FOV gently (+4°..+10° max delta, eased smoothly over 0.15–0.30 s ramp-in and 0.25–0.45 s settle) proportional to normalized sprint/dash velocity, strictly respecting an explicit Reduce Motion / Disable Dynamic FOV accessibility toggle (ux_researcher) and never altering aiming sensitivity disproportionately (scale sensitivity by tan(fov/2)).
- **Tradeoff**: Amplifies exhilarating sprint/boost speed sensation cheaply, but extreme or abrupt FOV swings induce motion sickness and edge stretch.
- **Verification**: Trigger a sprint—do you feel that satisfying burst of momentum?

### Dolly Zoom (Vertigo Effect)
- **Plain English**: Moving the camera physically closer while zooming the lens wider (or backing up while zooming in) at the exact same rate—keeping the person in front the exact same size while the background dramatically stretches or closes in behind them, creating an instant jaw-dropping moment of awe or suspense.
- **Aliases**: zolly, Hitchcock zoom, vertigo lens effect
- **Common Symptoms**: I want that dramatic movie moment when a huge revelation hits and the background feels like it stretches away behind the character!; Give the big reveal / dramatic gasp shot a cinematic Jaws / Vertigo lens shift
- **Example Prompt**: Choreograph a cinematic perspective-shift shot for that reveal moment—keeping the character steady in frame while the room subtly expands behind them for dramatic emotional punch (switching to a gentle classic push-in if Reduced Motion is enabled).
- **Owning Roles**: `game_programmer`, `systems_designer`, `cinematics_trailer_director`
- **Guidance**: Lock subject apparent screen height via exact frustum invariance distance(t) = subject_half_height / tan(fov_y(t) / 2) while smoothly sweeping fov_y (35° <-> 65° over 0.6–1.5 s eased curve) inside scripted cutscenes/reveals (Unity Cinemachine / Godot Camera3D / UE5 CineCamera), gated behind Reduce Motion fallback (gentle clean static push-in when reduced motion is active).
- **Tradeoff**: Creates dramatic cinematic unease on cue, but disorients players if triggered during active movement or combat.
- **Verification**: Watch the reveal beat—does it deliver that movie-like gasp?

### Dutch Angle
- **Plain English**: Slightly tilting the camera sideways so the horizon sits at a diagonal slant—an instant visual shorthand from cinema for unease, mischief, high-energy action, or stylish photo-mode flair.
- **Aliases**: canted angle, tilted horizon, camera roll tilt
- **Common Symptoms**: Make this spooky / mischievous / high-energy cutscene shot feel edgier and off-balance!; Let players tilt the camera angle artistically in Photo Mode
- **Example Prompt**: Add a subtle cinematic horizon tilt for that dramatic beat (and an artistic tilt slider in Photo Mode) while keeping everyday walking strictly level so it never causes dizziness.
- **Owning Roles**: `game_programmer`, `systems_designer`, `cinematics_trailer_director`
- **Guidance**: Apply controlled camera Z-roll (3°–12° subtle tension/style; 15°–25° stylized photo mode or dramatic villain reveal; never sustained during general locomotion where tilted horizons trigger simulator sickness!) via Cinemachine Dutch property / Camera3D.rotation.z / CineCamera roll, clamped to 0° when Reduce Motion is enabled outside voluntary Photo Mode.
- **Tradeoff**: Signals tension or chaos stylishly in cutscenes, but sustained horizon tilt rapidly causes player discomfort during normal play.
- **Verification**: Preview the dramatic shot—does the tilted framing give it that extra spark of energy?

### Camera Collision / Spring Arm
- **Plain English**: Mounting the camera on an invisible telescoping selfie-stick that smoothly pulls inward whenever a wall, tree, or pillar gets behind you—so the camera never pokes behind walls into empty void or hides your character behind a bookshelf.
- **Aliases**: camera deoccluder, anti-clip camera, wall push-in, SpringArm3D
- **Common Symptoms**: Whenever I back up against a wall, the camera clips right through the wall and I see the hollow inside of the building!; Trees and shop awnings constantly block my view of my character!; The camera snaps back and forth violently when walking past skinny lampposts
- **Example Prompt**: Mount the camera on a smart telescoping arm that pulls smoothly inward before touching walls, ignores skinny lampposts so it won't twitch, and gently glides back out once you're in open space.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Use a spherecast (radius 0.18–0.28 m) on a dedicated CameraOcclude collision layer (excluding thin lampposts/foliage/small props to stop snapping!) with asymmetric smoothing: instant/fast pull-in (<= 0.03 s preventing wall clip) + gentle damped push-out (0.25–0.45 s preventing jitter), paired with character alpha-dither fade if compressed < 0.8 m (Unity CinemachineDeoccluder, Godot SpringArm3D, UE5 USpringArmComponent).
- **Tradeoff**: Prevents cameras from clipping behind walls, requiring fast zoom-in with slow smooth zoom-out to stop jarring bounce flicker.
- **Verification**: Back into a tight indoor corner and walk past a streetlamp—does the view stay clean with zero wall clipping?

### Lock-On Framing
- **Plain English**: Automatically steering the camera to keep both your character and whoever you're focused on (a rival, a dance partner, or a villager you're speaking with) framed cleanly together in view so you never have to fight the right stick mid-interaction.
- **Aliases**: target lock camera, Z-targeting, two-shot framing, dynamic focus framing
- **Common Symptoms**: During boss fights or circling around an NPC, I keep losing sight of them and wrestling the camera!; Keep both my character and the target nicely framed together like Zelda or Dark Souls
- **Example Prompt**: Add smart focus framing that keeps both your character and your locked target comfortably in view as you circle around them, adjusting height smoothly without ever spinning wildly up close.
- **Owning Roles**: `game_programmer`, `systems_designer`
- **Guidance**: Compute a weighted midpoint anchor (60% player + 40% target, dynamically adjusting arm distance and pitch by target height/separation) using CinemachineTargetGroup / PhantomCamera3D follow-group / custom spring-damped orbit, clamping yaw rate to prevent dizzying spin when passing directly underneath tall targets, and breaking lock cleanly on sustained occlusion (> 1.5 s) or range exit.
- **Tradeoff**: Keeps both player and target clearly readable in duels, but needs smooth target switching and quick breakaway against crowds.
- **Verification**: Circle all the way around a target—do both characters stay effortlessly framed?

### Rail Camera
- **Plain English**: Guiding the camera smoothly along an invisible movie-set dolly track—following your character down a scenic alleyway, sweeping across a village sunrise, or curving gracefully around a salon chair—for effortless cinematic framing.
- **Aliases**: dolly track, spline camera, camera track, guided scenic camera
- **Common Symptoms**: When the player arrives at Hearthstone Station / enters the grand hall, sweep the camera gracefully along a scenic path!; In this tight hallway, guide the camera cleanly along a preset track instead of bouncing off every wall
- **Example Prompt**: Build a smooth guided camera track that glides gracefully along the path as you walk through, then hands control seamlessly back to your normal camera at the end without any sudden snap.
- **Owning Roles**: `game_programmer`, `systems_designer`, `cinematics_trailer_director`
- **Guidance**: Author smooth spline tracks (Unity CinemachineSplineDolly, Godot Path3D + PhantomCamera3D, UE5 CameraRig_Rail + Sequencer) driven either by closest-point projection of player progress (auto-dolly with damped path-position interpolation) or timeline keyframe beats, blending smoothly (0.5–1.0 s ease) into and out of free player orbit without jarring heading snaps (cinematics-trailer-director).
- **Tradeoff**: Guarantees breathtaking guided sightlines and drama, at the cost of removing free player look-around control.
- **Verification**: Walk from the entrance all the way through the passage—does the transition feel like a seamless movie shot?

## Studio Core (Game feel)

### Fast fall
- **Plain English**: Increase descent on deliberate input
- **Aliases**: quick drop
- **Common Symptoms**: falling too slowly
- **Example Prompt**: Address Fast fall so the player sees clean results verified by: Compare neutral and held descent.
- **Owning Roles**: `game_programmer`
- **Guidance**: Increase descent on deliberate input
- **Tradeoff**: missed landings
- **Verification**: Compare neutral and held descent

### Step-up / step offset
- **Plain English**: Probe headroom before stepping up
- **Aliases**: step offset, step height
- **Common Symptoms**: stuck on curbs
- **Example Prompt**: Address Step-up / step offset so the player sees clean results verified by: Sweep curb heights around limit.
- **Owning Roles**: `game_programmer`
- **Guidance**: Probe headroom before stepping up
- **Tradeoff**: climbing barriers
- **Verification**: Sweep curb heights around limit

### Slope handling
- **Plain English**: Project movement onto walkable slopes
- **Aliases**: slope limit
- **Common Symptoms**: slides downhill
- **Example Prompt**: Address Slope handling so the player sees clean results verified by: Test inclines around threshold.
- **Owning Roles**: `game_programmer`
- **Guidance**: Project movement onto walkable slopes
- **Tradeoff**: steep slope exploits
- **Verification**: Test inclines around threshold

### Easing curves
- **Plain English**: Ease starts and stops
- **Aliases**: tweening
- **Common Symptoms**: motion feels robotic
- **Example Prompt**: Address Easing curves so the player sees clean results verified by: Plot endpoint velocities.
- **Owning Roles**: `gameplay_animator`, `game_programmer`
- **Guidance**: Ease starts and stops
- **Tradeoff**: laggy controls
- **Verification**: Plot endpoint velocities

### Juice
- **Plain English**: Accent meaningful transitions
- **Aliases**: game juice
- **Common Symptoms**: actions feel flat
- **Example Prompt**: Address Juice so the player sees clean results verified by: Compare action recognition with effects muted.
- **Owning Roles**: `game_programmer`, `vfx_artist`
- **Guidance**: Accent meaningful transitions
- **Tradeoff**: visual noise
- **Verification**: Compare action recognition with effects muted

### Feedback layering (sound + visual + haptic)
- **Plain English**: Align sound visuals and vibration to one event
- **Aliases**: multisensory feedback
- **Common Symptoms**: missed action cues
- **Example Prompt**: Address Feedback layering (sound + visual + haptic) so the player sees clean results verified by: Disable channels individually and verify comprehension.
- **Owning Roles**: `game_programmer`, `vfx_artist`
- **Guidance**: Align sound visuals and vibration to one event
- **Tradeoff**: sensory overload
- **Verification**: Disable channels individually and verify comprehension

### Adaptive triggers
- **Plain English**: Vary resistance with action state
- **Aliases**: trigger resistance
- **Common Symptoms**: triggers feel flat
- **Example Prompt**: Address Adaptive triggers so the player sees clean results verified by: Verify equivalent standard controls.
- **Owning Roles**: `game_programmer`, `audio_director`
- **Guidance**: Vary resistance with action state
- **Tradeoff**: access barriers
- **Verification**: Verify equivalent standard controls

### Turn rate / sensitivity curves
- **Plain English**: Shape angular response by deflection
- **Aliases**: sensitivity curves, turn speed
- **Common Symptoms**: camera turns too fast
- **Example Prompt**: Address Turn rate / sensitivity curves so the player sees clean results verified by: Measure full turn time.
- **Owning Roles**: `game_programmer`
- **Guidance**: Shape angular response by deflection
- **Tradeoff**: inconsistent muscle memory
- **Verification**: Measure full turn time

### Weight / heft
- **Plain English**: Coordinate acceleration and settling
- **Aliases**: heft, perceived weight
- **Common Symptoms**: movement feels weightless
- **Example Prompt**: Address Weight / heft so the player sees clean results verified by: Compare perceived mass at equal response time.
- **Owning Roles**: `gameplay_animator`
- **Guidance**: Coordinate acceleration and settling
- **Tradeoff**: sluggishness
- **Verification**: Compare perceived mass at equal response time

### Momentum preservation
- **Plain English**: Retain tangential velocity through transitions
- **Aliases**: carry speed
- **Common Symptoms**: losing speed on landing
- **Example Prompt**: Address Momentum preservation so the player sees clean results verified by: Chain landings and check speed cap.
- **Owning Roles**: `game_programmer`
- **Guidance**: Retain tangential velocity through transitions
- **Tradeoff**: runaway speed
- **Verification**: Chain landings and check speed cap

## Studio Core (Responsiveness)

### Perceived latency
- **Plain English**: Acknowledge input locally
- **Aliases**: perceived delay
- **Common Symptoms**: buttons feel slow
- **Example Prompt**: Address Perceived latency so the player sees clean results verified by: Time first visible response.
- **Owning Roles**: `game_programmer`, `ui_designer`
- **Guidance**: Acknowledge input locally
- **Tradeoff**: false confirmation
- **Verification**: Time first visible response

### Optimistic UI
- **Plain English**: Show reversible pending state
- **Aliases**: optimistic updates
- **Common Symptoms**: waiting for confirmation
- **Example Prompt**: Address Optimistic UI so the player sees clean results verified by: Force rejection and verify recovery.
- **Owning Roles**: `game_programmer`, `ui_designer`
- **Guidance**: Show reversible pending state
- **Tradeoff**: rollback flicker
- **Verification**: Force rejection and verify recovery

### Graceful degradation
- **Plain English**: Disable optional effects first
- **Aliases**: fallback mode
- **Common Symptoms**: weak devices fail
- **Example Prompt**: Address Graceful degradation so the player sees clean results verified by: Force minimum hardware settings.
- **Owning Roles**: `game_programmer`, `ui_designer`
- **Guidance**: Disable optional effects first
- **Tradeoff**: lower fidelity
- **Verification**: Force minimum hardware settings

### Progressive enhancement
- **Plain English**: Start from functional defaults
- **Aliases**: enhanced mode
- **Common Symptoms**: unsupported features
- **Example Prompt**: Address Progressive enhancement so the player sees clean results verified by: Disable optional capabilities.
- **Owning Roles**: `game_programmer`, `ui_designer`
- **Guidance**: Start from functional defaults
- **Tradeoff**: extra paths
- **Verification**: Disable optional capabilities

### Skeleton screens / placeholders
- **Plain English**: Reserve final layout while loading
- **Aliases**: skeleton screens, loading placeholders
- **Common Symptoms**: blank loading screen
- **Example Prompt**: Address Skeleton screens / placeholders so the player sees clean results verified by: Measure layout shifts.
- **Owning Roles**: `game_programmer`, `ui_designer`
- **Guidance**: Reserve final layout while loading
- **Tradeoff**: misleading progress
- **Verification**: Measure layout shifts

### Instant feedback
- **Plain English**: Show pressed state immediately
- **Aliases**: immediate response
- **Common Symptoms**: clicks feel ignored
- **Example Prompt**: Address Instant feedback so the player sees clean results verified by: Capture first frame after click.
- **Owning Roles**: `game_programmer`, `ui_designer`
- **Guidance**: Show pressed state immediately
- **Tradeoff**: duplicate cues
- **Verification**: Capture first frame after click

### Debounce / throttle
- **Plain English**: Coalesce repeated events
- **Aliases**: debounce, throttle events
- **Common Symptoms**: duplicate clicks
- **Example Prompt**: Address Debounce / throttle so the player sees clean results verified by: Replay bursts and isolated taps.
- **Owning Roles**: `game_programmer`, `ui_designer`
- **Guidance**: Coalesce repeated events
- **Tradeoff**: lost presses
- **Verification**: Replay bursts and isolated taps
