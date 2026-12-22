# Group 10: Multiplayer, Netcode & Backend

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **47**.

## Networking Models

### Client-Server Architecture
- **Plain English**: Every player's game talks to one central referee computer (the server) instead of everyone shouting directly at each other—keeping rules consistent, fair, and organized.
- **Aliases**: client-server, central server model, hub-and-spoke networking
- **Common Symptoms**: How should players connect to each other?; everyone sees different things happening in the match; one player with bad internet slows down the whole lobby
- **Example Prompt**: Set up a central-referee architecture where every player sends their button presses to one central host that decides what happens and broadcasts the official result back—keeping matches fair and preventing one slow connection from stalling everyone else.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Lock topology in PRODUCTION.md (Client-Server over Dedicated Server or Listen Server behind relays). Separate client presentation/prediction from server world-state authority; define explicit client-to-server input envelopes (C2S) vs server-to-client state snapshots (S2C), bounded downlink kbps (20–64 KB/s), and zero peer-to-peer IP exposure.
- **Tradeoff**: Provides clean authoritative anti-cheat and single source of truth, at the cost of server hosting infrastructure and round-trip latency.
- **Verification**: Inject tampered client movement and inventory packets in a local server test and verify the authoritative server rejects invalid mutations.

### Peer-to-Peer (P2P)
- **Plain English**: Players' devices connect directly to each other with no rented central server—great for keeping server bills at $0 for small 2–4 player friend games, as long as traffic goes through a privacy relay so nobody's home internet address is exposed.
- **Aliases**: p2p, mesh networking, direct peer multiplayer
- **Common Symptoms**: I want 2-player co-op with friends without paying monthly server bills; I'm worried about players getting DDoS'd or seeing each other's IP addresses; host migration breaks our small friend game
- **Example Prompt**: For small friend-only sessions without ongoing server rental costs, wire direct peer sessions routed safely through a privacy relay so nobody's home IP address is ever exposed.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Permit P2P ONLY for small-count (2–4P) co-op or 1v1 fighting/arena titles paired with GGPO Rollback or Lockstep AND mandatory IP-hiding relay transport (Steam Datagram Relay / EOS Relay / TURN — never expose raw peer IPs per studio/SECURITY.md). Reject P2P for competitive economies, large lobbies (> 8P), or persistent worlds.
- **Tradeoff**: Zero dedicated server bill for 2-4P co-op/fighters, but exposes IPs without relay transport and struggles with cheating or >4 players.
- **Verification**: Verify peer sync determinism and relay routing in a two-client session, confirming NAT traversal succeeds without exposing raw residential IPs.

### Listen Server
- **Plain English**: One player's own PC or console acts as both their game and the referee for their friends—cheap and easy for "Host a Game / Invite Friends" co-op, though if the host quits, the room closes unless host handoff is built.
- **Aliases**: player-hosted server, host-and-join, co-op host
- **Common Symptoms**: Let one friend host a co-op world that others join; the host has zero lag while friends feel delayed; when the host disconnects, everyone gets kicked out
- **Example Prompt**: Build a 'Host & Invite Friends' mode where the host's device runs the match for the group through a safe relay—zero server rental cost—with clean save protection if the host leaves.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Run the authoritative simulation server inside the hosting player's process while routing remote peers through Steam Datagram Relay / EOS Relay. Clearly document host-advantage latency (0 ms host vs WAN peers), graceful disconnect save-flush, and whether host-migration is scoped in PRODUCTION.md.
- **Tradeoff**: Eliminates dedicated hosting spend for co-op sessions, introducing host-advantage latency and session migration pain when the host quits.
- **Verification**: Play a two-client co-op match and trigger host disconnect to verify latency fairness on non-host clients and clean session migration or safe teardown.

### Dedicated Server
- **Plain English**: A neutral, headless game computer running in a data center with no screen or human player on it—giving every player fair ping, strong cheat protection, and matches that stay alive even if anyone disconnects.
- **Aliases**: headless game server, cloud game server, match server
- **Common Symptoms**: Matches shouldn't end just because one player quits; nobody should get unfair 'host advantage; we need a serious competitive or always-online server
- **Example Prompt**: Create a neutral, screenless server build that runs in the cloud with no player advantage, stays alive when players drop out, and shuts down cleanly between updates.
- **Owning Roles**: `netcode_backend_engineer`, `release_engineer`
- **Guidance**: Build a stripped headless server binary (-batchmode -nographics Unity / Godot Dedicated Export / UE5 Server Target / Nakama/Rust/Go service) containerized for Agones / Edgegap / Fly.io with health checks, graceful drain on rolling updates, and release_engineer unit-cost cloud budget approval (OWNER_ESCALATION_TRIGGERS when cloud spend is introduced).
- **Tradeoff**: Delivers fair latency, persistent availability, and strong anti-cheat, at ongoing cloud compute cost per CCU-hour.
- **Verification**: Run a headless dedicated server under simulated multi-client load and confirm consistent tick rate, authoritative hit validation, and clean idle shutdown.

### Authoritative Server
- **Plain English**: The server is the final judge of everything that matters—your position, hits, health, coins, and unlocked items—so even if someone hacks their own device to say "give me 999,999 gold," the server politely ignores the lie.
- **Aliases**: server authority, server-authoritative, single source of truth
- **Common Symptoms**: Players are hacking their coins/items/damage; two players disagree on who picked up the item first; offline edits let people cheat the shop or leaderboard
- **Example Prompt**: Move all important decisions—coins, rewards, purchases, and combat outcomes—onto the server so players' devices only send requests and can't fake balances or outcomes.
- **Owning Roles**: `netcode_backend_engineer`, `security_engineer`
- **Guidance**: Treat 100% of client packets and local saves as untrusted hints (studio/SECURITY.md). Execute hit validation, movement velocity envelopes, cooldowns, RNG/gacha rolls, currency debits, and entitlement grants exclusively on the server (or PostgreSQL UUIDv7 double-entry ledger via account_engineer), enforcing CHECK (balance >= 0) and idempotency keys. Trigger security_engineer audit automatically.
- **Tradeoff**: round trip delay
- **Verification**: Compare competing updates; Trigger security_engineer audit automatically.

### Tick Rate
- **Plain English**: How many times per second the server updates the world and checks who moved or hit what—like 20–30 times/sec for relaxed co-op or 60–120 times/sec for razor-sharp competitive action, balancing crispness against server cost.
- **Aliases**: simulation rate, server hz, network tick rate, update cadence
- **Common Symptoms**: Online hits feel sluggish or imprecise compared to offline; fast dodges don't register in time online; our server CPU bills are way too high for a cozy/casual game
- **Example Prompt**: Tune the server's update speed to match the pace of your game—fast enough that dodges and interactions feel crisp, without burning unnecessary server CPU.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Lock server tick rate to genre in PRODUCTION.md: 10–20 Hz casual/MMO/social, 30 Hz co-op/action, 60–120 Hz competitive shooter/fighting. Decouple network send rate (snapshot Hz) from physics tick rate where appropriate, and measure missed/overrun server ticks under max-player soak loads.
- **Tradeoff**: server load
- **Verification**: Measure missed ticks under load; Decouple network send rate (snapshot Hz) from physics tick rate where appropriate, and measure missed/overrun server ticks under max-player soak loads.

