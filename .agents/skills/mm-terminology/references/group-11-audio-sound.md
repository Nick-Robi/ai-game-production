# Group 11: Audio & Sound Design

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **26**.

## Spatial & Mixing

### Spatial / 3D Audio
- **Plain English**: Making sounds come from where objects actually are in the world—so a waterfall on your left stays on your left and spins behind you when you turn around.
- **Aliases**: 3D sound, positional audio, world-space audio, spatialized audio
- **Common Symptoms**: I can't tell where the enemy / sound is coming from; Everything sounds flat, like it's playing right inside my head; When I turn the camera, the crackling fireplace doesn't move to my other ear
- **Example Prompt**: Anchor the sound directly to the object in the world so it follows your camera as you turn.
- **Owning Roles**: `audio_director`, `game_programmer`
- **Guidance**: Convert point emitters from 2D stereo to mono dry 48 kHz / 24-bit 3D-spatialized sources (spatialBlend = 1.0, AudioStreamPlayer3D, UE5 Attenuation Spatialization) positioned on world-anchored emitters with listener orientation synced to camera/character ear offset. Pair with Distance Attenuation (#3), Reverb Zones (#5), and mono-fold-down phase check (correlation r >= 0). Reserve 2D non-spatial routing strictly for UI, narrator VO, and non-diegetic music.
- **Tradeoff**: Mono emitters lose wide stereo shimmer up close; add controlled stereo spread at < 1.5 m proximity if an emitter is large (e.g., waterfall).
- **Verification**: Blind test directions across devices; Put on headphones or speakers, walk past it, and rotate in a circle—does the sound clearly stay pinned to where the object sits?

### Binaural Audio / HRTF
- **Plain English**: Headphone-grade 3D sound that mimics how your outer ears and head shape audio, letting you tell whether a sound is above, below, in front of, or directly behind you—not just left or right.
- **Aliases**: HRTF, Head-Related Transfer Function, 3D headphone audio, Tempest 3D, Windows Sonic, Dolby Atmos for Headphones
- **Common Symptoms**: On headphones I can tell left vs right, but I can't tell if footsteps are upstairs or right behind me; I want super-immersive headphone audio where whispers feel right over my shoulder
- **Example Prompt**: Switch on true headphone 3D shaping so sounds above, below, and behind you sound distinct from sounds in front.
- **Owning Roles**: `audio_director`
- **Guidance**: Enable spatializer plugin using SOFA HRTF profiles (Steam Audio / Project Acoustics / Wwise Spatial Audio / Unity Spatializer SDK / Godot AudioServer + Steam Audio GDExtension / Web Audio PannerNode { panningModel: 'HRTF' }). Enforce headphone-mode toggle vs speaker-safe downmix (r >= 0 mono compatibility so handheld/TV speakers don't get comb-filtered timbre coloration); keep binaural processing off non-diegetic music and UI buses.
- **Tradeoff**: Higher per-voice CPU cost and slight tonal coloration on non-headphone speakers; restrict active HRTF voices via Voice Limiting (#20).
- **Verification**: Blind test directions across devices; Try closing your eyes with headphones on and see if you can point to the sound source without looking.

### Distance Attenuation
- **Plain English**: How quickly a sound gets quieter (and slightly duller) as you walk farther away from it, until it fades out completely at a set distance.
- **Aliases**: rolloff curve, distance falloff, min/max audible distance, inverse-square falloff, air absorption
- **Common Symptoms**: I can hear the blacksmith hammering from across the entire town at full volume; The fountain cuts off abruptly like a light switch when I take one step back; Far-away sounds still sound weirdly bright and crispy like they're right next to my ear
- **Example Prompt**: Set a natural fade-out curve so the sound stays clear up close, softens smoothly as you walk down the street, and loses harsh high-pitched detail in the distance before vanishing silently.
- **Owning Roles**: `audio_director`
- **Guidance**: Configure physically grounded logarithmic/custom rolloff curves per emitter class (minDistance reference radius 1–3 m, maxDistance silence fade-out 15–60 m smoothly reaching -80 dB rather than hard-clamping at maxDistance). Couple distance curve with gentle high-frequency air-absorption LPF (18 kHz -> 3.5 kHz across 10–50 m) and virtual-voice culling (Kill for short one-shots, Send to Virtual for loops below -60 dB).
- **Tradeoff**: Pure inverse-square drops too steeply for large landmarks; tune custom spline falloffs per gameplay readability tier.
- **Verification**: Walk away from the source and back—does it fade smoothly without any sudden pop?

### Audio Occlusion & Obstruction
- **Plain English**: Making sounds behind a solid wall feel muffled and distant (occlusion), while sounds around an open doorway or behind a pillar keep their room echo as they bend around the corner (obstruction / diffraction).
- **Aliases**: audio occlusion, audio obstruction, sound behind walls, portal diffraction, acoustic geometry
- **Common Symptoms**: I can hear people talking clearly right through solid stone walls; The rain sounds just as loud inside the shop as outside on the street; Walking around a corner makes the music snap between loud and silent instead of softening
- **Example Prompt**: Apply dynamic low-pass muffling when walls or closed doors block a sound source while letting sound spill naturally around open doorways.
- **Owning Roles**: `audio_director`, `game_programmer`
- **Guidance**: Wire physics raycast / Rooms & Portals acoustic propagation (Wwise Spatial Audio / Steam Audio / Unity raycast LPF+gain controller / Godot AudioServer bus send + raycast): Obstruction (object blocks direct path, open space around it): attenuate dry direct path (-4 to -10 dB, LPF 1.8–4 kHz) while keeping wet reverb send intact. Occlusion (fully sealed barrier/wall): attenuate both direct and wet paths (-12 to -24 dB, LPF 400–1200 Hz) tagged by wall material (wood vs stone vs glass). Smooth parameter changes over 80–150 ms interpolation and throttle raycasts to 10–15 Hz staggered buckets so corners never pop and CPU stays < 0.5 ms.
- **Tradeoff**: Raycast probe CPU overhead and wall-edge jitter without smoothing hysteresis.
- **Verification**: Walk behind walls and through doors; Step inside the room and walk past the doorway—does the outside sound soften naturally without popping?

### Reverb Zones
- **Plain English**: Invisible areas in the world that give every room its own acoustic personality—a cozy wood parlour sounds warm and snug, a stone cathedral rings with long echo, and an open meadow has almost no echo.
- **Aliases**: convolution reverb, acoustic spaces, room reverb, echo zones, early reflections, impulse response (IR)
- **Common Symptoms**: Every room sounds the exact same, like a dead recording booth; Walking from the outdoor street into the stone cave doesn't feel bigger or echoey; The echo cuts off abruptly the instant I step over the doorway threshold
- **Example Prompt**: Give each space its own room tone—cozy and warm indoors, airy outdoors, and echoing in stone spaces—with smooth doorway blending.
- **Owning Roles**: `audio_director`
- **Guidance**: Place overlapping acoustic trigger volumes (AudioReverbZone / Area3D reverb_bus / UE5 AudioVolume / Wwise Auxiliary Bus Rooms) with calibrated RT60 decay times (0.25–0.45 s wood parlour, 1.2–2.8 s stone hall, 0.05–0.15 s open exterior), early reflection pre-delay (10–35 ms), and high-frequency damping. Enforce smooth crossfade transition zones (0.8–1.5 m doorway blend or 300–600 ms wet-send interpolation) and route dry 48 kHz / 24-bit source assets into shared aux reverb buses (never bake room reverb into raw SFX/VO files).
- **Tradeoff**: Too much reverb washes out dialogue intelligibility; keep VO reverb send <= -18 dB to -12 dB in cozy/dialogue scenes.
- **Verification**: Listen across doorways; Walk in and out of the doorway while moving or talking: does the room feel physically different without muddying voices?

### Audio Buses / Mixers
- **Plain English**: Organized volume "buckets" (like Master, Music, SFX, Voice, Ambience, UI) that group similar sounds together so you can turn down music without touching voices, or add a single effect to all world sounds at once.
- **Aliases**: audio mixer, submix, bus routing, channel groups, volume categories, master bus
- **Common Symptoms**: There's no way to turn down the music without muting the footsteps and voices too; The settings volume sliders don't actually control the right sounds; Everything is fighting at the same loudness and turning into noisy mush
- **Example Prompt**: Sort every sound into clean mixer channels (Master, Music, Sound Effects, Voices, and Ambience) wired directly to your audio sliders so each category balances cleanly and never clips.
- **Owning Roles**: `audio_director`
- **Guidance**: Architect hierarchical bus tree adhering to ASWG-R001A / XAG 105–106: Master (true-peak limiter -1.0 dBTP, -24 LKFS desktop / -18 LKFS mobile target) ← {VO, UI, SFX (1P/Combat/World), Ambience, Music, ScreenReader/TTS}. Isolate VO, UI, and ScreenReader outside combat HDR/limiter ducking hierarchies. Map user 0–100% sliders logarithmically (20 * log10(linear) clamped to -80 dB at 0%, never linear amplitude scaling).
- **Tradeoff**: Too many deeply nested submixes complicate DSP routing; keep to 5–7 clear semantic buses (Master, Music, SFX, Voice, Ambience + optional UI).
- **Verification**: Try pulling each slider in Settings from 100% down to 0%—does every sound respond in the right bucket?

### Mix Snapshots
- **Plain English**: Saved "scenes" for your sound mixer—so opening the pause menu, entering a quiet makeup session, or stepping into combat smoothly shifts all volume sliders and filters together in half a second.
- **Aliases**: mixer snapshots, audio states, mix presets, scene mix profiles
- **Common Symptoms**: When I pause the game or open a menu, the loud street noise keeps blasting at full volume; Entering a dialogue scene should make the world gently step back so the conversation feels intimate; When I close the menu, the audio snaps back too harshly
- **Example Prompt**: Set up smooth audio moods for gameplay, menus, and close-up moments—now pausing or starting a conversation gently softens the background over half a second and restores cleanly when you return.
- **Owning Roles**: `audio_director`
- **Guidance**: Author named mixer snapshot states (Gameplay_Default, Pause_Menu, Dialogue_Focus, Station_Intimate, Low_Health_Stress, Cutscene_Mix) with smooth transition curves (250–600 ms exponential/S-curve blend). Bind snapshot transitions to deterministic game-state events (never frame polling) and verify snapshot reset on scene teardown, alt-tab focus loss, and cutscene skip so no muffled/paused snapshot ever gets stuck.
- **Tradeoff**: Stacked overlapping snapshots can fight if priority order isn't explicit; manage via a deterministic priority stack (matching UI modal activation stack).
- **Verification**: Open and close the pause menu quickly a few times to verify the volume always comes back smoothly.

### Sidechain Compression / Ducking
- **Plain English**: Automatically dipping the background music and noise slightly whenever someone speaks or an important alert plays, then smoothly bringing the music back up the moment they finish.
- **Aliases**: audio ducking, auto-ducking, sidechaining, voice ducking, priority ducking
- **Common Symptoms**: I can't hear what characters are saying over the music and sound effects; Big explosions or busy streets drown out dialogue and UI chimes; The music feels like it's 'pumping' weirdly in and out when someone talks
- **Example Prompt**: Duck background music and ambience automatically by a gentle few decibels whenever character dialogue plays, then swell them back smoothly afterward.
- **Owning Roles**: `audio_director`, `voice_director`
- **Guidance**: Route Voice bus (and critical alert bus) as sidechain key ducking Music (-5 to -8 dB) and Ambience (-3 to -6 dB) with tuned attack (30–60 ms), hold (150–300 ms), and smooth release (400–800 ms)—or use Wwise HDR Audio dynamic windowing for combat SFX while keeping VO & UI outside combat HDR. Pair gain ducking with subtle dynamic EQ notch (-3 dB bell around 1.5–3.5 kHz presence band on Music during speech) to preserve warmth without audible volume "pumping."
- **Tradeoff**: Aggressive ratios or short release times cause distracting breathing/pumping; test continuous speech + rapid skips.
- **Verification**: Listen during a voiced line over lively music—can you hear every word effortlessly without the music feeling jumpy?

### Low-Pass / High-Pass Filter (e.g., underwater or muffled stress audio)
- **Plain English**: Tone shapers that trim away sharp highs or deep rumbles: a Low-Pass Filter cuts bright high tones to make audio feel warm, muffled, underwater, or dazed; a High-Pass Filter cuts deep bass to make audio feel thin, tinny, distant, or like an old radio/walkie-talkie.
- **Aliases**: LPF, HPF, low-pass filter, high-pass filter, muffled audio, underwater filter
- **Common Symptoms**: Make the sound go muffled and dreamy when you dive underwater / take a heavy hit / pause the game; Make this speaker / intercom / radio voice sound tinny instead of booming; There's too much muddy bass rumble cluttering the small speakers
- **Example Prompt**: Add a smooth tone filter that rolls off sharp high frequencies to create that cozy, muffled underwater/focus feel (and trim muddy sub-bass on thin speakers so voices stay clean).
- **Owning Roles**: `audio_director`
- **Guidance**: Low-Pass Filter (LPF): Insert 12/24 dB/oct resonant LPF (cutoff 500–1200 Hz underwater/stunned, 1.5–3.0 kHz pause/occlusion, Q <= 0.707 Butterworth to avoid harsh resonant whistle) driven by smoothed RTPC/snapshot (150–400 ms ramp). High-Pass Filter (HPF): Insert 80–120 Hz cleanup HPF on non-bass SFX/VO to prevent mobile micro-speaker mud and DC rumble; use band-pass (HPF 300–400 Hz + LPF 3.2–3.8 kHz) for intercom/radio/megaphone diegetic coloration. Guard accessibility: never combine LPF with harsh 2–8 kHz tinnitus ring without a tinnitus/misophonia relief toggle (XAG 105).
- **Tradeoff**: Over-filtering dialogue below 1.5 kHz destroys consonant intelligibility; keep subtitles & VO readable.
- **Verification**: Trigger that state and let me know if it feels moody enough without making things hard to understand.

### Doppler Effect
- **Plain English**: The familiar pitch drop you hear as a fast car, arrow, or carriage races past you—higher pitched as it approaches, lower pitched as it speeds away.
- **Aliases**: Doppler shift, flyby pitch shift, whoosh pitch drop
- **Common Symptoms**: Cars / arrows / carriages flying past feel strangely robotic and flat; When I move the camera fast, the background music or ambience warbles out of tune!
- **Example Prompt**: Add subtle pass-by pitch shift on fast-moving objects so they whoosh naturally past your ears, while locking Doppler off on voices, music, and camera cuts so nothing ever warbles out of tune.
- **Owning Roles**: `audio_director`
- **Guidance**: Enable moderate Doppler (dopplerLevel 0.3–0.8, never > 1.0 default exaggeration) strictly on fast-moving physical emitters (speed > 8 m/s: vehicles, projectiles, wind gusts), updated smoothly in physics/fixed tick to prevent camera-teleport velocity spikes. Explicitly disable Doppler (0.0) on Music, VO, UI, ambient beds, and slow NPCs so camera cuts/teleports never produce nauseating pitch warbles.
- **Tradeoff**: Sudden teleport or instant camera cut creates huge Δv pitch spikes unless velocity is clamped/reset on teleports.
- **Verification**: Record a constant speed pass; Let a fast object pass right by you—does the speed feel believable?

### Panning
- **Plain English**: Placing a sound anywhere across the left-to-right stage between your ears—useful for subtle 2D UI clicks, side-scroller action, or keeping a busy soundstage wide and uncluttered.
- **Aliases**: stereo panning, left-right balance, pan law, stereo imaging, stereo width
- **Common Symptoms**: All the sound effects pile up dead-center and feel cramped; In our 2D screen, clicks on the left button should lean slightly left and right buttons slightly right; When played on a phone speaker, panned sounds suddenly drop in volume
- **Example Prompt**: Gently spread the sounds across the left-and-right soundstage so nothing feels crowded in the middle, while keeping voices centered and verifying it still sounds full on a single phone speaker.
- **Owning Roles**: `audio_director`
- **Guidance**: Apply -3 dB constant-power pan law (preventing center buildup or side energy dips). Keep 2D UI/side-scroller stereo pan subtle (±0.25 to ±0.45 max) so headphone listeners don't feel lopsided fatigue; anchor VO, bass (< 120 Hz), and primary player center actions near 0.0. Audit mono fold-down via voice_audio_pipeline.py analyze-wav (phase correlation r >= 0) so wide stereo pads don't phase-cancel on handheld/phone speakers.
- **Tradeoff**: Hard 100% L/R panning causes ear fatigue on headphones and accessibility failure for single-sided hearing loss unless mono downmix toggle (XAG 105) is wired.
- **Verification**: Listen on headphones and phone speakers—does the soundstage feel balanced?

### Misophonia High-Frequency Relief Cap
- **Plain English**: A gentle accessibility sound mode that rolls off piercing high-frequency clicks and notches out harsh close-mic textures while keeping dialogue, music, and gameplay feedback clear and pleasant.
- **Aliases**: misophonia relief cap, tactile audio harshness filter, accessible soft foley mode
- **Common Symptoms**: Close-up brushing, clicking, or eating sound effects feel sharp and irritating to sensitive listeners; Need a cozy sound accessibility toggle that softens crisp foley without muting the game
- **Example Prompt**: Add a Misophonia Relief audio toggle that caps tactile foley brightness at 2.1 kHz, notches harsh resonances by -14 dB, and gently limits pitch spikes.
- **Owning Roles**: `audio_director`, `ux_researcher`
- **Guidance**: Provide an opt-in Misophonia Relief DSP profile capping close-up tactile foley with a 2100 Hz LPF, -14 dB harsh-band notch, <= 1.04 pitch ceiling, and 0.86x gain trim while preserving dialogue intelligibility and overall ASWG loudness targets.
- **Tradeoff**: Softens crisp ASMR-like transient sparkle when toggled on while making tactile interactions comfortable for sound-sensitive players.
- **Verification**: Sweep tactile SFX stems with Misophonia Relief enabled and verify spectral roll-off above 2.1 kHz and zero clipping or dialogue attenuation.

### Spatial Music Switch Hysteresis
- **Plain English**: Adding a 4-meter buffer zone around music borders—plus canceling stale async track loads—so stepping near a doorway never causes background music to stutter or double-play.
- **Aliases**: spatial music switch hysteresis, zone music boundary deadband, async music lifetime token
- **Common Symptoms**: Walking near a shop doorway makes the indoor and outdoor background music flicker back and forth; Returning to a previous scene causes two music tracks to overlap or go silent
- **Example Prompt**: Add a 4-meter spatial hysteresis buffer and async request lifetime tokens to zone music triggers so doorway pacing never flickers or overlaps tracks.
- **Owning Roles**: `audio_director`, `game_programmer`
- **Guidance**: Enforce a >= 4 m spatial hysteresis deadband between enter/exit music zone radii, tag asynchronous track loads with monotonic owner/request lifetime tokens to discard stale completions, and invalidate cached zone handles cleanly on scene reload.
- **Tradeoff**: Delays zone theme transitions by a couple of steps at borders while eliminating doorway ping-pong and zombie overlapping streams.
- **Verification**: Oscillate a test walker across a zone doorway boundary and reload scenes repeatedly, verifying zero overlapping stems or rapid track thrashing.

## Assets & Implementation

### Foley
- **Plain English**: Everyday physical movement sounds tied to materials and touch—footsteps on wood vs gravel, fabric brushing when you turn, glass compacts clicking shut, or soft makeup brushes sweeping skin.
- **Aliases**: character foley, surface footsteps, cloth rustle, prop handling sounds, tactile contact audio
- **Common Symptoms**: Walking and touching objects feels ghostly and weightless, like nobody is really there; The footsteps sound the exact same on grass, cobblestone, and wooden floors; Opening the compact or brushing makeup needs tiny, satisfying real-world tactile sounds
- **Example Prompt**: Add real-world contact sounds matched to each surface and motion—different footsteps for wood vs stone, gentle brush/cloth movement, and crisp latches synced directly to the animations.
- **Owning Roles**: `audio_director`
- **Guidance**: Author dry 48 kHz / 24-bit mono material-tagged foley libraries (wood, stone, grass, carpet, glass, bristle_brush, powder_pan, cloth) synced to exact ms AnimNotify foot-plant/contact frames (gameplay_animator) and velocity/pressure scalars. Use split Transient + Body + Tail sub-layers with 4–6 round-robin variations, ±50–120 cents formant-safe pitch jitter, and 30–80 ms retrigger cooldowns. Add optional tactile haptic pairing (.ahap / DualSense).
- **Tradeoff**: Over-loud cloth/footstep foley causes misophonia fatigue; sit foley 10–16 dB below VO and expose a misophonia/repetitive-click reduction option where appropriate.
- **Verification**: Walk across two surfaces and interact with an object—do they feel physically grounded now?

### SFX (Sound Effects)
- **Plain English**: Designed non-voice, non-music sound cues that tell you an action happened—button clicks, reward chimes, magic bursts, door latches, or attack impacts.
- **Aliases**: sound effects, one-shots, UI SFX, gameplay SFX, impact cues, stingers
- **Common Symptoms**: Clicking buttons / earning coins / hitting things feels silent and dead; The sound doesn't match the punchy visual flash; Some effects are ear-piercingly loud while others are barely audible
- **Example Prompt**: Craft and balance the sound effects so every click, pickup, and impact lines up tight with what happens on screen without any harsh volume spikes.
- **Owning Roles**: `audio_director`
- **Guidance**: Design layered SFX aligned to visual anticipation → impact/hitstop → decay envelopes (48 kHz / 24-bit WAV masters; RAM-resident PCM/ADPCM < 200 KB for < 100 ms zero-latency UI/combat triggers; Vorbis/Opus stream for long tails). Normalize within ASWG-R001A (-24 LKFS desktop / -18 LKFS mobile program context; -2.0 dBTP pre-encode ceiling) and clear commercial provenance via voice_audio_pipeline.py check-model (blocking MMAudio, Suno, Udio) + asset_pipeline.py verify. Pair gameplay-critical SFX with visual/caption/radar equivalents (XAG 103/104).
- **Tradeoff**: Too many loud full-spectrum SFX simultaneously mask clarity; carve frequency lanes per priority tier.
- **Verification**: Try triggering the action rapidly and once slowly—does it feel crisp and satisfying?

### Ambience / Soundscape
- **Plain English**: The living background texture of a place—gentle wind, distant harbor gulls, soft parlor clock ticking, or cozy café murmur—that makes a scene feel inhabited even when nothing dramatic is happening.
- **Aliases**: ambience beds, ambient loops, environmental bed, room tone, world soundscape
- **Common Symptoms**: Whenever nobody is moving, the world feels eerily dead and silent; I can hear the exact moment the background wind loop restarts every 10 seconds; The background noise is too busy and tiring to listen to while reading
- **Example Prompt**: Layer a gentle background bed with scattered distant environmental details so the scene feels alive and seamless—even if you stand still for two minutes, you won't hear a loop restart.
- **Owning Roles**: `audio_director`
- **Guidance**: Build multi-layer asynchronous soundscapes: one seamless crossfaded wide base bed (1st-order Ambisonics or phase-coherent stereo loop 30–90 s, zero-crossing audited, streamed Opus/Vorbis) + randomized sparse 3D point-source detail emitters (distant bird calls, creaking timbers, canal water laps on staggered 6–25 s intervals) so no loop seam or rhythm pattern ever repeats. Anchor ambience 16–22 dB below VO (-40 to -34 LKFS local bed level), crossfade across day/night/weather states, and enforce Send to Virtual -> Play from elapsed time when muted/culled.
- **Tradeoff**: Dense ambience crowds dialogue and drains streaming I/O; keep active ambient streams <= 3–4 simultaneously.
- **Verification**: Listen for seams over multiple loops; Stand quietly in the scene for 30 seconds: does it feel atmospheric without getting distracting?

### Diegetic vs. Non-Diegetic Audio
- **Plain English**: Diegetic audio exists inside the game world so characters could hear it too (a shop gramophone, knocking on the door, rain on glass); Non-Diegetic audio is heard only by the player (background soundtrack, narrator voice, menu clicks).
- **Aliases**: in-world vs out-of-world audio, diegetic sound, non-diegetic score
- **Common Symptoms**: I want the music in the café to actually come from the little record player on the counter, not float in the air; The UI confirmation chime shouldn't echo inside the cave like a monster roar!; How do I make the soundtrack seamlessly turn into a street musician playing nearby?
- **Example Prompt**: Separate in-world sounds (which echo in the room and fade as you walk away) from player-only interface and soundtrack sounds (which stay crisp and clean no matter where you stand).
- **Owning Roles**: `audio_director`
- **Guidance**: Split routing strictly by world-reality boundary: Diegetic: Route through 3D spatializer, Distance Attenuation, Occlusion, and Reverb Zones on world SFX/Ambience/DiegeticMusic buses. Non-Diegetic: Route 2D stereo direct to Music/UI/NarratorVO buses bypassing world reverb/occlusion/Doppler. Support trans-diegetic transitions (e.g., crossfading a 3D world-spatialized gramophone track into full-width 2D score on scene zoom) via phase-locked synchronized playback.
- **Tradeoff**: Making critical gameplay warnings purely diegetic can let walls muffle vital alerts; keep accessibility captions/radar and fail-safe cues unambiguous.
- **Verification**: Walk around the room and open a menu—does the world stay grounded while menus stay clear?

### Adaptive / Dynamic Music
- **Plain English**: Background music that responds smoothly to what you're doing—swelling in energy during a tense rush, calming down during peaceful crafting, or shifting mood as twilight falls—always landing on the beat instead of chopping off awkwardly.
- **Aliases**: adaptive music, dynamic music, interactive soundtrack, reactive score
- **Common Symptoms**: The music feels disconnected from what's happening on screen; When combat starts or I enter the shop, the soundtrack cuts off abruptly and starts a totally different song mid-beat; I want the music to naturally build excitement as I get closer to finishing
- **Example Prompt**: Wire the soundtrack to react smoothly to the moment—building or softening on the musical beat instead of abruptly cutting between songs.
- **Owning Roles**: `audio_director`
- **Guidance**: Architect interactive score combining Vertical Remixing (#18) for continuous intensity shifts + Horizontal Re-sequencing (#17) for state/zone changes + beat-quantized Stingers for rewards/discoveries. Enforce exact integer-bar BPM loop math (duration_ms == bars * beats_per_bar * 60000 / BPM, audited via voice_audio_pipeline.py audit-loop <stem.wav> --bpm <BPM>), smooth state hysteresis (>= 2–4 s cooldown against rapid state flapping), and commercial-safe generation (ACE-Step 1.5 MIT / ElevenLabs Music / original DAW—hard-blocking Suno and Udio).
- **Tradeoff**: Bar-quantized transitions add up to 0.5–2 s musical latency; bridge instant gameplay beats with beat-compatible stingers.
- **Verification**: Record rapid intensity changes; Move between calm exploration and an active moment (or trigger a milestone): do the music shifts feel natural and seamless?

### Horizontal Re-sequencing
- **Plain English**: Arranging music like LEGO blocks along a timeline (Intro → Explore A → Bridge → Climax B → Outro) so when gameplay changes, the soundtrack waits for the next beat or bar, plays a short musical bridge, and glides cleanly into the new section.
- **Aliases**: horizontal branching, bar-quantized transitions, musical transition matrix, interactive segments, pre-entry / post-exit
- **Common Symptoms**: The town theme clashes with the evening theme instead of transitioning smoothly into a new melody; I want the boss music to jump into a dramatic Phase 2 melody right on the beat, with a little drum fill in between
- **Example Prompt**: Split the soundtrack into beat-matched musical sections with smooth musical bridges so switching scenes or phases always lands right on the rhythm with zero harsh cuts.
- **Owning Roles**: `audio_director`
- **Guidance**: Define BPM/time-signature-locked music segments with explicit entry/exit cue points, pre-entry pickup bars, post-exit reverb tails (allowing natural decay over the incoming segment instead of hard clipping), and beat/bar transition quantization rules (AudioStreamInteractive in Godot 4.7, Wwise Interactive Music Hierarchy, FMOD Transition Regions, Unity AudioSettings.dspTime sample-accurate scheduler). Verify every segment boundary via voice_audio_pipeline.py audit-loop <segment.wav> --bpm <BPM>.
- **Tradeoff**: Requires disciplined shared tempo/key modulation bridges; mismatched keys without a transition bridge sound jarring.
- **Verification**: Trigger the scene/state change mid-song—does it glide naturally into the new theme?

### Vertical Remixing (Stems)
- **Plain English**: Playing matching layers of the same song together in perfect lockstep (e.g., Soft Piano + Warm Strings + Light Percussion + Lead Melody) and gently fading individual instruments in or out as the mood warms up or calms down.
- **Aliases**: vertical layering, music stems, layered soundtrack, interactive stems, intensity layers
- **Common Symptoms**: When I open the makeup chair / crafting bench, keep the same melody playing but strip out the drums so it feels cozy and focused; Add more instruments as the timer gets low or my combo climbs; When layers fade in, the drums sound slightly off-beat from the melody!
- **Example Prompt**: Break the music into synced instrument layers that stay locked on the exact same beat—so instruments gently bloom in when things get lively and strip back to a warm acoustic core when you're focusing.
- **Owning Roles**: `audio_director`
- **Guidance**: Author or stem-separate (BS-RoFormer / HTDemucs MIT on original/commercial tracks) sample-length-identical, phase-locked stems (Stem_Base, Stem_Harmony, Stem_Rhythm, Stem_Lead) launched on the exact same DSP sample clock (AudioStreamSynchronized in Godot 4.7, AudioSource.PlayScheduled(dspTime) in Unity 6, UE5 MetaSounds synced Wave Players, Wwise/FMOD synced tracks). Drive stem gains via smoothed RTPCs (1.5–3.0 s equal-power fade) and keep silent stems running virtually/muted in sync so faded-in layers never drift out of phase. Audit exact identical sample counts and -2.0 dBTP summed headroom.
- **Tradeoff**: Streaming 4+ simultaneous stems increases memory/IO; cap concurrent stems to 3–4 on mobile (Opus/Vorbis) and verify summed peak <= -1.0 dBTP.
- **Verification**: Record rapid intensity changes; Switch modes and listen closely: do the instruments fade smoothly without ever slipping off-beat?

### Pitch & Volume Randomization
- **Plain English**: Automatically tweaking the pitch and loudness by a tiny amount—and cycling through multiple slightly different takes—every time a frequent sound plays, so footsteps, brush strokes, or button clicks never sound like a robotic woodpecker.
- **Aliases**: randomized variation, pitch variation, volume jitter, round-robin containers, anti-machine-gunning, formant-safe pitch shift
- **Common Symptoms**: The footsteps / attacks / clicks sound super repetitive and annoying, like a machine gun; Every brush dab sounds identically cloned; Random pitch made the footsteps sound weirdly like a chipmunk or giant monster!
- **Example Prompt**: Set up multiple subtle takes with tiny pitch and loudness variations—plus a no-repeat rule—so rapid footsteps, taps, and strokes always feel organic instead of robotic.
- **Owning Roles**: `audio_director`
- **Guidance**: Never ship a single-take repeated SFX: pair 4–6 non-repeating shuffle/round-robin takes (or split Transient + Body + Tail containers) with narrow micro-randomization: ±50–120 cents (±3% to ±7% pitch ratio), ±1.0–1.5 dB volume jitter, and 30–80 ms minimum retrigger cooldown. Implement via Unity 6 AudioRandomContainer, Godot 4.7 AudioStreamRandomizer (scripts/voice_audio_pipeline.py generate-godot-tres), UE5 MetaSounds Random Get (No Repeats), or Wwise Random Container (Avoid Repeating Last N).
- **Tradeoff**: Pitch bounds wider than ±150 cents warp physical object scale ("chipmunk/monster" artifact); never randomize pitched musical chimes unless quantized to scale intervals.
- **Verification**: Log consecutive repeats; Trigger the sound 10 times in a row: does every press feel natural and fresh?

### Voice Limiting / Stealing
- **Plain English**: Setting a smart headcount limit on how many sounds can play at once, with VIP rules so important voices and alerts never get cut off just because twenty fireworks or footsteps are firing in the background.
- **Aliases**: sound priority, polyphony cap, voice management, virtual voices, max instances, channel stealing
- **Common Symptoms**: When lots of things happen at once, character voices or important cues suddenly vanish or cut out!; Audio starts crackling, popping, or lagging the frame rate in crowded scenes; Stacking 30 identical coins or impacts sounds distorted and ear-splitting
- **Example Prompt**: Put smart crowd-control rules on simultaneous sounds so busy moments stay clean, crackle-free, and never drop voices or important alerts.
- **Owning Roles**: `audio_director`
- **Guidance**: Enforce global real-voice ceiling (32–64 desktop, 16–24 mobile) + per-event concurrency cap (maxInstances 2–4 for footsteps/impacts/coins) + explicit priority table (VO: 100 > Critical Alerts/UI: 90 > 1P Player: 75 > Music: 70 > 3P/NPC: 45 > Ambience: 30). Configure steal behavior: Steal Quietest / Oldest with 15–30 ms de-click fade-out on stolen voices; set below-threshold one-shots to Kill and looping ambience/music stems to Send to Virtual -> Play from elapsed time.
- **Tradeoff**: Too-tight voice caps drop background atmosphere; verify under a 20-emitter spam stress test that critical VO/UI cues remain 100% audible with zero crackle.
- **Verification**: Saturate voices and verify cue playback; Try triggering a flurry of actions while a character is speaking—does the voice stay completely uninterrupted with zero popping?

### Audio Middleware (FMOD, Wwise)
- **Plain English**: Specialized sound-design studios (like Wwise or FMOD) that plug into a game engine to handle complex adaptive music, mixing, and 3D room acoustics—compared against built-in free engine mixers when a project wants zero licensing fees or simpler builds.
- **Aliases**: Wwise, FMOD Studio, MetaSounds, native audio engine, soundbank pipeline, WAAPI
- **Common Symptoms**: Do we need Wwise or FMOD for our game's audio, or is the engine's built-in audio enough?; Sound designers want to tweak mixes and music transitions without waiting on programmers to change code; We want zero extra licensing fees or SDK bloat on mobile/console
- **Example Prompt**: Check whether we need a separate paid audio tool (like Wwise or FMOD) or if the engine's built-in $0 mixer covers everything we need cleanly.
- **Owning Roles**: `audio_director`, `game_programmer`
- **Guidance**: Evaluate scope vs license cost & platform budget before adopting middleware (escalate any commercial middleware license fee to game_director + policy_analyst + project owner): Native Engine Audio ($0, zero extra SDK/binary size): Unity 6 AudioMixer + AudioRandomContainer, Godot 4.7 AudioBusLayout + AudioStreamInteractive/Synchronized/Randomizer, UE5 MetaSounds + Audio Modulation, Web Audio AudioWorklet. Ideal for $0-budget indie/mobile/cozy/stylized titles. Middleware (Wwise / FMOD Studio): Justified for AAA/AA dynamic combat mixes needing HDR Audio, Rooms & Portals geometric diffraction, Wwise Motion haptics, live profiling, and WAAPI batch automation (voice_audio_pipeline.py generate-wwise-waapi). Verify indie revenue caps & commercial royalty/seat licenses with policy_analyst.
- **Tradeoff**: Middleware accelerates complex interactive mixing but adds commercial license obligations, platform SDK maintenance, and binary footprint (~5–15 MB).
- **Verification**: Here's the trade-off in plain terms—let me know if you want to keep it simple and license-free or review a middleware budget.

### Adult-Safe Acoustic Youth Correlates
- **Plain English**: Describing bright, nimble adult voices using real singing and acoustics terms—like compact vocal resonance, crisp consonants, and lively cadence—instead of risky age labels, keeping casting accurate and filter-safe.
- **Aliases**: acoustic youth correlates, adult safe vocal tract spec, moderation safe bright timbre
- **Common Symptoms**: Synthetic young-adult character voices keep sounding middle-aged or sluggish; Voice prompts keep getting falsely blocked by overly strict safety filters
- **Example Prompt**: Cast bright young-adult character voices using acoustic vocal-tract and brightness correlates while strictly separating voice identity from per-line delivery captions.
- **Owning Roles**: `voice_director`, `audio_director`
- **Guidance**: Specify bright adult timbres via physical acoustic correlates (compact vocal tract, forward mask resonance, clean modal closure, 4–11 kHz energy >= 3–4%) with zero banned age tokens, keeping identity prompts separate from delivery cues and validating median YIN F0 bands.
- **Tradeoff**: Requires disciplined acoustic prompting instead of casual age adjectives while delivering 100% moderation-safe pass rates and consistent timbre.
- **Verification**: Run automated prompt-policy regex and YIN F0 / spectral air-warmth analysis across all audition takes and assert 0 moderation blocks.

### Word-Anchored Picture-Cut Cue
- **Plain English**: Timing dialogue edits to real word boundaries around camera cuts—letting a line naturally bridge a cut or leave a brief silent reaction beat—instead of forcing every line into a rigid robotic stopwatch box.
- **Aliases**: word anchored picture cut cue, carry across cut dialogue timing, hold reaction tail cue
- **Common Symptoms**: Dialogue lines get flagged as too long or too short for cutscene camera shots even when they sound natural; Camera cuts interrupt characters right in the middle of an awkward word
- **Example Prompt**: Anchor cutscene dialogue timing to natural word boundaries using carry-across-cut and hold-reaction-tail cues instead of forcing artificial robotic speedups.
- **Owning Roles**: `voice_director`, `cinematics_trailer_director`
- **Guidance**: Classify shot-to-line timing into land_on_cut, carry_across_cut (advancing past weak function words when > 1.1x budget_ms), and hold_reaction_tail (< 0.9x budget_ms) anchored to measured word timestamps so dub and cutscene pacing stay natural without false sync holds.
- **Tradeoff**: Requires word-level timing metadata while preventing hundreds of false strict-sync failures and unnatural time-stretched line reads.
- **Verification**: Audit cutscene cue tables and confirm every cut boundary lands on a strong word break or approved reaction tail with zero mid-syllable clips.

## Studio Core (Audio)

### Audio LOD
- **Plain English**: Simplify distant emitters
- **Aliases**: audio level of detail
- **Common Symptoms**: distant sounds expensive
- **Example Prompt**: Address Audio LOD so the player sees clean results verified by: Sweep listener distance and voice cost.
- **Owning Roles**: `audio_director`
- **Guidance**: Simplify distant emitters
- **Tradeoff**: audible transitions
- **Verification**: Sweep listener distance and voice cost