### Snapshot Interpolation
- **Plain English**: Holding other players' positions in a tiny fraction-of-a-second cushion and smoothly gliding them between updates—so friends walk and turn fluidly instead of hopping like a choppy slideshow.
- **Aliases**: entity interpolation, network interpolation, snapshot buffer
- **Common Symptoms**: Other players look choppy/teleporting even when my own movement is smooth; friends jitter across the screen on Wi-Fi; remote characters snap from spot to spot
- **Example Prompt**: Buffer recent server snapshots and smoothly interpolate remote player transforms slightly behind live time so other players glide fluidly over bumpy Wi-Fi.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Buffer remote entity snapshots by ~2 × snapshot_interval (33–100 ms adaptive to jitter) and render remote transforms by interpolating between (snapshot_prev, snapshot_next) at renderTime = serverTime - interpDelay. Clamp sudden snaps with visual error smoothing and validate under 150 ms RTT + 3% loss + 25 ms jitter.
- **Tradeoff**: added display latency
- **Verification**: Replay uneven network arrival intervals (jitter + 5% loss) and verify remote players glide smoothly without popping or teleport jumps.

### State Synchronization
- **Plain English**: Making sure every player's screen agrees on the current state of the world—which doors are open, who is wearing what outfit, and how much health the boss has—even if someone joins halfway through or briefly loses Wi-Fi.
- **Aliases**: state sync, snapshot sync, world state sync, late-join sync
- **Common Symptoms**: A friend joined late and saw closed doors that were already open for me; after reconnecting, the boss health bar or outfits were wrong; players see different weather or furniture
- **Example Prompt**: Instead of relying on one-time messages that late joiners could miss, switch world state—doors, outfits, health, and props—to sync from the server's official snapshot so anyone joining late or reconnecting sees the exact right world.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Sync authoritative world state via versioned state snapshots rather than relying solely on fire-and-forget one-shot RPCs (which late-joiners and reconnectors miss!). Support full baseline snapshot sync on join/reconnect followed by incremental delta snapshots, with state version numbers and checksum validation.
- **Tradeoff**: Recovers cleanly from packet loss via authoritative snapshots, consuming more bandwidth than deterministic lockstep for huge unit counts.
- **Verification**: Connect a late-joining client and force a mid-match reconnect; assert the reconnected client matches authoritative server world state 100%.

### Lockstep (Deterministic)
- **Plain English**: Every computer runs the exact same simulation side-by-side and only sends tiny button-press lists—so huge strategy games with thousands of units barely use any internet data, though everyone has to wait a beat if one player's internet hiccups.
- **Aliases**: deterministic lockstep, input lockstep, turn-based lockstep
- **Common Symptoms**: We have 2,000 RTS units and syncing all their positions destroys internet bandwidth; multiplayer strategy matches constantly go out of sync; one laggy player pauses the entire match
- **Example Prompt**: Run identical fixed-point deterministic simulation ticks across peers, exchanging compact input commands with per-tick state hashes to catch any desync immediately.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Select Lockstep ONLY for RTS/large-unit-count strategy where bandwidth prohibits state snapshots. Mandate bit-exact cross-platform determinism (fixed-point math Q16.16/Q32.32, isolated seeded PCG/Xoshiro PRNG, canonical entity-ID iteration order), fixed command-turn latency (2–6 turns), and per-turn state checksums (XXH3/CRC32C) verified via scripts/engine_qa_pipeline.py verify-replay.
- **Tradeoff**: restricted parallelism
- **Verification**: Compare per-tick state hashes across two peers running identical seeded fixed-point inputs over 10,000 ticks and assert zero divergence.

### Rollback Netcode (GGPO)
- **Plain English**: Letting your button presses happen instantly with zero sluggish delay by guessing your opponent keeps doing what they were doing—and if their real button press arrives a split second late, invisibly rewinding and fast-forwarding the simulation in a millisecond to make it right.
- **Aliases**: rollback netcode, ggpo, rollback networking, speculative input prediction
- **Common Symptoms**: Online fighting/action controls feel underwater/delayed compared to offline; playing someone across the country feels unresponsive; inputs get eaten during fast combos online
- **Example Prompt**: Upgrade the online feel so your own controls react instantly just like offline play.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Select GGPO Rollback for 2–4P fighting/arena/tight action co-op: fixed-point or strict-deterministic sim, 0–3 frame configurable local input delay, zero-alloc state ring buffer (>= 8–16 frames), redundant compressed input packets over UDP/relay, fast-forward resimulation on remote mismatch, cosmetic audio/VFX de-duplication across rollbacks, and rolling checksum desync dumps audited via engine_qa_pipeline.py audit-netcode & verify-replay.
- **Tradeoff**: CPU spikes
- **Verification**: Compare corrected state hashes; Behind the scenes, the game predicts your friend's moves and seamlessly corrects tiny split-second mismatches without adding input lag.

### Client-Side Prediction
- **Plain English**: Moving your own character immediately on your screen the instant you press Forward—without waiting for the round-trip message to the server and back—so walking and jumping feel snappy even on 120 ms internet.
- **Aliases**: client prediction, local prediction, instant local movement
- **Common Symptoms**: Pressing move or jump online waits a half-second before my character reacts; controls feel heavy and laggy in multiplayer; walking feels great offline but awful online
- **Example Prompt**: Predict local player movement immediately on button press and reconcile smoothly against authoritative server confirmations so online controls feel as crisp as single-player.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Run the identical deterministic movement step locally on input, stamp each command with a monotonic input_seq, store unacknowledged inputs in a circular pending buffer, and transmit to the authoritative server. Gate responsiveness via scripts/engine_qa_pipeline.py audit-netcode (input_to_ack_ms <= 50 ms baseline / smooth convergence at 150 ms RTT + 3% loss).
- **Tradeoff**: correction snaps
- **Verification**: Replay latency spikes and compare local and authoritative positions; Gate responsiveness via scripts/engine_qa_pipeline.py audit-netcode (input_to_ack_ms <= 50 ms baseline / smooth convergence at 150 ms RTT + 3% loss).

### Server Reconciliation
- **Plain English**: When the server's official answer arrives and differs slightly from what your screen predicted, gently re-checking your recent button presses from the server's exact spot and smoothly blending small fixes so you don't violently snap backward (rubber-band).
- **Aliases**: reconciliation, server correction, prediction correction, rubber-band smoothing
- **Common Symptoms**: My character keeps snapping/teleporting backward (rubber-banding) when I walk around corners; bumping into another player online violently jerks my screen; prediction constantly fights the server
- **Example Prompt**: Connect the server's official checks cleanly to your instant local movement and add gentle visual blending for tiny mismatches—so bumping corners or brief Wi-Fi dips shouldn't jerk you backward.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: On receiving server state acking last_processed_input_seq, discard older pending inputs, compare authoritative vs predicted state at that tick, and on divergence > epsilon (> 1–2 cm), rewind logical state to server truth, replay remaining unacked inputs deterministically, and visually smooth small error offsets (< 0.5 m) over 60–120 ms (hard-snap only on large teleports).
- **Tradeoff**: replay cost
- **Verification**: Inject a deliberate client-server position mismatch and confirm smooth error correction converges back to authoritative state within 150 ms.

### Lag Compensation (Hitbox Rewind)
- **Plain English**: When you aim right at someone and click, the server briefly checks where they were on your screen a split second ago so shots feel fair—while capping how far back it looks so laggy players can't shoot you after you're safely behind a wall.
- **Aliases**: lag compensation, hitbox rewind, server rewind, sv_maxunlag
- **Common Symptoms**: My cursor was right on the enemy when I fired and it completely missed!; I got shot after I already ran safely behind cover!; I have to aim way ahead of moving players online
- **Example Prompt**: Calibrate online hit detection so shots aimed right on target land reliably, while adding a strict fairness cap so high-ping players can't hit you once you've already ducked behind cover.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Maintain a per-entity bounded circular hitbox/pose history buffer on the server (~250 ms storage) and rewind targets to (command_tick - client_interp_delay) strictly capped at sv_maxunlag <= 150–200 ms (protecting low-ping defenders behind cover). Verify asymmetric peer tests (15 ms vs 200 ms RTT) via scripts/engine_qa_pipeline.py audit-netcode.
- **Tradeoff**: history memory
- **Verification**: Compare outcomes under asymmetric latency; Verify asymmetric peer tests (15 ms vs 200 ms RTT) via scripts/engine_qa_pipeline.py audit-netcode.

### Dead Reckoning / Extrapolation
- **Plain English**: When a friend's Wi-Fi hiccups for a split second and their next update is late, gently letting them coast along their current direction for a tiny moment instead of freezing them into a statue—then stopping safely before they ghost through a wall.
- **Aliases**: dead reckoning, extrapolation, short-window coasting
- **Common Symptoms**: Other players freeze like statues during brief Wi-Fi drops; when someone lags, their character flies straight through walls into outer space; cars/characters overshoot corners wildly on bad connections
- **Example Prompt**: Extrapolate remote entities smoothly during brief packet drops using velocity clamping and wall checks so characters never freeze mid-stride or fly through walls.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Allow bounded short-horizon velocity extrapolation (<= 100–250 ms max) ONLY when the interpolation buffer runs dry; clamp against local world collision geometry, damp velocity smoothly to zero past the cap (preventing wall-clipping / runaway overshoot), and blend cleanly back once fresh packets resume.
- **Tradeoff**: overshoot
- **Verification**: Drop 200 ms of packets mid-turn and verify remote entities coast smoothly, respect wall collisions, and blend back cleanly on next packet.

## Transport & Optimization

### UDP vs. TCP
- **Plain English**: Choosing between fast "postcards" (UDP — if one movement postcard gets lost, throw it away and use the newer one arriving right behind it) versus strict "certified mail" (TCP — freezes the entire mail line waiting for one lost letter, great for shops/saves/chat, terrible for fast movement).
- **Aliases**: udp, tcp, head-of-line blocking, transport protocol
- **Common Symptoms**: When one tiny packet drops, the whole game freezes for 2 seconds then fast-forwards in a giant burst; movement stalls on Wi-Fi even though chat works fine; which connection type should we use for gameplay vs accounts?
- **Example Prompt**: Route real-time gameplay movement and combat over low-latency UDP while keeping login, cloud saves, and store transactions on reliable ordered channels.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Mandate UDP (via RUDP/SDR/ENet/WebRTC DataChannel/WebTransport) for real-time action/movement snapshots so dropped packets never cause TCP head-of-line blocking stalls. Reserve TCP / HTTPS (TLS 1.3) strictly for account auth, shop receipts, cloud saves, turn-based moves, lobbies, and telemetry batches.
- **Tradeoff**: UDP avoids TCP head-of-line stalling for real-time action updates, requiring application-level sequencing or reliability where needed.
- **Verification**: Inject 3% packet loss on real-time movement versus account/save traffic and verify gameplay avoids head-of-line stalls while critical writes stay reliable.

### Reliable UDP (RUDP)
- **Plain English**: The best of both worlds on one fast connection—sending rapid movement updates on the "skip old ones" lane while sending critical events (like opening a chest, dealing a finishing blow, or chat) on a guaranteed-arrival lane without blocking each other.
- **Aliases**: rudp, reliable channels, unreliable sequenced, GameNetworkingSockets, ENet, QUIC
- **Common Symptoms**: Important events like pickups, deaths, or chat messages randomly vanish on bad Wi-Fi; guaranteed messages are making character movement hitch; we need fast movement AND guaranteed item pickups
- **Example Prompt**: Split network messages into two lanes on the same fast connection: fluid movement never waits on lost packets, while important events like rewards and interactions are guaranteed to arrive.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Use proven RUDP middleware (GameNetworkingSockets, ENet, Unity Transport / Iris / QUIC) with split channels: Channel 0 = unreliable-sequenced snapshots/inputs; Channel 1 = reliable-ordered critical state transitions/chat/RPCs; authenticated with per-session AEAD (ChaCha20-Poly1305 / AES-256-GCM) and 64-bit replay bitmasks.
- **Tradeoff**: Combines ordered reliable RPCs with low-latency unreliable state channels over one socket, adding modest protocol-layer complexity.
- **Verification**: Test mixed reliable RPCs and unreliable position snapshots over a 5% lossy link, verifying ordered delivery of RPCs without stalling movement updates.

### WebSockets
- **Plain English**: Keeping an always-open two-way phone line between a player's game (or browser) and the backend server so notifications, chat, friend invites, live banners, and turn-based moves arrive immediately without constantly asking "any news yet?
- **Aliases**: websocket, wss, realtime browser socket, Nakama realtime socket
- **Common Symptoms**: Chat messages or friend invites take 10 seconds to show up; we need live notifications and turn-based multiplayer that works cleanly in a web browser or behind strict firewalls; constant polling is hammering our server
- **Example Prompt**: Set up an always-open secure live channel for chat, invites, and instant server updates—with automatic quiet reconnects if Wi-Fi blinks.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Use TLS-encrypted wss:// WebSockets (e.g., Nakama Realtime Socket, lobby/chat/presence/turn-based matches, or browser fallback) with exponential-backoff reconnect + jitter, heartbeat ping/pong timeouts, and Web Worker ticking when browser tabs background. Avoid WebSockets for fast twitch shooters/fighters where TCP head-of-line stalls hurt (use WebRTC DataChannels / WebTransport instead).
- **Tradeoff**: Works seamlessly through browsers and strict firewalls, but inherits TCP head-of-line latency under packet loss for twitch action.
- **Verification**: Connect a browser client through a strict proxy/firewall and verify clean framing, heartbeat timeout detection, and graceful reconnect handling.

### WebRTC
- **Plain English**: The browser-friendly equivalent of fast game networking—letting web games send rapid, non-freezing real-time updates (even on bumpy Wi-Fi) directly inside Chrome, Safari, or Edge without needing downloads or plugins.
- **Aliases**: webrtc datachannel, browser udp, ice/stun/turn, WebRTCMultiplayerPeer
- **Common Symptoms**: Our browser multiplayer game lags badly compared to the desktop version; how do we do fast real-time action multiplayer in a web browser?; players behind school/office routers can't connect in the browser
- **Example Prompt**: Wire fast browser-native real-time channels with automatic relay fallback so web players get snappy, low-lag play even across tough Wi-Fi routers.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Configure WebRTC DataChannels (ordered: false, maxRetransmits: 0 for unreliable fast snapshots + a reliable channel for critical events) with TURN relay fallback (hiding peer IPs and traversing symmetric NATs), paired with DTLS 1.3 encryption and Web Worker simulation ticking (web-threejs-vite-game). Evaluate WebTransport (HTTP/3 QUIC) where target browser matrix permits.
- **Tradeoff**: Brings true UDP DataChannels to browser multiplayer, at heavier ICE/STUN/TURN signaling and relay setup overhead.
- **Verification**: Test browser-to-server unreliable DataChannels over simulated lossy Wi-Fi and verify lower tail latency than TCP without dropped ICE negotiation.

### RPC (Remote Procedure Call)
- **Plain English**: Sending a specific one-time instruction across the internet—like your game telling the server "I just pressed Emote #3!" or the server telling everyone "Play the confetti sound right here!
- **Aliases**: rpc, server rpc, client rpc, remote action call
- **Common Symptoms**: When I trigger an ability or emote, other players don't see or hear it; a hacked client can call any server action whenever it wants; firing too many effects floods the network and kicks players
- **Example Prompt**: Wire one-time action triggers (like emotes and sound effects) cleanly across the network, with strict server permission and spam checks so hacked clients can't abuse them.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Restrict RPCs strictly to transient one-shot events (VFX/audio cues, emotes, client action intents) — NEVER use RPCs as the sole source of persistent world state (use replicated state for late-joiners). Validate sender authority, range, cooldown, rate limits, and payload bounds on every ServerRpc (security_engineer zero-trust rule); reject spoofed ClientRpc trust.
- **Tradeoff**: Expresses discrete gameplay events cleanly, but unvalidated or high-frequency RPCs open cheat vectors and flood reliable channels.
- **Verification**: Send spoofed, out-of-range, and rapid-fire ServerRpc calls in a security test and assert the server rejects every unauthorized or out-of-bounds request.

### Network Replication
- **Plain English**: Automatically keeping chosen details of an object—like a door's open/closed angle, a character's outfit ID, or health—mirrored across everyone's screens whenever the server changes them.
- **Aliases**: state replication, replicated properties, networked variables, SyncVar, MultiplayerSynchronizer, Unreal Iris
- **Common Symptoms**: Other players can't see my new outfit/hair/cosmetics; moving platforms or doors stay stuck on friends' screens; syncing every variable on every object is choking internet bandwidth
- **Example Prompt**: Set up automatic mirroring for only the essential shared properties (like outfits, door states, and health) so everyone sees the same world while keeping internet usage lean.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Replicate minimal authoritative state fields (not visual-only derived fluff) using engine-native replication (Unity NGO NetworkVariable / Netcode for Entities ghosts, Godot MultiplayerSynchronizer + MultiplayerSpawner, UE5 Iris replication graph) with change-detection dirty flags, priority accumulators, and explicit ownership rules.
- **Tradeoff**: Automates synced world variables reliably, requiring relevancy culling and quantization so bandwidth does not explode with player count.
- **Verification**: Mutate replicated properties across 32 connected entities and verify clients converge accurately while per-client bandwidth stays within budget.

### Interest Management / Relevancy
- **Plain English**: Only sending your device updates about players and objects that actually matter to you right now—never wasting your internet connection telling you about a squirrel moving three towns away behind a mountain.
- **Aliases**: network relevancy, relevancy filtering, visibility culling network
- **Common Symptoms**: Adding more players or NPCs to a big map makes internet bandwidth and lag explode; cheaters can use map-hacks to see hidden players across the whole map; the server slows down when 50 players are spread across a big world
- **Example Prompt**: Ensure the server only sends you updates for people and objects actually near or relevant to you—slashing data usage, speeding up big worlds, and stopping map-hack cheats from seeing hidden players.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Filter server-to-client replication by distance, line-of-sight/visibility, team/private-room rules, and importance tiers (high-rate updates for nearby combatants, low-rate for distant landmarks, zero packets for invisible/occluded enemies—double benefit of bandwidth reduction + wallhack/maphack mitigation). Verify rapid boundary-crossing spawn/despawn stability without late pops.
- **Tradeoff**: late spawns
- **Verification**: Cross interest boundaries rapidly; Verify rapid boundary-crossing spawn/despawn stability without late pops.

### Area of Interest (AOI)
- **Plain English**: The invisible bubble drawn around your character on the server—only things stepping inside your bubble get sent to your screen, and things leaving it quietly fade out, letting massive worlds stay light and fast.
- **Aliases**: aoi, spatial interest grid, network view radius, visibility bubble
- **Common Symptoms**: Players pop in right on top of me when walking into a busy plaza; crowded town squares lag everyone's connection; we want a big shared plaza or MMO zone without sending everyone everything
- **Example Prompt**: Place a smart spatial bubble around each player with a smooth buffer edge so nearby friends appear early without popping in late, and busy plazas never flood your connection.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Implement spatial grid / quadtree / octree AOI partitioning on the server with hysteresis (enter_radius < exit_radius preventing flicker thrashing at edges) and adaptive density throttling in crowded hubs (prioritizing party members, recent interactors, and nearest N avatars within the per-client KB/s budget).
- **Tradeoff**: late spawns
- **Verification**: Sprint rapidly across spatial interest-grid boundaries and verify distant entities cull cleanly while entering entities spawn without pop-in stalls.

### Delta Compression
- **Plain English**: Instead of mailing you the entire encyclopedia of the whole world every tick, the server only mails the tiny handful of words that actually changed since the last page you confirmed receiving.
- **Aliases**: delta encoding, snapshot compression, baseline delta sync, delta compression, delta snapshot
- **Common Symptoms**: Multiplayer uses way too much mobile data / bandwidth; large worlds stutter whenever snapshots are sent; packet sizes blow past limits when lots of items exist
- **Example Prompt**: Ensure the server sends only the tiny changes since your last confirmed update instead of resending the entire room every tick—dramatically shrinking internet data usage.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Encode each client's outgoing snapshot strictly as field-level diffs against that client's last_acked_snapshot_id baseline (falling back gracefully to a full baseline snapshot if ack history expires under heavy packet loss). Profile worst-case burst bandwidth (30-entity spawn/combat burst) and enforce per-client downlink ceilings (<= 20–64 KB/s).
- **Tradeoff**: loss recovery
- **Verification**: Drop a baseline and verify resync; Profile worst-case burst bandwidth (30-entity spawn/combat burst) and enforce per-client downlink ceilings (<= 20–64 KB/s).

### Bit Packing
- **Plain English**: Squeezing numbers tightly before sending them over the wire—like writing a yes/no toggle as 1 tiny switch instead of a whole paragraph, or rounding coordinates to millimeter accuracy—so far more gameplay fits into every tiny internet packet.
- **Aliases**: bitstream quantization, quantized packing, smallest-three quaternion
- **Common Symptoms**: Sending JSON over the network for real-time movement lags and eats bandwidth; packets get split up and dropped on mobile networks; we need to fit more players into our bandwidth budget
- **Example Prompt**: Squeeze real-time network messages into compact binary packets instead of bulky text, keeping every update tiny so it slips cleanly across mobile and Wi-Fi connections without breaking apart.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Pack real-time wire frames into tightly quantized bitstreams (booleans as 1 bit, bounded enums in ceil(log2(N)) bits, positions quantized to 1–2 mm fixed-range integers, rotations via smallest-three quaternion compression in 29–32 bits), keeping UDP datagrams safely under Path MTU (<= 1,200 bytes to prevent IP fragmentation). Fuzz unpackers for truncated/out-of-range bitstreams.
- **Tradeoff**: Cuts packet byte size dramatically via quantized bounds, requiring strict schema version parity between client and server.
- **Verification**: Serialize and round-trip quantized network packets across extreme min/max bounds and assert exact byte-budget reduction with zero truncation glitches.

### Packet Loss
- **Plain English**: Pieces of internet mail getting lost in transit on shaky Wi-Fi or cellular data—requiring the game to resend critical info, stay smooth when minor position updates vanish, and never disconnect or desync players over a brief signal hiccup.
- **Aliases**: dropped packets, loss recovery, network drops, packet drop simulation
- **Common Symptoms**: Playing on Wi-Fi or 4G causes missing attacks, teleporting, or random disconnects; the game worked fine in our office but broke completely for real players at home; test how it feels on terrible internet
- **Example Prompt**: Stress-test the game under simulated shaky Wi-Fi (dropping 3–5% of packets) and add redundant input backups so brief signal blips stay playable instead of eating moves or booting players.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Never certify netcode on clean 0% LAN. Run mandatory automated impairment suites (tc netem / Clumsy / built-in simulator: 1%–5% random + bursty Gilbert-Elliott packet loss) verifying redundant input transmission (last 3–4 inputs per packet), graceful delta-baseline recovery, and zero desyncs/crashes via scripts/engine_qa_pipeline.py audit-netcode.
- **Tradeoff**: Masking loss via redundant inputs, snapshots, and interpolation preserves smoothness at slightly higher uplink/downlink byte budgets.
- **Verification**: Run automated 1%–5% random and bursty Gilbert-Elliott packet-loss impairment tests and verify redundant input bundles keep controls responsive.

### Jitter
- **Plain English**: Unpredictable traffic bumps where internet messages arrive bunched up and then late instead of at a steady beat—even if your average ping looks low—requiring a small adaptive shock-absorber buffer to keep motion steady.
- **Aliases**: packet jitter, network jitter, jitter buffer, uneven latency, ping spikes, jitter
- **Common Symptoms**: My ping looks fine on average, yet other players keep speeding up and slowing down weirdly; spotty Wi-Fi makes everyone stutter unevenly; the game feels great on ethernet but shaky on Wi-Fi
- **Example Prompt**: Add an automatic shock-absorber for uneven Wi-Fi delivery—widening just enough during signal bumps to stop stuttering, then tightening right back up when your connection steadies.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Implement an adaptive jitter buffer measuring rolling packet arrival variance (RFC 3550 / EWMA jitter estimate), smoothly widening playout buffer during spikes (preventing underrun freezes) and gently shrinking back during calm periods (keeping latency low). Validate under ±25–40 ms jitter + 2% packet reordering.
- **Tradeoff**: extra input to display delay
- **Verification**: Replay jitter loss and reordering and compare underruns and latency; Validate under ±25–40 ms jitter + 2% packet reordering.

### Ping / RTT (Round-Trip Time)
- **Plain English**: How many thousandths of a second it takes a message to travel from your device to the server and come back—lower means closer and snappier (under 50 ms feels local; 150 ms+ needs smart prediction and regional servers).
- **Aliases**: ping, rtt, round-trip time, network latency, ms latency
- **Common Symptoms**: Players in Europe/Asia feel tons of delay connecting to US servers; show players a simple connection quality icon without scary numbers; why does playing across oceans feel sluggish?
- **Example Prompt**: Add automatic nearest-region routing and tested gameplay across local and cross-ocean latencies, plus a clear connection-strength indicator so players immediately understand their link quality.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Measure smoothed RTT (SRTT + RTTVAR) via continuous heartbeat timestamps, select lowest-RTT region automatically during matchmaking/relay routing, surface human-readable connection bars + optional ms readout, and test across 20 ms / 80 ms / 150 ms / 220 ms RTT profiles (engine_qa_pipeline.py audit-netcode).
- **Tradeoff**: Hiding RTT with client prediction and lag compensation keeps controls snappy, but extreme high-ping gaps can cause shooter favor-the-shooter disputes.
- **Verification**: Measure smoothed SRTT/RTTVAR under 40 ms to 250 ms simulated latency and confirm automatic lowest-RTT region selection and accurate HUD indicators.

### Desync
- **Plain English**: When two players' screens silently drift into alternate universes—like you seeing yourself win while your friend sees you standing in a corner hitting thin air—requiring automatic background checks that catch and fix the split instantly.
- **Aliases**: out of sync, simulation divergence, state mismatch, checksum mismatch, desync, multiplayer desync
- **Common Symptoms**: My friend and I are seeing completely different things happen in the same match!; on my screen I'm standing next to them, on theirs I'm stuck in another room; replays or rollback matches suddenly diverge
- **Example Prompt**: Add continuous background sync checks between players and the server so if two screens ever drift apart even slightly, the game catches it immediately and snaps everyone back into the same shared reality.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Compute rolling per-tick deterministic state hashes (XXH3/CRC32C), compare across peers/server, auto-dump first-diverging entity/field diffs (tick T-1, tick T) in dev/QA builds, and execute full authoritative snapshot resync on live mismatch. Gate CI on 0 desyncs via python scripts/engine_qa_pipeline.py verify-replay and audit-netcode.
- **Tradeoff**: restricted parallelism
- **Verification**: Compare per tick replay hashes; Gate CI on 0 desyncs via python scripts/engine_qa_pipeline.py verify-replay and audit-netcode.

## Backend & Live Infrastructure

### Matchmaking (SBMM, ELO, Glicko-2, TrueSkill)
- **Plain English**: Automatically pairing players into fun, fair matches by grouping people with good connection speed and similar experience levels—expanding the search smoothly so nobody waits forever in a queue.
- **Aliases**: matchmaking, sbmm, elo, glicko-2, trueskill, mmr
- **Common Symptoms**: Brand-new players are getting crushed by veterans on their first match; waiting for a match takes forever when fewer people are online; friends in a party get split up or matched into laggy regions
- **Example Prompt**: Set up smart matchmaking that prioritizes fast local connections and fair skill pairings—and gently widens the search if queues are quiet so players get into good matches quickly.
- **Owning Roles**: `netcode_backend_engineer`, `account_engineer`
- **Guidance**: Implement ticket-based matchmaking (Nakama Matchmaker / Open Match / PlayFab) scoring (region_RTT, skill_rating [Glicko-2 or TrueSkill2 with uncertainty RD], party_size, queue_wait_time) with progressive constraint relaxation and anti-smurf/win-trading anomaly auditing (telemetry_analyst + security_engineer). Keep MMR mutations strictly server-authoritative.
- **Tradeoff**: Creates fair engaging matches, balancing skill tightness against queue wait times and regional ping ceilings.
- **Verification**: Simulate 1,000 queued players across skill tiers and verify bounded wait times, tight skill-spread matches, and clean backfill on disconnects.

### Lobby Service
- **Plain English**: The virtual waiting room before a match starts—where friends join via invite or a short room code, pick characters or settings, ready up, and stay together seamlessly between rounds.
- **Aliases**: party lobby, room browser, join code, invite lobby, session staging
- **Common Symptoms**: Players need an easy way to invite friends or type a 4-letter room code to play together; our party gets disbanded after every single round; someone ready'd up and the room broke when another player left
- **Example Prompt**: Build a friend-ready waiting room with invite support and short join codes that tracks ready status cleanly, handles anyone leaving gracefully, and keeps your party together between sessions.
- **Owning Roles**: `netcode_backend_engineer`, `account_engineer`
- **Guidance**: Build stateful Lobby/Party rooms (Nakama / EOS Lobbies / Steam Lobbies) with short join codes, platform rich-presence invites, member capacity/lock guards, ready-state machines, host-leave failover, and clean handoff from lobby session to match server (and back to persistent party after match end).
- **Tradeoff**: Coordinates party readiness, invites, and server handoff cleanly, adding an external service dependency requiring graceful timeout handling.
- **Verification**: Test party invites, ready-state toggles, host migration, and backend timeout handling to verify lobbies never soft-lock before match handoff.

### Relay Server
- **Plain English**: A protective postal drop-box in the cloud that forwards multiplayer messages between players so nobody ever sees each other's private home IP address and stubborn home routers don't block friends from connecting.
- **Aliases**: network relay, Steam Datagram Relay, SDR, EOS Relay, TURN server, IP-hiding proxy
- **Common Symptoms**: Friends can't connect to my hosted game because of router/firewall issues; protect players from getting DDoS'd or having their IP leaked; make friend co-op just work with zero port-forwarding
- **Example Prompt**: Route multiplayer traffic through regional cloud relay servers so friends connect reliably across strict routers without exposing anyone's residential IP address.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Route ALL peer/listen-server multiplayer traffic through authenticated edge relays (Valve Steam Datagram Relay [SDR], EOS Relay, or managed TURN/QUIC) with end-to-end AEAD encryption (studio/SECURITY.md). Verify via Wireshark .pcap inspection that 0 peer/host home IPs appear on the wire.
- **Tradeoff**: Hides player IP addresses against DDoS and punches through strict NATs, adding modest relay hop latency and provider usage limits.
- **Verification**: Capture multiplayer traffic in Wireshark (.pcap) and assert zero peer residential IP addresses appear on the wire while RTT overhead stays bounded.

### NAT Punchthrough
- **Plain English**: A clever handshake that helps two players' home Wi-Fi routers open a safe direct doorway to each other without asking anyone to mess with router settings—falling back automatically to a Relay Server when a strict router refuses.
- **Aliases**: hole punching, ICE, STUN server, router traversal
- **Common Symptoms**: Two friends can't connect to each other unless one messes with router port-forwarding; co-op works on home Wi-Fi but fails on mobile hotspots or campus networks
- **Example Prompt**: Wire automatic connection handshaking with instant relay fallback so players on home Wi-Fi, mobile hotspots, or dorm networks connect on the first try with zero router configuration.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Pair ICE/STUN NAT traversal strictly with an automatic Relay Server (TURN/SDR) fallback (for symmetric/CGNAT mobile carriers), and note the security
- **Tradeoff**: direct NAT punchthrough exposes peer IP addresses, so default to Relay-first (SDR/EOS Relay) on public matchmaking and restrict direct punchthrough to explicit trusted-LAN/private opt-in only.
- **Verification**: Test client connections across symmetric and cone NAT test profiles and verify direct punchthrough succeeds or falls back cleanly to relay within 3 s.

### Anti-Cheat (Server-side validation, Kernel-level)
- **Plain English**: Keeping the game fair by verifying rules on the server first (checking impossible speeds, fake coin grants, or shooting through walls)—and only considering heavy PC-level anti-cheat middleware for competitive PvP if explicitly approved, since it affects Steam Deck/Linux and privacy.
- **Aliases**: anti-cheat, anticheat, cheat resistance, speedhack detection, fair play validation, EAC
- **Common Symptoms**: People are using speedhacks, infinite money glitches, or impossible leaderboard scores; how do we stop cheaters without breaking Steam Deck or upsetting players?; someone duped items by clicking Buy twice on two devices
- **Example Prompt**: Lock down server-side validation so impossible speeds, fake currency edits, and double-buy duping tricks are rejected automatically at the server—with zero invasive software required on players' devices.
- **Owning Roles**: `security_engineer`, `netcode_backend_engineer`
- **Guidance**: Enforce Layer 1 Server-Side Validation by default on ALL online/live-service games (security_engineer + netcode_backend_engineer + account_engineer): velocity/tick-debt envelopes, bounded <= 150–200 ms hit rewind, server-side RNG/ledger double-entry CHECK (balance >= 0) + sorted FOR UPDATE locking + scoped idempotency keys defeating dupes, and telemetry_analyst statistical anomaly detection. Hard Escalation Gate: Kernel-level client anti-cheat (Proton-compatible EAC/BattlEye) requires explicit owner authorization (OWNER_ESCALATION_TRIGGERS) and Steam Deck/Linux compatibility audit.
- **Tradeoff**: false rejection
- **Verification**: Replay valid and physically impossible movement/score packets against the authoritative server and assert 100% rejection of tampered inputs before evaluating kernel anti-cheat.

### Leaderboards
- **Plain English**: Fair, fast high-score boards (global, seasonal, or Friends-Only) where every score is checked by the server before posting so hacked 999,999,999 scores can't ruin the fun.
- **Aliases**: high score board, ranked boards, seasonal rankings, friends leaderboard
- **Common Symptoms**: Add a weekly high-score or style-contest ranking board; hackers instantly took the top 100 spots with impossible numbers; loading the leaderboard freezes the menu when lots of players submit scores
- **Example Prompt**: Build server-verified leaderboards with Global, Friends, and Weekly tabs—automatically rejecting impossible forged scores and loading smoothly in small pages.
- **Owning Roles**: `account_engineer`, `netcode_backend_engineer`, `security_engineer`
- **Guidance**: Back leaderboards via server-authoritative score submission (Nakama Leaderboards / PlayFab / Steamworks) with plausibility bounds + replay/match-receipt verification, cursor-paginated queries (top N + around player + friends), seasonal rollover IDs, and security_engineer negative tests verifying client-forged impossible scores return 403/422.
- **Tradeoff**: Drives friendly replay competition, requiring server-side validation and anti-tamper bounds so hacked scores do not poison boards.
- **Verification**: Submit tampered out-of-bounds and replayed scores to the leaderboard endpoint and confirm server validation rejects cheats while pagination remains consistent.

### Cloud Saves
- **Plain English**: Safely backing up your progress online so you can start playing on your PC, pick up right where you left off on your phone or Mac, and—if you played offline on two devices—letting you choose which version to keep (or keep both!) instead of silently erasing your hard work.
- **Aliases**: cross-save, cross-progression, offline-first cloud sync, save conflict resolution
- **Common Symptoms**: Let players move their save between PC, Mac, iPhone, and Android; playing offline on a plane overwrote my real progress when I reconnected!; keep paid items safe even if someone edits their local save
- **Example Prompt**: Wire cross-device cloud saves that work seamlessly offline too.
- **Owning Roles**: `account_engineer`, `netcode_backend_engineer`, `security_engineer`
- **Guidance**: Route to account_engineer + game_programmer per .agents/skills/account-engineer/SKILL.md & game-data-architecture: strictly split server-authoritative entitlements/currencies (PostgreSQL UUIDv7 ledger) from client-authored creative/campaign save blobs; track monotonic (revision, base_revision, device_id, XXH3/SHA-256). Never use naive last-write-wins—on two-device divergence, surface an explicit three-choice conflict UI (Keep Local, Keep Cloud, Fork Copy to New Slot showing UTC time, playtime, and device name) and test offline + clock-skewed conflict recovery.
- **Tradeoff**: Protects player progress across devices, requiring conflict resolution UI and offline fallback so disconnects never erase local progress.
- **Verification**: If you ever play offline on two devices, the game will clearly show both saves side-by-side and let you pick which to keep—or save both—so nothing is ever silently overwritten.

### BaaS (Backend-as-a-Service: PlayFab, Nakama, Supabase)
- **Plain English**: Ready-made backend building blocks (accounts, cloud saves, shops, banners, leaderboards, and lobbies) so we don't spend a year reinventing login servers from scratch—picking one that fits our budget, self-hosting needs, and avoids vendor lock-in traps.
- **Aliases**: baas, game backend, Nakama, PlayFab, Supabase, EOS
- **Common Symptoms**: We need accounts, cloud saves, a shop, and live banners without building a giant server team; which backend service won't trap us with surprise bills or player limits?; connect our game to Nakama / PlayFab / Supabase
- **Example Prompt**: Connect the game to our ready-made backend service (handling accounts, cloud saves, shop validation, and live config cleanly behind one adapter) so we ship faster with predictable costs and no vendor trap.
- **Owning Roles**: `account_engineer`, `netcode_backend_engineer`, `security_engineer`
- **Guidance**: Evaluate and bind BaaS strictly per PRODUCTION.md (studio pinned open-source default: Heroic Labs Nakama [Apache-2.0, tools/gamedev-ecosystem/nakama] + PostgreSQL ACID ledger + Cloudflare R2 object/CDN storage; avoid PlayFab Eval Mode 1,000 lifetime account cap trap). Isolate game code behind narrow client/server adapter interfaces (account_engineer + netcode_backend_engineer) and escalate paid SaaS hosting tiers to project owner (OWNER_ESCALATION_TRIGGERS).
- **Tradeoff**: Accelerates accounts, saves, and leaderboards without custom ops, introducing vendor/hosting boundaries and schema migration discipline.
- **Verification**: Run local integration tests against the pinned BaaS container verifying auth, cloud saves, rate limits, and clean adapter isolation with zero vendor lock-in.

### Sharding / Instancing
- **Plain English**: Splitting a popular shared world or town square into comfortable parallel "rooms" or servers (like Channel 1, Channel 2, or private dungeons) so 10,000 players can enjoy the same plaza without piling into one laggy crowd.
- **Aliases**: world sharding, server sharding, zone instancing, channel instances, mmo sharding, realm sharding
- **Common Symptoms**: Our shared hub gets unbearably crowded and laggy when hundreds of players visit; let each friend group enter their own private copy of a dungeon or salon; how do we support thousands of concurrent players in one world?
- **Example Prompt**: Set up automatic room channels so busy shared spaces stay comfortably sized and smooth no matter how many players log in—always keeping friends placed in the same channel together.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: (Disambiguated from GPU Instancing / batching!) Partition multiplayer capacity via soft-capped zone instances (e.g., 24–64 players/plaza instance, auto-spawning overflow channels while grouping friends/parties into the same shard) or spatial zone-server sharding with durable cross-zone authority transfer, fencing tokens, and idempotent transaction handoff (per Astra Phase 5 persistent-world-engineer roadmap; conditional strictly on multiplayer/MMO scope).
- **Tradeoff**: Scales massive player populations horizontally across servers, splitting social density unless seamless cross-shard visits are supported.
- **Verification**: Load-test hub overflow above single-shard capacity and confirm automatic new-shard spin-up while keeping invited party members on the same instance.

### Horizontal Scaling
- **Plain English**: Automatically spinning up extra helper servers when a huge wave of players logs in on launch day or a new banner drops—and smoothly turning extras back off when things quiet down so you don't crash or overpay.
- **Aliases**: auto-scaling, fleet scaling, scale out, load balancing, launch surge scaling
- **Common Symptoms**: What happens if a big streamer plays our game and 10x more players log in at once?; launch day or new banner drops crash our login server; we don't want to pay for huge servers sitting empty at 3 AM
- **Example Prompt**: Make the backend stateless with automatic capacity scaling and a polite login queue fallback, so sudden launch-day or banner-day player spikes spin up extra capacity smoothly instead of crashing the servers.
- **Owning Roles**: `netcode_backend_engineer`, `release_engineer`
- **Guidance**: Keep API/gateway nodes stateless behind load balancers + connection pooling (PgBouncer), orchestrate game servers via Agones autoscaling fleets (bufferSize warm pool) or serverless edge workers (Cloudflare Workers), apply rate-limiting/backpressure queues with graceful login-queue UX instead of cascading DB collapse (Diablo II: Resurrected postmortem lesson), and load-test 10x thundering-herd reconnect bursts.
- **Tradeoff**: Handles launch spikes elastically by adding stateless/zone nodes, requiring strict distributed state and fencing discipline.
- **Verification**: Scale stateless gateway nodes from 1 to 3 replicas under load and verify zero dropped sessions, balanced traffic, and healthy connection pooling.

### Telemetry / Analytics Pipeline
- **Plain English**: Privacy-respecting, opt-in health and gameplay gauges—telling you where players get stuck in the tutorial, which devices crash, or if the in-game economy is balanced—without ever storing personal data or slowing down the game by even a hair.
- **Aliases**: telemetry, analytics pipeline, game analytics, ftue funnel, crash analytics, consent-gated telemetry
- **Common Symptoms**: Where are new players getting confused or quitting?; how do we know if a new patch caused crashes on Android or broke coin balance?; make sure our analytics follow GDPR, COPPA, Apple, and Google privacy rules
- **Example Prompt**: Set up privacy-first, opt-in game health tracking that never slows down gameplay and stores zero personal info—giving you clear tutorial drop-off, crash-rate, and balance gauges while staying compliant with Apple, Google, GDPR, and COPPA.
- **Owning Roles**: `telemetry_analyst`, `account_engineer`
- **Guidance**: Scaffold via python scripts/telemetry_pipeline.py init --engine <unity|godot|unreal|web> (telemetry_analyst + policy_analyst): zero-hitch < 0.05 ms ring-buffered client emitter, strict OPTED_OUT default in EEA/UK/under-18 (0 bytes egress), zero PII / IP / User-Agent persisted, edge JWT auth + zip-bomb guards (413), Cloudflare Workers -> R2 Parquet/DuckDB lakehouse, authoritative s2s_ledger economy separation, and SRM + CUPED + mSPRT experimentation. Verify via telemetry_pipeline.py verify-privacy, validate, tombstone, and analyze --enforce-guardrails.
- **Tradeoff**: privacy risk
- **Verification**: Replay known path and verify counts and opt out; Verify via telemetry_pipeline.py verify-privacy, validate, tombstone, and analyze --enforce-guardrails.

### Remote Config / Feature Flags
- **Plain English**: Safe remote light-switches that let you rotate seasonal banners, tweak a typo or drop event, roll out a new feature to 5% of players first, or instantly pause a buggy event in minutes—without waiting days for App Store or Steam patch review.
- **Aliases**: remote config, feature flags, kill switches, live tuning, emergency banner pause
- **Common Symptoms**: If a new banner or event breaks after launch, can we turn it off right away without waiting for Apple review?; let us rotate featured banners every 6 weeks without a full app update; roll this feature out to 1% then 5% of players safely
- **Example Prompt**: Build safe remote switches with built-in offline fallbacks so you can rotate live banners, roll features out gradually, or hit an emergency pause switch within minutes—without waiting for store app review.
- **Owning Roles**: `release_engineer`, `account_engineer`
- **Guidance**: Wire versioned signed Remote Config payloads + kill switches (release_engineer + account_engineer) with safe compiled offline defaults, min_supported_client_version handshakes, atomic schema validation (never letting bad remote JSON crash boot), < 5 min emergency kill-switch propagation, and progressive canary gates (1% -> 5% -> 25% -> 100%) coupled to telemetry_analyst circuit-breakers (>= 99.5% crash-free). Test toggling flags both ways and preserving save compatibility.
- **Tradeoff**: branch drift
- **Verification**: Toggle both ways and verify saved state; Test toggling flags both ways and preserving save compatibility.

## Studio Core (Responsiveness and multiplayer)

### Rubber-banding (network)
- **Plain English**: Bound and smooth small corrections
- **Aliases**: network rubber banding, rubberbanding online
- **Common Symptoms**: players snap back
- **Example Prompt**: Address Rubber-banding (network) so the player sees clean results verified by: Log correction distances under loss.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Bound and smooth small corrections
- **Tradeoff**: delayed convergence
- **Verification**: Log correction distances under loss

### Clock synchronization
- **Plain English**: Estimate offset from repeated samples
- **Aliases**: clock sync
- **Common Symptoms**: timestamps drift
- **Example Prompt**: Address Clock synchronization so the player sees clean results verified by: Inject clock drift and measure residual.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Estimate offset from repeated samples
- **Tradeoff**: skew error
- **Verification**: Inject clock drift and measure residual

### Bandwidth budget
- **Plain English**: Cap update bytes by priority
- **Aliases**: network budget
- **Common Symptoms**: excess data usage
- **Example Prompt**: Address Bandwidth budget so the player sees clean results verified by: Measure peak bytes per client.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Cap update bytes by priority
- **Tradeoff**: stale objects
- **Verification**: Measure peak bytes per client

### Linearizability
- **Plain English**: Define one visible commit point
- **Aliases**: linearizable operations
- **Common Symptoms**: reads see stale writes
- **Example Prompt**: Address Linearizability so the player sees clean results verified by: Check concurrent histories against real time.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Define one visible commit point
- **Tradeoff**: coordination latency
- **Verification**: Check concurrent histories against real time

### Serializability
- **Plain English**: Isolate conflicting changes
- **Aliases**: serializable transactions
- **Common Symptoms**: conflicting transactions
- **Example Prompt**: Address Serializability so the player sees clean results verified by: Compare outcomes with serial executions.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Isolate conflicting changes
- **Tradeoff**: retry overhead
- **Verification**: Compare outcomes with serial executions

### Eventual consistency
- **Plain English**: Merge updates deterministically
- **Aliases**: replica convergence
- **Common Symptoms**: replicas diverge
- **Example Prompt**: Address Eventual consistency so the player sees clean results verified by: Heal partitions and compare replicas.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Merge updates deterministically
- **Tradeoff**: temporary staleness
- **Verification**: Heal partitions and compare replicas

### Idempotency
- **Plain English**: Deduplicate operation IDs
- **Aliases**: idempotent retries
- **Common Symptoms**: duplicate rewards
- **Example Prompt**: Address Idempotency so the player sees clean results verified by: Replay requests and verify one grant.
- **Owning Roles**: `netcode_backend_engineer`
- **Guidance**: Deduplicate operation IDs
- **Tradeoff**: storage overhead
- **Verification**: Replay requests and verify one grant
