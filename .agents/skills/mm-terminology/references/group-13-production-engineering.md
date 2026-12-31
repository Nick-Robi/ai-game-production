# Group 13: Production Engineering (Astra 16 Domains)

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **228**.

## Agent integration

### Agent Client Protocol (ACP)
- **Plain English**: Standard bridge letting external coding agents collaborate inside a game editor safely under explicit opt-in controls.
- **Aliases**: acp, agent client protocol, external editor agent
- **Common Symptoms**: connect external AI coding agents inside Unreal Editor 5.9
- **Example Prompt**: Configure Agent Client Protocol (ACP) in Unreal Engine 5.9 with opt-in approvals and loopback guards.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`, `game_programmer`
- **Guidance**: Enable ACP opt-in external agents with approval gates, loopback isolation, and serialized writes.
- **Tradeoff**: Requires explicit editor opt-in and serialized write locks to avoid colliding asset edits.
- **Verification**: Run ue_version_guards.py against UE 5.8 and UE 5.9 fixtures; assert ACP plugins are blocked on 5.8, allowed opt-in on 5.9, and fail closed if bAllowRemoteExternalAgents=True.

### Model Context Protocol (MCP) Resources
- **Plain English**: Read-only live snapshots an editor shares with AI helpers so they inspect scenes accurately without guessing.
- **Aliases**: mcp resources, structured editor context, editor mcp resources
- **Common Symptoms**: agent needs clean live editor context without giant text dumps
- **Example Prompt**: Query Model Context Protocol (MCP) Resources for live level hierarchy and log context.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`, `game_programmer`
- **Guidance**: Expose structured read-only MCP Resources for active level, selection, and logs instead of ad-hoc dumps.
- **Tradeoff**: Oversized resource payloads waste context tokens unless scoped to active selection.
- **Verification**: Fetch active level, selection, and log MCP Resources in a disposable UE 5.9 fixture and assert structured JSON schema compliance within bounded token size.

### MCP Tool Discovery
- **Plain English**: Checking what actions a connected editor plugin actually supports right now instead of assuming outdated tool names.
- **Aliases**: mcp tool discovery, list_toolsets, describe_toolset, mcp schema discovery
- **Common Symptoms**: editor helper tools fail to show up or flood context
- **Example Prompt**: Run MCP Tool Discovery on the installed engine version before invoking editor mutations.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`, `game_programmer`
- **Guidance**: Query tool discovery per installed engine version and load only task-scoped toolsets lazily.
- **Tradeoff**: Dynamic discovery adds one cheap handshake turn while preventing silent schema mismatches.
- **Verification**: Query list_toolsets against a live or mock editor MCP server and assert every invoked tool name exists in the discovered schema before executing writes.

### Capability Negotiation
- **Plain English**: Agreeing upfront between an AI helper and game editor on which tools and safety checks are actually available.
- **Aliases**: capability negotiation, mcp handshake, version capability check
- **Common Symptoms**: commands fail because editor version lacks a feature
- **Example Prompt**: Verify Capability Negotiation during cold handshake before executing editor workflows.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`, `game_programmer`
- **Guidance**: Inspect protocol capabilities during cold handshake and refuse unsupported operations with explicit HOLD.
- **Tradeoff**: Fail-closed negotiation rejects untested engine versions rather than risking silent corruption.
- **Verification**: Connect to a fixture advertising mismatched engine/protocol versions and assert cold handshake returns explicit HOLD instead of issuing unsupported writes.

### Session Continuity
- **Plain English**: Keeping a clean, trackable connection between an AI session and the game editor across reconnects and scene switches.
- **Aliases**: session continuity, mcp session reconnect, persistent editor session
- **Common Symptoms**: helper loses track of the open scene after a pause or reload
- **Example Prompt**: Maintain Session Continuity and re-verify open scene health after any editor reload.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`, `game_programmer`
- **Guidance**: Bind session IDs to project paths and re-verify active level state after every reconnect or reload.
- **Tradeoff**: Requires explicit health pings after reconnects to avoid stale state assumptions.
- **Verification**: Trigger an editor reload/reconnect mid-session and assert session ID re-binds to the same project root with verified active-level state before resuming.

### Scoped Toolset Loading
- **Plain English**: Loading only the small set of editor controls needed for the current task instead of hundreds of unused menus.
- **Aliases**: scoped toolset loading, 3-plugin scoped config, minimal mcp schema
- **Common Symptoms**: connecting the editor slows down AI replies or wastes token budget
- **Example Prompt**: Enable Scoped Toolset Loading with EditorToolset plus the single domain toolset needed.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`, `game_programmer`
- **Guidance**: Enable ModelContextProtocol + EditorToolset + task domain toolsets; never bulk-describe AllToolsets.
- **Tradeoff**: Keeps schema token cost small while requiring deliberate toolset selection per task.
- **Verification**: Audit enabled UE plugins in .uproject and assert EditorToolset + scoped domain toolsets are active without bulk-describing AllToolsets.

### Lazy Tool Search
- **Plain English**: Looking up specialized editor commands only when a task actually needs them, keeping everyday prompts fast and cheap.
- **Aliases**: lazy tool search, on-demand tool schemas, deferred tool loading
- **Common Symptoms**: too many MCP tool descriptions bloat every prompt
- **Example Prompt**: Use Lazy Tool Search via list_toolsets and single-domain describe_toolset.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`, `game_programmer`
- **Guidance**: Use list_toolsets followed by single-domain describe_toolset before invoking specialized tools.
- **Tradeoff**: Adds one discovery step on specialized tasks to save ~200k tokens on routine prompts.
- **Verification**: Inspect MCP session call traces to confirm list_toolsets precedes single-domain describe_toolset and total schema tokens stay under budget.

### Coarse Editor Macro (create-toolset)
- **Plain English**: Bundling repetitive multi-click editor chores into one tested project shortcut button that runs cleanly every time.
- **Aliases**: coarse editor macro, create-toolset, editor workflow macro, project mcp macro
- **Common Symptoms**: multi-step editor clicks take 20 brittle AI turns
- **Example Prompt**: Wrap repetitive editor steps into a Coarse Editor Macro (create-toolset).
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`, `game_programmer`
- **Guidance**: Wrap repetitive multi-step editor sequences into project macros via create-toolset and RefreshTools.
- **Tradeoff**: Small upfront macro authoring effort eliminates multi-turn brittle prompt loops.
- **Verification**: Execute a registered project macro twice in a disposable fixture and verify single-turn completion matches the equivalent multi-step edit hash.

### Loopback-Only Binding (127.0.0.1)
- **Plain English**: Locking the editor automation bridge strictly to your own computer so nothing on Wi-Fi or the internet can touch it.
- **Aliases**: loopback-only binding, 127.0.0.1 mcp, localhost only editor server
- **Common Symptoms**: worried an open editor bridge could be reached from the network
- **Example Prompt**: Enforce Loopback-Only Binding (127.0.0.1) for the Unreal Editor MCP server.
- **Owning Roles**: `engine_harness_engineer`, `security_engineer`, `game_programmer`
- **Guidance**: Enforce 127.0.0.1/localhost binding and hard-fail DefaultBindAddress=0.0.0.0 because native MCP has zero auth.
- **Tradeoff**: Blocks remote LAN connections to prevent unauthenticated remote code execution.
- **Verification**: Run ue_version_guards.py on DefaultEngine.ini with 127.0.0.1, [::1], 0.0.0.0, and LAN IP entries; assert only loopback hosts pass.

### Opt-In External Agent Gate
- **Plain English**: Requiring deliberate owner enablement and tool approvals before any external AI agent can touch project files.
- **Aliases**: opt-in external agent gate, external agent approval, acp opt-in
- **Common Symptoms**: want explicit control before any external tool edits the project
- **Example Prompt**: Keep Opt-In External Agent Gate enabled so external tools never edit unapproved assets.
- **Owning Roles**: `engine_harness_engineer`, `security_engineer`, `studio_curator`
- **Guidance**: Keep external ACP/MCP agents opt-in, disabled when editor is closed, and gated behind approval prompts.
- **Tradeoff**: Adds one manual confirmation step to prevent unintended editor mutations.
- **Verification**: Attempt an unapproved external agent write against a fresh fixture and assert the gate blocks mutation until explicit owner opt-in is configured.

### Commandlet vs Editor Startup
- **Plain English**: Understanding that background automated engine runs start with fewer systems loaded than the full visual editor.
- **Aliases**: commandlet vs editor startup, headless commandlet, ue59 commandlet startup
- **Common Symptoms**: headless batch command acts differently from the open editor
- **Example Prompt**: Account for Commandlet vs Editor Startup differences in our UE 5.9 automation pipeline.
- **Owning Roles**: `engine_harness_engineer`, `game_programmer`
- **Guidance**: Account for UE 5.9 commandlet startup differences vs live editor sessions and test both paths explicitly.
- **Tradeoff**: Headless commandlets run fast in CI but cannot stand in for full editor/PIE visual checks.
- **Verification**: Run the same asset-validation probe under both headless commandlet and live Editor PIE sessions and record any subsystem initialization delta.

### Unreal Insights MCP Profiling
- **Plain English**: Pulling live performance stopwatch readings from Unreal Insights so agents diagnose real slowdowns instead of guessing.
- **Aliases**: unreal insights mcp, insights mcp profiling, ue59 insights telemetry
- **Common Symptoms**: want automated CPU and GPU timing traces directly from Unreal
- **Example Prompt**: Capture CPU and GPU frame evidence with Unreal Insights MCP Profiling in UE 5.9.
- **Owning Roles**: `engine_harness_engineer`, `technical_artist`, `game_programmer`
- **Guidance**: Query Unreal Insights MCP captures to back frame-budget optimizations with concrete CPU/GPU trace numbers.
- **Tradeoff**: Requires UE 5.9 Insights trace capture overhead during profiling sessions.
- **Verification**: Capture a 10-second UE 5.9 Insights MCP trace and assert extracted CPU/GPU pass timings parse cleanly into P50/P95/P99 budget checks.

### Native vs Third-Party MCP Precedence
- **Plain English**: Always preferring the official engine-maker bridge first on supported versions, using third-party tools only as tested fallbacks.
- **Aliases**: native vs third-party mcp, unreal_official precedence, first-party mcp priority
- **Common Symptoms**: multiple Unreal or Unity MCP bridges conflict with each other
- **Example Prompt**: Enforce Native vs Third-Party MCP Precedence on UE 5.8 and UE 5.9 projects.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`
- **Guidance**: Prefer Epic native UE 5.8/5.9 MCP first; require comparative reliability scorecards before enabling third-party bridges.
- **Tradeoff**: Prevents duplicate conflicting MCP schemas while keeping older-engine fallbacks documented.
- **Verification**: Audit studio/mcp_registry.json on UE 5.8/5.9 and verify unreal_official resolves as Tier-1 primary while third-party bridges stay fallback-only.

### Cross-Harness Tool Mapping
- **Plain English**: Translating studio commands and file-safety rules cleanly so every AI assistant follows the exact same studio contract.
- **Aliases**: cross-harness tool mapping, gemini claude codex tool parity, harness adapter
- **Common Symptoms**: workflow breaks when switching between Gemini or Claude or Codex
- **Example Prompt**: Verify Cross-Harness Tool Mapping parity across Gemini, Claude Code, and Codex.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`
- **Guidance**: Map canonical tool intents across Gemini, Claude Code, and Codex while preserving single-writer and read-only locks.
- **Tradeoff**: Maintains single canonical workflow across harnesses with minimal adapter maintenance.
- **Verification**: Run studio_orchestrator.py build-brief across Gemini, Claude Code, and Codex adapters and assert identical write_globs and read-only enforcement.

## Agent reliability

### Action Receipt
- **Plain English**: A tamper-proof before-and-after proof slip proving a requested change really happened on disk or in the live game.
- **Aliases**: action receipt, authoritative action receipt, verified mutation log
- **Common Symptoms**: agent claimed it changed the scene but nothing actually happened
- **Example Prompt**: Emit an Action Receipt proving the editor mutation actually wrote the expected disk state.
- **Owning Roles**: `engine_harness_engineer`, `qa_lead`, `security_engineer`
- **Guidance**: Record structured action receipts tying requested command, target path, exit status, and post-action state hash.
- **Tradeoff**: Adds tiny JSON logging overhead while eliminating silent unverified mutation claims.
- **Verification**: Execute a fixture edit and verify the emitted JSON receipt contains command, target path, exit status, and matching post-write SHA-256 hash.

### Idempotent Editor Mutation
- **Plain English**: Designing every editor edit so running it twice by mistake after a hiccup produces the exact same clean result without duplicates.
- **Aliases**: idempotent editor mutation, safe retry write, duplicate-safe edit
- **Common Symptoms**: retrying a timed-out editor action created duplicate objects
- **Example Prompt**: Make this automated scene placement an Idempotent Editor Mutation safe to retry.
- **Owning Roles**: `engine_harness_engineer`, `qa_lead`
- **Guidance**: Key editor mutations by deterministic asset/actor IDs and check existing state before creating or mutating objects.
- **Tradeoff**: Requires deterministic naming keys before executing batch editor writes.
- **Verification**: Invoke the same placement or property mutation twice back-to-back in a disposable fixture and assert actor count and scene hash remain unchanged.

### Stale Observation
- **Plain English**: Making decisions from an old picture or outdated log after the game or scene has already changed.
- **Aliases**: stale observation, outdated screenshot state, cached stale context
- **Common Symptoms**: agent keeps acting on an old screenshot or outdated log
- **Example Prompt**: Prevent Stale Observation errors by recapturing fresh viewport state after every write.
- **Owning Roles**: `engine_harness_engineer`, `autonomous_qa_engineer`, `qa_lead`
- **Guidance**: Timestamp and hash every screenshot and log capture; force fresh observation after every write or scene transition.
- **Tradeoff**: Fresh captures cost a few milliseconds but stop repeated blind actions.
- **Verification**: Mutate fixture state out-of-band after a screenshot capture and assert the harness rejects actions referencing the outdated observation hash.

### Execution Timeout Budget
- **Plain English**: Setting a clear stopwatch limit on every automated command so a frozen process stops cleanly instead of stalling the whole session.
- **Aliases**: execution timeout budget, mcp call timeout, hung tool cutoff
- **Common Symptoms**: editor or test script hangs forever waiting for a response
- **Example Prompt**: Enforce an Execution Timeout Budget on every MCP and headless engine probe.
- **Owning Roles**: `engine_harness_engineer`, `ci_expert`
- **Guidance**: Attach strict wall-clock timeouts to every CLI, MCP, and engine launch call and return explicit HOLD on expiry.
- **Tradeoff**: Must calibrate timeout high enough for first shader compile while failing hung servers promptly.
- **Verification**: Point the MCP client at a deliberately hung mock server and verify wall-clock timeout aborts cleanly with explicit HOLD status.

### Recovery Checkpoint (VCS/Transaction)
- **Plain English**: Saving a clean restore point before any automated editor session so a broken change can be undone in one click.
- **Aliases**: recovery checkpoint, scoped editor transaction, pre-session vcs commit
- **Common Symptoms**: live editor automation corrupted a level with no clean undo
- **Example Prompt**: Create a Recovery Checkpoint (VCS/Transaction) before starting live editor writes.
- **Owning Roles**: `engine_harness_engineer`, `game_programmer`
- **Guidance**: Commit or shelve VCS before live MCP sessions and wrap batch editor writes inside ScopedEditorTransaction.
- **Tradeoff**: Adds a 5-second pre-session commit step that prevents hours of manual asset recovery.
- **Verification**: Inject a mid-batch write error inside a disposable git fixture and verify rollback restores the exact pre-session commit hash with zero dirty files.

### Two-Strike Rollback Rule
- **Plain English**: Stopping immediately after two failed fix tries, rolling back to the last clean save, and rethinking instead of digging a deeper hole.
- **Aliases**: two-strike rollback, two strike rule, stop and revert rule
- **Common Symptoms**: agent kept piling broken fixes on top of a broken asset
- **Example Prompt**: Apply the Two-Strike Rollback Rule and revert dirty assets after two failed retries.
- **Owning Roles**: `engine_harness_engineer`, `qa_lead`
- **Guidance**: Enforce max 2 consecutive failed retries before reverting dirty edits and splitting scope or escalating thinking level.
- **Tradeoff**: Prevents compounding broken binary states at the cost of cleanly restarting from checkpoint.
- **Verification**: Simulate two consecutive failing repair attempts and assert the orchestrator triggers automatic dirty-asset revert and escalates instead of a third blind retry.

### Post-Write Independent State Verification
- **Plain English**: Independently checking the actual saved file, scene, or screen after an edit—never trusting a tool simply saying "OK."
- **Aliases**: post-write verification, independent state verification, no trust http 200
- **Common Symptoms**: MCP server returned 200 OK even though the file never saved
- **Example Prompt**: Run Post-Write Independent State Verification on disk rather than trusting HTTP 200 alone.
- **Owning Roles**: `engine_harness_engineer`, `qa_lead`, `security_engineer`
- **Guidance**: Reject HTTP 200 alone as PASS; verify target files on disk, asset hashes, or DOM/engine state independently.
- **Tradeoff**: Adds a fast read-back assertion that eliminates silent no-op MCP failures.
- **Verification**: Configure a mock MCP server to return HTTP 200 without writing to disk and assert the verifier marks the stage FAIL.

### Crash Recovery & Reconnection
- **Plain English**: Testing that if a server or editor crashes mid-task, the bridge detects the drop, reconnects cleanly, and resumes safely.
- **Aliases**: crash recovery and reconnection, mcp crash recovery, server reconnect drill
- **Common Symptoms**: automation stays permanently broken after the editor crashes
- **Example Prompt**: Test Crash Recovery & Reconnection by killing the MCP process and verifying clean reconnect.
- **Owning Roles**: `engine_harness_engineer`, `ci_expert`, `qa_lead`
- **Guidance**: Include forced process kill and reconnect verification in every MCP server reliability scorecard.
- **Tradeoff**: Requires automated child-process kill/respawn fixtures in reliability tests.
- **Verification**: Terminate the running MCP server PID mid-workflow, trigger automatic reconnect, and assert a subsequent read-only inspect succeeds cleanly.

### Concurrent Session Isolation
- **Plain English**: Keeping separate work sessions walled off from each other so parallel helpers never scramble each other files or tabs.
- **Aliases**: concurrent session isolation, multi-session mcp safety, session state leak
- **Common Symptoms**: two open tasks accidentally edited or read each other session state
- **Example Prompt**: Verify Concurrent Session Isolation across two simultaneous MCP sessions.
- **Owning Roles**: `engine_harness_engineer`, `security_engineer`, `ci_expert`
- **Guidance**: Run 2-session parallel fixture isolation probes verifying zero cross-session state bleed or port collision.
- **Tradeoff**: Forces isolated temp directories and unique ports per session.
- **Verification**: Run two parallel MCP client sessions against separate disposable fixtures and assert zero cross-session file writes, state bleed, or port collisions.

### Disposable Project Fixture
- **Plain English**: Using a tiny throwaway mini-project to stress-test automation tools safely before letting them near your real game.
- **Aliases**: disposable project fixture, sandbox engine fixture, isolated mcp test project
- **Common Symptoms**: testing a new automation plugin risks damaging the real game
- **Example Prompt**: Run MCP write and crash tests inside a Disposable Project Fixture first.
- **Owning Roles**: `engine_harness_engineer`, `qa_lead`
- **Guidance**: Execute all MCP write, crash, and isolation scorecards strictly inside temporary disposable fixtures.
- **Tradeoff**: Requires maintaining tiny minimal fixtures per supported engine.
- **Verification**: Verify reliability scorecards execute solely inside TemporaryDirectory fixtures and leave zero modified or untracked files in the live workspace.

### Silent Workaround Ban
- **Plain English**: Forbidding helpers from quietly substituting fake meshes, stubs, or shortcuts when a requested system fails—forcing an honest pause instead.
- **Aliases**: silent workaround ban, no silent workarounds, no fake stubs rule
- **Common Symptoms**: helper faked a broken feature with static placeholders without telling me
- **Example Prompt**: Enforce Silent Workaround Ban and return HOLD with exact blockers when a pipeline fails.
- **Owning Roles**: `engine_harness_engineer`, `qa_lead`, `game_director`
- **Guidance**: STOP and return HOLD/FAIL with exact blockers whenever a requested tool, PCG graph, or pipeline fails.
- **Tradeoff**: Surfaces real blockers earlier instead of hiding broken prototypes.
- **Verification**: Simulate a broken PCG/tool command and assert the pipeline exits HOLD/FAIL with explicit blocker details rather than substituting static placeholder output.

### Tool Schema Drift Detection
- **Plain English**: Automatically spotting when an updated plugin renames or changes its buttons so broken workflows are caught immediately.
- **Aliases**: tool schema drift, mcp schema mismatch, changed tool arguments
- **Common Symptoms**: editor upgrade silently renamed tool parameters and broke scripts
- **Example Prompt**: Run Tool Schema Drift Detection against studio/mcp_registry.json after server upgrades.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`, `ci_expert`
- **Guidance**: Diff discovered MCP tool names and JSON input schemas against studio/mcp_registry.json on every audit.
- **Tradeoff**: Requires updating pinned registry snapshots whenever intentional upgrades land.
- **Verification**: Rename or drop a required parameter in a mock MCP tool schema and assert registry drift detection flags the mismatch before execution.

### Default-FAIL Evidence Gate
- **Plain English**: Assuming every task is incomplete until real test runs, screenshots, or tool outputs prove it passed.
- **Aliases**: default-fail evidence gate, default fail handoff, raw evidence gate
- **Common Symptoms**: work was marked done without actually running tests
- **Example Prompt**: Enforce Default-FAIL Evidence Gate with commit SHA and exit-0 check logs before sign-off.
- **Owning Roles**: `qa_lead`, `engine_harness_engineer`
- **Guidance**: Require structured Default-FAIL JSON handoffs with commit SHA, concrete artifacts, and exit_code == 0 logs.
- **Tradeoff**: Prevents optimistic false PASS reports at the cost of mandatory verification logs.
- **Verification**: Submit a handoff JSON missing commit_sha or carrying a non-zero exit code and assert studio_orchestrator.py validate-handoff rejects it.

### Conformance Scorecard
- **Plain English**: An 8-step practical report card grading each automation bridge on startup, edits, crash recovery, speed, and real verification.
- **Aliases**: conformance scorecard, mcp reliability scorecard, mcp server reliability, 8-stage server scorecard
- **Common Symptoms**: need proof of which editor MCP servers actually work reliably
- **Example Prompt**: Generate a Conformance Scorecard for each enabled MCP server before claiming reliability.
- **Owning Roles**: `engine_harness_engineer`, `qa_lead`, `studio_curator`
- **Guidance**: Generate and archive 8-stage JSON scorecards before claiming any MCP server is production-ready.
- **Tradeoff**: Blocks unverified reliability claims until reproducible scorecard evidence is archived.
- **Verification**: Execute all 8 scorecard stages on a fixture MCP server and assert archived JSON contains pass/fail verdicts, latency percentiles, and recovery metrics.

### Workspace Cache & Space-Free SDK Isolation
- **Plain English**: A tiny setup script that routes temporary files, package caches, and Android/dotnet SDKs onto a dedicated space-free project drive so system disks never run out of room and picky build tools never choke on spaces.
- **Aliases**: workspace cache sdk isolation, space free android home redirect, off c drive environment ps1
- **Common Symptoms**: Windows C drive fills up during builds or Android tools crash because of spaces in folder names
- **Example Prompt**: Generate a Workspace Cache & Space-Free SDK Isolation Environment.ps1 script routing temp caches and Android SDKs off C: drive.
- **Owning Roles**: `release_engineer`, `ci_expert`, `engine_harness_engineer`
- **Guidance**: Scaffold optional Environment.ps1 redirecting TEMP/TMP, PYTHONPYCACHEPREFIX, DOTNET_CLI_HOME, NUGET_PACKAGES, ANDROID_HOME/ANDROID_SDK_ROOT, ANDROID_AVD_HOME, and GRADLE_USER_HOME into a space-free non-C: root plus expanded spannercg.json artifact exclusions.
- **Tradeoff**: Requires sourcing one environment script per shell while preventing C: volume exhaustion and Windows apkanalyzer space-in-path failures.
- **Verification**: Run game_bootstrap.py init-game --env-root with both valid off-C: space-free paths and space-containing C: paths and verify acceptance vs hard rejection.

## Agent memory

### Episodic Agent Memory
- **Plain English**: A structured logbook of verified past playtest events, bug fixes, and outcomes so helpers learn from real history instead of guessing.
- **Aliases**: episodic agent memory, agent episodic memory, verified run history
- **Common Symptoms**: AI helpers forget what broke yesterday and repeat the same mistake
- **Example Prompt**: Store verified playtest outcomes in Episodic Agent Memory with commit SHA and TTL expiry.
- **Owning Roles**: `engine_harness_engineer`, `autonomous_qa_engineer`, `studio_curator`
- **Guidance**: Store discrete task/playtest episodes with commit SHA, observed evidence hash, outcome, and expiry TTL.
- **Tradeoff**: Requires disciplined provenance tagging so stale episodes never mislead future runs.
- **Verification**: Write a verified playtest episode record, reload from disk, and assert commit_sha, evidence_sha256, verified_outcome, and expires_at round-trip intact.

### Semantic Studio Memory
- **Plain English**: Long-term, verified project facts and rules distilled from repeated evidence—distinct from temporary session notes.
- **Aliases**: semantic studio memory, durable studio facts, verified studio knowledge
- **Common Symptoms**: proven rules about our project keep getting forgotten across sessions
- **Example Prompt**: Promote repeatedly verified findings into Semantic Studio Memory anchored to governing files.
- **Owning Roles**: `studio_curator`, `engine_harness_engineer`
- **Guidance**: Promote facts into semantic memory only after independent evidence confirmation and tie them to governing files.
- **Tradeoff**: Must remain compact and evidence-linked to prevent stale documentation bloat.
- **Verification**: Attempt to promote a single unverified note to semantic memory and assert rejection until corroborated by independent evidence linked to a governing file.

### Evidence-Backed Memory Retrieval
- **Plain English**: Retrieving past lessons ONLY when they are backed by a real test result or screenshot—blocking hearsay and stale guesses.
- **Aliases**: evidence-backed memory, verified memory retrieval, grounded agent memory
- **Common Symptoms**: AI recalled an unverified guess from an old chat as fact
- **Example Prompt**: Enforce Evidence-Backed Memory Retrieval rejecting records that lack evidence hashes.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`, `studio_curator`
- **Guidance**: Reject memory writes lacking evidence_sha256 and verified_outcome; rank retrieval by scope and recency.
- **Tradeoff**: Stricter write validation prevents hallucinated self-notes from entering long-term memory.
- **Verification**: Seed one verified and one unhashed record, query by scope, and assert only evidence-backed entries are returned ordered by recency.

### Memory Provenance Tagging
- **Plain English**: Stamping every remembered fact with exactly which build, file, and test proved it, so anyone can trace or audit it.
- **Aliases**: memory provenance tagging, memory commit tag, memory lineage
- **Common Symptoms**: cannot tell which build or test produced this saved note
- **Example Prompt**: Apply Memory Provenance Tagging with commit_sha, build_id, and evidence_sha256 on every entry.
- **Owning Roles**: `engine_harness_engineer`, `security_engineer`
- **Guidance**: Require commit_sha, build_id, scope, source_command, and evidence_sha256 on every persisted memory record.
- **Tradeoff**: Adds small metadata fields enabling instant traceability and automated invalidation.
- **Verification**: Attempt to persist a memory entry omitting build_id or source_command and assert schema validation fails closed.

### Build-Revision Memory Invalidation
- **Plain English**: Automatically retiring old memories whenever the underlying build changes so outdated advice never pollutes new work.
- **Aliases**: build-revision invalidation, commit sha memory invalidation, stale build memory
- **Common Symptoms**: old bug notes keep misleading agents after the code was refactored
- **Example Prompt**: Configure Build-Revision Memory Invalidation whenever commit_sha or build_id drifts.
- **Owning Roles**: `engine_harness_engineer`, `autonomous_qa_engineer`
- **Guidance**: Filter and invalidate episodic entries automatically when active commit_sha or build_id drifts past scope.
- **Tradeoff**: May require re-verifying valid findings after major refactors to guarantee zero stale claims.
- **Verification**: Record an episode against commit A, advance active commit_sha to B, and assert queries automatically invalidate and exclude stale A entries.

### Memory Expiry / TTL
- **Plain English**: Giving temporary findings an automatic expiration date so short-lived workarounds fade out unless re-verified.
- **Aliases**: memory expiry, memory ttl, time-to-live memory cleanup
- **Common Symptoms**: old temporary notes pile up forever and clutter agent context
- **Example Prompt**: Attach Memory Expiry / TTL timestamps so unrefreshed episodic notes retire cleanly.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`
- **Guidance**: Enforce explicit ISO-8601 expires_at timestamps on episodic records and prune expired rows during audits.
- **Tradeoff**: Keeps memory stores lean and current at the cost of periodic revalidation.
- **Verification**: Insert an episode with expires_at in the past and assert audit/query prunes the expired entry cleanly.

### Context Quarantine & Compression
- **Plain English**: Keeping messy trial-and-error logs inside a worker sandbox and passing only crisp verified summaries back to the coordinator.
- **Aliases**: context quarantine, context compression, worker summary cap
- **Common Symptoms**: giant raw build logs fill up the AI working memory and hurt quality
- **Example Prompt**: Use Context Quarantine & Compression so worker handoffs stay under 1500 tokens.
- **Owning Roles**: `engine_harness_engineer`, `studio_curator`
- **Guidance**: Cap worker handoff summaries to <=1500 tokens of verified artifacts, exit codes, metrics, and blockers.
- **Tradeoff**: Preserves coordinator reasoning quality while archiving full raw logs on disk.
- **Verification**: Generate a verbose 20 KB worker log and assert the compressed coordinator handoff stays <= 1,500 tokens while preserving exit code and artifact pointers.

### Authoritative Outcome Logging (RSIGames-Play)
- **Plain English**: Recording what the game engine actually confirmed happened after each action, rather than trusting what the agent intended.
- **Aliases**: authoritative outcome logging, rsigames-play, action outcome receipt
- **Common Symptoms**: agent thought it opened the chest or clicked the button when it failed
- **Example Prompt**: Implement Authoritative Outcome Logging (RSIGames-Play) for closed-loop playtest memory.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`
- **Guidance**: Log engine-confirmed action outcomes per RSIGames-Play (arXiv:2612.17004) before updating agent memory.
- **Tradeoff**: Requires engine state hooks alongside visual capture to separate intent from reality.
- **Verification**: Simulate an attempted chest interaction rejected by engine logic and assert memory logs the authoritative FAIL outcome rather than agent intent.

### Long-Horizon Session State (Lumine 2)
- **Plain English**: Pairing short-term recent frames with long-term verified episode summaries so playtest bots remember goals across long playthroughs.
- **Aliases**: long-horizon session state, lumine 2, multi-hour playtest memory
- **Common Symptoms**: autonomous playtest bot gets lost during long multi-quest sessions
- **Example Prompt**: Add Long-Horizon Session State (Lumine 2) memory for multi-quest autonomous playtests.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`
- **Guidance**: Combine rolling short-term window with indexed episodic milestones per Lumine 2 (arXiv:2612.02332).
- **Tradeoff**: Balances short-term pixel reactivity with bounded memory footprint across long sessions.
- **Verification**: Replay a 3-milestone playtest sequence and verify rolling recent frames stay bounded while earlier milestone outcomes remain queryable.

### Working-Memory Window
- **Plain English**: Keeping the active workspace focused strictly on the files and terms relevant to the current task so judgment stays sharp.
- **Aliases**: working-memory window, active turn context budget, short-term agent memory
- **Common Symptoms**: too many files loaded at once make the AI miss critical instructions
- **Example Prompt**: Bound the Working-Memory Window by loading only matched progressive-disclosure packs.
- **Owning Roles**: `studio_curator`, `engine_harness_engineer`
- **Guidance**: Load only matched progressive-disclosure skill references and compact active state per checkpoint.
- **Tradeoff**: Requires clean on-demand indexing so omitted references remain instantly discoverable.
- **Verification**: Measure loaded reference pack tokens for a single-domain prompt and assert at most 2 group reference files enter active context.

### Cross-Session Failure Library
- **Plain English**: A searchable shelf of past verified failures paired with the exact automated checks that keep them from ever returning.
- **Aliases**: cross-session failure library, recurring bug memory, defect prevention ledger
- **Common Symptoms**: the same class of bug keeps coming back in different features
- **Example Prompt**: Record verified regressions into the Cross-Session Failure Library with automated test pointers.
- **Owning Roles**: `autonomous_qa_engineer`, `qa_lead`, `studio_curator`
- **Guidance**: Record verified root causes and link each recurring failure pattern to a deterministic regression test.
- **Tradeoff**: Turns repeated firefighting into permanent mechanical prevention.
- **Verification**: Record a verified defect slug and assert verify_changes.py --audit-defects resolves its linked executable regression test and matching SHA-256.

### Contradiction-Triggered Revalidation
- **Plain English**: Immediately flagging and invalidating any stored memory the moment a newer verified test contradicts it.
- **Aliases**: contradiction-triggered revalidation, memory conflict invalidation
- **Common Symptoms**: new test failed even though saved notes said the system passed
- **Example Prompt**: Enable Contradiction-Triggered Revalidation so failing receipts supersede older PASS notes.
- **Owning Roles**: `autonomous_qa_engineer`, `qa_lead`, `engine_harness_engineer`
- **Guidance**: Auto-invalidate prior PASS memory entries whenever a newer receipt on the same scope records FAIL.
- **Tradeoff**: Ensures regressions override cached optimism immediately.
- **Verification**: Record a PASS episode followed by a FAIL receipt on the same scope and assert the earlier PASS record flips immediately to invalidated.

### Scope-Bound Memory Isolation
- **Plain English**: Tagging every memory with its exact project, engine, and subsystem so lessons never bleed into the wrong context.
- **Aliases**: scope-bound memory isolation, per-project memory boundary
- **Common Symptoms**: rules from one game or subsystem leaked into an unrelated task
- **Example Prompt**: Enforce Scope-Bound Memory Isolation across projects, engines, and subsystems.
- **Owning Roles**: `engine_harness_engineer`, `security_engineer`
- **Guidance**: Partition memory queries strictly by project_id, engine, and subsystem scope keys.
- **Tradeoff**: Prevents cross-project rule contamination while keeping queries compact.
- **Verification**: Store memories under two distinct project_id/engine keys and assert querying project A returns zero entries belonging to project B.

### Memory Poisoning Prevention
- **Plain English**: Blocking unverified AI self-notes or untrusted external text from entering permanent memory without hard verification.
- **Aliases**: memory poisoning prevention, unverified note rejection, memory integrity guard
- **Common Symptoms**: hallucinated self-notes got saved and repeated as studio truth
- **Example Prompt**: Audit Memory Poisoning Prevention by rejecting unverified or unhashed memory writes.
- **Owning Roles**: `security_engineer`, `engine_harness_engineer`, `qa_lead`
- **Guidance**: Reject raw unverified prose notes at write time and validate schema, hashes, and provenance on audit.
- **Tradeoff**: Eliminates self-reinforcing hallucination loops across sessions.
- **Verification**: Inject raw unverified prose and mismatched evidence_sha256 payloads into the memory writer and assert 100% rejection on write and audit.

## 3D generation

### Image-to-3D Reconstruction
- **Plain English**: Converting clean concept drawings into a starting 3D sculpture that can then be cleaned, textured, and rigged for the game.
- **Aliases**: image-to-3d, img23d, single-image 3d reconstruction, ai 3d generation, ai 3d generation benchmark
- **Common Symptoms**: turn concept art into a 3D game mesh reliably
- **Example Prompt**: Benchmark Image-to-3D Reconstruction pipelines across our six cleared asset categories.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `environment_artist`
- **Guidance**: Benchmark MIT pixal3d.cpp/TRELLIS.2 against approved commercial alternatives on fixed cleared reference sheets.
- **Tradeoff**: Draft generation is fast but always requires topology, UV, and engine QA before shipping.
- **Verification**: Run the 6-category cleared reference suite through candidate generators and verify deterministic JSON score reports emit silhouette, Chamfer, and import metrics.

### Multiview Conditioning
- **Plain English**: Feeding front, side, and back drawings together into a 3D generator so the back and sides stay faithful to your design.
- **Aliases**: multiview conditioning, multi-view 3d generation, turnaround conditioning
- **Common Symptoms**: AI 3D model looks great from the front but mangled from the back
- **Example Prompt**: Use Multiview Conditioning from calibrated front, side, and back turnaround plates.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `environment_artist`
- **Guidance**: Require calibrated turnaround sheets (front/side/back) and delighting before multiview 3D generation.
- **Tradeoff**: Adds Stage-0 turnaround preparation while slashing rear-view hallucinations.
- **Verification**: Compare single-view vs 3-view turnaround reconstructions on the same hero sheet and assert rear-view silhouette IoU improves without proportion drift.

### Structured 3D Latent Representation
- **Plain English**: How modern 3D AI encodes both overall shape and surface details on a 3D grid so edges and proportions stay cleaner.
- **Aliases**: structured 3d latent, slat representation, o-voxel 3d latent
- **Common Symptoms**: understanding why newer 3D generators hold sharper details
- **Example Prompt**: Profile Structured 3D Latent Representation VRAM requirements on RTX 5080 vs Colab G4.
- **Owning Roles**: `ai_pipeline_artist`, `technical_artist`
- **Guidance**: Track hardware VRAM demands of latent representations (e.g., TRELLIS.2 24 GB stock vs pixal3d.cpp 16 GB).
- **Tradeoff**: Higher latent resolution sharpens detail at significantly higher VRAM occupancy.
- **Verification**: Record peak VRAM on RTX 5080 (16 GB) vs Colab G4 (96 GB) during latent decoding and assert OOM-free execution under the declared hardware profile.

### Watertight Surface Reconstruction
- **Plain English**: Making sure a generated 3D shape forms a completely sealed solid shell with no missing back faces or random holes.
- **Aliases**: watertight surface reconstruction, closed manifold mesh, no-hole 3d output
- **Common Symptoms**: generated 3D model has holes or paper-thin shells that break lighting
- **Example Prompt**: Verify Watertight Surface Reconstruction before sending AI meshes to retopology.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `technical_artist`
- **Guidance**: Gate generated meshes for manifold watertightness before retopology, baking, or engine collision export.
- **Tradeoff**: Watertight remeshing can occasionally bridge tight gaps like fingers unless audited.
- **Verification**: Inspect generated meshes in Blender/trimesh and assert zero boundary open edges, zero inverted normals, and positive enclosed volume.

### Reference Silhouette Fidelity (IoU)
- **Plain English**: Measuring how closely the 3D model outline overlaps the original concept drawing from front, side, and back views.
- **Aliases**: silhouette iou, reference silhouette fidelity, turnaround outline match
- **Common Symptoms**: generated 3D character proportions drifted away from the concept art
- **Example Prompt**: Compute Reference Silhouette Fidelity (IoU) across orthographic turnaround views.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `art_director`
- **Guidance**: Compute multi-angle silhouette IoU against approved turnaround plates and reject drift below threshold.
- **Tradeoff**: Measures outline match cleanly but must be paired with surface-normal and Chamfer checks.
- **Verification**: Render orthographic front/side/back binary masks of the generated mesh against the Stage-0 turnaround and assert mean IoU meets category floor.

### Chamfer Distance Evaluation
- **Plain English**: Measuring the average physical millimeter gap between a generated 3D surface and the ideal reference shape.
- **Aliases**: chamfer distance, 3d geometric error, mesh surface accuracy
- **Common Symptoms**: need an objective score comparing two 3D generators
- **Example Prompt**: Run Chamfer Distance Evaluation to compare competing 3D generators objectively.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `technical_artist`
- **Guidance**: Compute bidirectional Chamfer distance across the 6-category reference suite for apples-to-apples comparisons.
- **Tradeoff**: Quantifies geometric accuracy cleanly but misses UV seams and edge-flow quality alone.
- **Verification**: Compute symmetric point-cloud Chamfer distance against reference geometry after unit normalization and assert deviation stays within category tolerance.

### Surface-Normal Cosine Agreement
- **Plain English**: Checking whether the subtle curves and flat planes of a generated model face the exact right angles to catch light cleanly.
- **Aliases**: surface-normal agreement, normal cosine fidelity, shading curvature match
- **Common Symptoms**: 3D model outline looks right but the surface feels lumpy under light
- **Example Prompt**: Measure Surface-Normal Cosine Agreement to catch lumpy or pillowy AI surfaces.
- **Owning Roles**: `ai_pipeline_artist`, `technical_artist`, `character_artist`
- **Guidance**: Measure mean surface-normal cosine similarity against reference renders to catch pillowy or bumpy surfaces.
- **Tradeoff**: Catches fine shading ripples invisible to pure silhouette IoU checks.
- **Verification**: Sample per-pixel normal maps from canonical camera views and assert mean cosine similarity against reference normals clears the pass threshold.

### False Surface Bridge / Welding Defect
- **Plain English**: A common AI 3D flaw where separate parts—like fingers, sleeves, or archways—accidentally melt together into one solid web.
- **Aliases**: false surface bridge, glued fingers defect, incorrectly joined surfaces, false surface connection
- **Common Symptoms**: AI fused the character fingers together or glued arms to hips
- **Example Prompt**: Audit generated meshes for False Surface Bridge / Welding Defect before rigging.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `technical_artist`
- **Guidance**: Detect unintended topological bridges and genus anomalies per AtlasField (arXiv:2612.08203) before rigging.
- **Tradeoff**: Early genus/bridge rejection prevents wasted hours rigging fused limbs or collars.
- **Verification**: Inspect inter-finger and under-arm topological genus/bridges on generated character meshes and assert zero unintended welded connections.

### Detached Sub-Shell / Disconnection
- **Plain English**: Broken stray pieces floating slightly off a 3D model that separate awkwardly once the character starts moving.
- **Aliases**: detached sub-shell, floating mesh parts, disconnected geometry
- **Common Symptoms**: floating buttons or hair strands or buckles detach from the 3D body mesh
- **Example Prompt**: Check generated models for Detached Sub-Shell / Disconnection anomalies.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `technical_artist`
- **Guidance**: Audit connected-component counts and shell gaps in blender-asset-qa and reject unintended floating debris.
- **Tradeoff**: Distinguish intentional articulated sub-parts from accidental floating fragments.
- **Verification**: Run connected-component mesh analysis and assert zero floating stray micro-shells or unintentionally severed limbs/accessories.

### Amodal Occluded Part Completion
- **Plain English**: Reconstructing clean 3D shape for parts hidden in a 2D drawing—like the body under hair or inside a doorway.
- **Aliases**: amodal occluded completion, hidden part reconstruction, under-layer geometry
- **Common Symptoms**: areas hidden behind a cape or arm turned into hollow mush
- **Example Prompt**: Validate Amodal Occluded Part Completion for layered garments and enterable buildings.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `environment_artist`
- **Guidance**: Validate occluded regions via turnaround/exploded reference plates before committing to texturing.
- **Tradeoff**: Layered/separate-part generation beats single-pass monolithic meshes for swappable outfits.
- **Verification**: Inspect occluded interior angles (under chin, behind arms, back of cloak) on rendered turntable frames and assert complete geometry free of flat projection voids.

### Stage-0 Turnaround Delighting
- **Plain English**: Removing harsh sunlight and shadows from concept art before 3D generation so the game real lights shade it properly.
- **Aliases**: stage-0 delighting, turnaround delighting, albedo shadow removal pre-3d
- **Common Symptoms**: generated 3D model has ugly fake dark shadows painted onto its skin
- **Example Prompt**: Run Stage-0 Turnaround Delighting on concept plates before generating the 3D mesh.
- **Owning Roles**: `ai_pipeline_artist`, `art_director`, `character_artist`
- **Guidance**: Run Stage-0 delighting and neutral lighting calibration before feeding images into any 3D generator.
- **Tradeoff**: Prevents baked-in dark shadows from contaminating downstream PBR albedo maps.
- **Verification**: Measure directional shadow contrast across front/side/back turnaround plates before 3D lifting and assert neutral shadow-free illumination.

### Artist-Oriented Mesh Refinement
- **Plain English**: Converting noisy raw AI surfaces into clean, structured artist-friendly geometry while honoring commercial-license boundaries.
- **Aliases**: artist-oriented mesh refinement, kiln mesh refinement, surface-to-artist-mesh
- **Common Symptoms**: raw AI triangle soup is impossible for artists to edit or animate
- **Example Prompt**: Track Artist-Oriented Mesh Refinement papers like Kiln as research-only until cleared.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `technical_artist`
- **Guidance**: Track research-only methods like Kiln (arXiv:2611.37349) strictly in research_ledger; ship cleared DCC workflows.
- **Tradeoff**: Separates research evaluation from commercial shipping pipelines cleanly.
- **Verification**: Compare raw generator topology against refined artist mesh metrics (quad ratio, edge loops, silhouette delta) while confirming research-only models stay non-shipping.

### Native Engine Import Verification
- **Plain English**: Confirming an exported 3D asset actually loads cleanly in Godot, Unity, Unreal, or Three.js with right scale, facing, and textures.
- **Aliases**: native engine import verification, gltf engine load gate, engine import test
- **Common Symptoms**: model looked fine in Blender but broke materials or scale in-engine
- **Example Prompt**: Run Native Engine Import Verification and glTF-Validator on every benchmark output.
- **Owning Roles**: `engine_harness_engineer`, `ai_pipeline_artist`, `technical_artist`
- **Guidance**: Run glTF-Validator plus headless engine import verification as mandatory stage of every 3D benchmark run.
- **Tradeoff**: Catches scale, axis, tangent, and material-slot breaks before artist handoff.
- **Verification**: Import exported GLB/FBX headlessly into the target engine and assert zero import warnings, valid material slot bindings, and accurate meter scale.

### Fixed Commercially Cleared Reference Suite
- **Plain English**: Testing every 3D pipeline on the exact same 6 original, copyright-safe test models so improvements are measured honestly.
- **Aliases**: commercially cleared reference suite, 6-category 3d benchmark suite
- **Common Symptoms**: comparing 3D tools on random prompts makes results meaningless
- **Example Prompt**: Evaluate new 3D pipelines against our Fixed Commercially Cleared Reference Suite.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `policy_analyst`
- **Guidance**: Maintain 6 fixed cleared categories (prop, architecture, organic, humanoid, creature, clothing) in studio benchmarks.
- **Tradeoff**: Eliminates cherry-picked comparisons and copyright contamination in benchmarks.
- **Verification**: Audit studio/benchmarks/ai_3d_reference_suite.json and verify all 6 asset categories carry verified commercial-clear provenance hashes.

## Topology

### Deformation Edge Flow
- **Plain English**: Steering the wireframe lines along natural muscle and joint creases so skin and cloth stretch smoothly in motion.
- **Aliases**: deformation edge flow, animation edge flow, muscle-aligned topology
- **Common Symptoms**: limbs twist weirdly or face wrinkles break when animated
- **Example Prompt**: Audit Deformation Edge Flow around facial landmarks and limb hinges before skinning.
- **Owning Roles**: `technical_artist`, `character_artist`, `technical_animator`
- **Guidance**: Evaluate edge-loop alignment along facial landmarks and limb flexion axes before skinning.
- **Tradeoff**: Requires structured retopology effort up front to avoid unfixable deformation creases later.
- **Verification**: Inspect shoulder, elbow, hip, and knee loops in wireframe overlays and verify edge rings align concentrically along primary joint-bend axes.

### Vertex Valence Control
- **Plain English**: Keeping most wireframe intersections cleanly at 4 meeting lines so curved surfaces shade and bend without pinch points.
- **Aliases**: vertex valence, valence control, high-valence star prevention
- **Common Symptoms**: pinched starburst wrinkles appear on smooth curved cheeks or armor
- **Example Prompt**: Check Vertex Valence Control and eliminate high-valence stars on curved hero surfaces.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Flag valence > 5 vertices inside high-deformation or specular focal zones during automated retopo audits.
- **Tradeoff**: Prevents shading starbursts and subdivision pinching on faces and armor.
- **Verification**: Count vertex valences across the entire character mesh and assert zero vertices exceed valence 5 on deforming anatomy.

### Pole Placement Hygiene
- **Plain English**: Tucking unavoidable 3- or 5-line intersections into flat, low-movement zones where nobody sees shading pinches.
- **Aliases**: pole placement hygiene, e-pole n-pole placement, clean pole routing
- **Common Symptoms**: weird shading dimples sit right on the nose bridge or elbow crease
- **Example Prompt**: Enforce Pole Placement Hygiene keeping poles outside eye, mouth, and joint creases.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Require poles placed away from silhouette bends, eyelid creases, and lip corners.
- **Tradeoff**: Small edge-flow rerouting eliminates visible shading dimples under dynamic lighting.
- **Verification**: Locate all 3-edge and 5-edge poles on the topology map and assert none sit on high-strain crease lines or silhouette focal edges.

### Quad Dominance Ratio
- **Plain English**: The share of neat 4-sided tiles on a deforming model—aiming high so faces and joints deform predictably.
- **Aliases**: quad dominance ratio, quad percentage, all-quad ratio
- **Common Symptoms**: mesh has messy triangles everywhere that break smoothing and sculpting
- **Example Prompt**: Verify Quad Dominance Ratio >= 95% on deforming hero character topology.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Enforce >=90-95% quad dominance on deforming hero characters and organic faces before export triangulation.
- **Tradeoff**: Prioritizes clean animation loops over raw triangle-soup decimation.
- **Verification**: Compute quad-face percentage over total faces and assert >= 95% quads on hero organic/deforming meshes with zero n-gons.

### Manifoldness & Watertight Shell Check
- **Plain English**: Verifying every edge connects cleanly to at most two faces with consistent outward facing and zero hidden inner flaps.
- **Aliases**: manifoldness check, watertight shell audit, non-manifold edge gate
- **Common Symptoms**: model fails baking or cloth sim or 3D engine shadows with strange holes
- **Example Prompt**: Run Manifoldness & Watertight Shell Check as a fail-closed mesh QA gate.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Run deterministic manifoldness and outward-normal checks as a hard-fail geometry gate.
- **Tradeoff**: Catches inverted normals and interior faces before UV unwrapping or rigging.
- **Verification**: Run bmesh non-manifold edge/vertex scans and assert 0 non-manifold edges, 0 loose vertices, and 0 zero-area degenerate faces.

### Joint Flexion Loops (3-Loop Rule)
- **Plain English**: Placing at least three close wireframe rings across every elbow, knee, shoulder, and finger joint so bends hold volume.
- **Aliases**: joint flexion loops, 3-loop rule, three-loop joint topology
- **Common Symptoms**: elbows and knees collapse flat like bent straws during deep bends
- **Example Prompt**: Enforce Joint Flexion Loops (3-Loop Rule) on every limb hinge before skinning.
- **Owning Roles**: `technical_artist`, `character_artist`, `technical_animator`
- **Guidance**: Verify >=3 concentric flexion loops per major limb hinge and stress-test at 120-135 degree ROM poses.
- **Tradeoff**: Adds minimal triangle count while preserving natural joint silhouette during deep bends.
- **Verification**: Pose elbows, knees, and fingers to 120-degree flexion and assert >= 3 clean concentric edge loops preserve volume without collapsing.

### Facial Expression Edge Loops
- **Plain English**: Concentric rings around eyes, nose bridge, and mouth so blinking, smiling, and lip-sync stay crisp and expressive.
- **Aliases**: facial expression loops, orbital lip loops, mua facial topology
- **Common Symptoms**: blinking or smiling creates jagged corners around eyes and lips
- **Example Prompt**: Verify Facial Expression Edge Loops support clean blinks and ARKit 52 blendshapes.
- **Owning Roles**: `character_artist`, `technical_animator`, `technical_artist`
- **Guidance**: Enforce concentric orbital and perioral loop counts suitable for ARKit 52 / FACS blendshapes.
- **Tradeoff**: Essential for close-up dialogue, lip-sync, and expressive stylized faces.
- **Verification**: Inspect concentric eye, mouth, and nasolabial loop rings under smile, blink, and jaw-open blendshapes to confirm clean crease flow without pinching.

### Agent-Directed Retopology (QuadLoom)
- **Plain English**: Using an AI workflow that plans edge loops first, builds clean quads second, and checks geometry with strict math.
- **Aliases**: quadloom, retopobench, agent-directed retopology, automated quad retopo
- **Common Symptoms**: manual retopology of AI meshes takes hours per character
- **Example Prompt**: Evaluate Agent-Directed Retopology (QuadLoom) with independent geometry verification.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Adopt QuadLoom (arXiv:2612.09587) architectural separation of planner, constructor, and deterministic critic.
- **Tradeoff**: Watch token consumption and fine-feature fidelity when automating retopology.
- **Verification**: Benchmark separated planner/constructor/critic retopology runs on reference meshes, logging quad ratio, feature preservation, and token/time cost.

### Separated Edge-Flow Planning vs Critic
- **Plain English**: Keeping the agent that plans clean wireframe flow completely separate from the independent geometry checker that grades it.
- **Aliases**: separated edge-flow planner critic, independent topology critic
- **Common Symptoms**: auto-retopo tool grades its own messy output as passing
- **Example Prompt**: Enforce Separated Edge-Flow Planning vs Critic so mesh builders never self-certify.
- **Owning Roles**: `technical_artist`, `character_artist`, `qa_lead`
- **Guidance**: Split topology planning, construction, and deterministic validation across independent roles/stages.
- **Tradeoff**: Prevents blind self-approval of broken poles or non-manifold edges.
- **Verification**: Feed a deliberately flawed n-gon mesh to the independent geometry critic and assert deterministic rejection independent of planner self-scores.

### Hard-Surface Sharp Edge Creasing
- **Plain English**: Locking sharp corners and beveled borders during simplification so walls, furniture, and blades stay razor-crisp.
- **Aliases**: hard-surface sharp creasing, architectural crease preservation, no pillowy edges
- **Common Symptoms**: retopology melted crisp building corners and sword edges into blobby clay
- **Example Prompt**: Preserve Hard-Surface Sharp Edge Creasing on architectural kits and metal props.
- **Owning Roles**: `technical_artist`, `environment_artist`
- **Guidance**: Preserve sharp edge flags (>=38-60 deg) and bevel chamfers; ban blind all-smooth remeshing on architecture.
- **Tradeoff**: Requires matching UV seam splits along sharp edges before normal baking.
- **Verification**: Inspect beveled hard-surface props under grazing specular light to verify weighted normals and sharp edge splits produce clean highlights without shading bloat.

### Modular Grid Pivot & Snap Alignment
- **Plain English**: Checking that every building piece shares exact floor-corner origins and grid dimensions so rooms snap flush.
- **Aliases**: modular grid pivot, snap alignment audit, kit seam alignment
- **Common Symptoms**: modular wall and floor tiles leave tiny cracks or fail to snap on grid
- **Example Prompt**: Audit Modular Grid Pivot & Snap Alignment across our environment kit pieces.
- **Owning Roles**: `environment_artist`, `level_designer`, `technical_artist`
- **Guidance**: Validate 0.25-4m grid increments, corner pivots, and >=10cm watertight wall thickness before kit acceptance.
- **Tradeoff**: Eliminates GI light leaks and manual per-piece hand nudging during level assembly.
- **Verification**: Snap adjacent modular walls, floors, and corners on the engine metric grid and assert zero hairline seams, z-fighting, or off-grid pivots.

### Non-Manifold / Open-Hole Detection
- **Plain English**: Scanning automatically for stray open gaps, overlapping double faces, or zero-area triangles before texturing.
- **Aliases**: open-hole detection, boundary edge audit, stray interior face check
- **Common Symptoms**: light leaks through tiny invisible pinholes in walls or clothing
- **Example Prompt**: Run Non-Manifold / Open-Hole Detection before baking or exporting assets.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Fail geometry QA on unintended boundary edges, duplicate verts, degenerate faces, or interior shells.
- **Tradeoff**: Fast automated check that catches invisible defects before expensive look-dev.
- **Verification**: Inject a deliberate open hole and triple-shared edge into a fixture mesh and assert the topology audit detects and reports exact face/edge indices.

### LOD Silhouette Retention
- **Plain English**: Measuring how faithfully simplified distance models preserve the original outline so transitions stay invisible to players.
- **Aliases**: lod silhouette retention, lod pop threshold, decimation silhouette audit
- **Common Symptoms**: distant objects visibly shrink or warp shape when switching detail levels
- **Example Prompt**: Measure LOD Silhouette Retention across LOD0 to LOD3 transitions.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Verify Hausdorff/silhouette error across LOD0->LOD3 transitions and enforce monotonic triangle reduction.
- **Tradeoff**: Balances aggressive polygon reduction against noticeable distance pop-in.
- **Verification**: Render LOD0 through LOD3 side-by-side at swap screen heights and assert silhouette pixel diff stays within threshold with >= 50% triangle reduction per tier.

### Triangle & Draw-Call Budget Audit
- **Plain English**: Checking each asset triangle count and material slot count against your target PC, console, web, or phone ceiling.
- **Aliases**: triangle budget audit, draw-call ceiling check, mesh platform budget
- **Common Symptoms**: too many heavy models and materials drag down frame rate on mobile
- **Example Prompt**: Run a Triangle & Draw-Call Budget Audit against our mobile and desktop ceilings.
- **Owning Roles**: `technical_artist`, `release_engineer`
- **Guidance**: Gate every asset against platform triangle, material-slot, and gltfpack optimization ceilings before merge.
- **Tradeoff**: Prevents single unbudgeted hero props from blowing scene frame times.
- **Verification**: Assert exported mesh triangle count, material slot count, and bone count stay strictly inside the target platform budget table.

### 14-Bit Quantization Settle Gap
- **Plain English**: Leaving a deliberate 4.6 mm breathing gap between separate building parts—and slightly embedding seated props—so 14-bit mesh compression never welds neighboring walls together or opens ugly hairline cracks.
- **Aliases**: 14 bit quantization settle gap, gltfpack vertex weld clearance, architecture settle rest solver
- **Common Symptoms**: exporting compressed 3D buildings fuses tight doors shut or cracks floor seams apart
- **Example Prompt**: Enforce a 14-Bit Quantization Settle Gap solver (>= 4.6 mm clearance and 1.2 mm prop embed) before running gltfpack compression.
- **Owning Roles**: `environment_artist`, `technical_artist`, `character_artist`
- **Guidance**: Separate adjacent architectural solids beyond gltfpack 14-bit grid snapping (>= 1.7 mm weld floor / 4.6 mm settle gap), seat resting props with 1.2 mm embed, pin full support chains during LOD reduction, and verify unit-length finite TANGENT accessors.
- **Tradeoff**: Adds a deterministic pre-export settle pass while eliminating non-manifold welded edges and floating quantized props.
- **Verification**: Compress a multi-part architecture fixture with 14-bit gltfpack and verify zero unintended cross-part welds and zero cracked contact seams.

## Texturing

### UV Fragmentation / Island Count
- **Plain English**: Counting how many tiny broken pieces a model texture map is chopped into—fewer, cleaner pieces make editing and compression vastly better.
- **Aliases**: uv fragmentation, uv island count, shattered uv shells
- **Common Symptoms**: AI texture looks like a shattered jigsaw puzzle that nobody can edit
- **Example Prompt**: Audit UV Fragmentation / Island Count and consolidate shattered AI UV charts.
- **Owning Roles**: `technical_artist`, `art_director`, `ai_pipeline_artist`
- **Guidance**: Penalize excessive micro-island UV fragmentation and require clean seam-guided unwraps (xatlas/SLIM/Blender).
- **Tradeoff**: Cleaner islands cut mipmap seam bleeding and make artist paintover feasible.
- **Verification**: Count UV chart islands per mesh and assert island count stays below category ceiling with zero microscopic 1-2 face confetti charts.

### UV Seam Continuity (AtlasField)
- **Plain English**: Checking that paint and lighting flow seamlessly across hidden UV cut lines so clothes and skin never show harsh stitch cracks.
- **Aliases**: uv seam continuity, atlasfield, editable textured geometry, seam bleed check
- **Common Symptoms**: visible bright or dark lines run across seams where texture islands meet
- **Example Prompt**: Evaluate UV Seam Continuity (AtlasField) across textured mesh boundaries.
- **Owning Roles**: `technical_artist`, `art_director`, `ai_pipeline_artist`
- **Guidance**: Audit seam boundary color/normal continuity and editability per AtlasField (arXiv:2612.08203).
- **Tradeoff**: Catches visible seam tears that look acceptable only from a single front preview angle.
- **Verification**: Sample pixel gradients across paired UV seam edges in rendered views and assert zero visible color or normal discontinuity along seams.

### Geodesic UV Distortion
- **Plain English**: Measuring how much a flat texture stretches or squishes when wrapped onto a 3D curve so patterns stay crisp and even.
- **Aliases**: geodesic uv distortion, uv stretch metric, angle area uv distortion
- **Common Symptoms**: patterned fabric stripes or logos stretch and warp weirdly on curved 3D parts
- **Example Prompt**: Measure Geodesic UV Distortion on curved outfits and character faces.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Measure area and angle UV stretch metrics and fail assets exceeding studio distortion ceilings.
- **Tradeoff**: Balances minimizing stretch against adding extra UV cut seams.
- **Verification**: Measure per-triangle UV area and angle stretch ratios across the unwrap and assert P95 distortion stays below category tolerance.

### Texel Density Calibration
- **Plain English**: Matching texture pixel sharpness per real-world centimeter across assets so everything in a room feels equally crisp.
- **Aliases**: texel density calibration, px per cm parity, uniform texture sharpness
- **Common Symptoms**: some props look razor-sharp while the table right next to them looks blurry
- **Example Prompt**: Run Texel Density Calibration across hero props and modular room walls.
- **Owning Roles**: `technical_artist`, `art_director`, `environment_artist`
- **Guidance**: Enforce consistent px/cm texel density per asset tier (hero vs modular architecture vs clutter).
- **Tradeoff**: Prevents jarring mix of blurry and razor-sharp props sitting side by side.
- **Verification**: Render a checker overlay across hero character and modular kit pieces and verify texel density stays within +/-10% of the target px/m spec.

### UV Overlap & Margin Packing
- **Plain English**: Checking that unique texture pieces never accidentally stack on top of each other and leave safe pixel padding for mipmaps.
- **Aliases**: uv overlap audit, uv margin packing, pixel padding bleed check
- **Common Symptoms**: colors from one part of a model bleed onto a completely different part at distance
- **Example Prompt**: Verify UV Overlap & Margin Packing with 4-16 px dilation margins.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Enforce zero unintended UV overlap on bake/lightmap channels and >=4-16 px island margins at target resolution.
- **Tradeoff**: Trades a small slice of UV fill ratio to eliminate distant mipmap color bleeding.
- **Verification**: Run automated UV bounds and island-intersection scans asserting 0 unintended overlaps, 100% [0,1] bounds, and >= 4 px bleed margin at target resolution.

### PBR Material Decomposition (Albedo/ORM)
- **Plain English**: Separating a surface cleanly into pure base paint, bump detail, roughness, and metalness so real game lights work properly.
- **Aliases**: pbr material decomposition, albedo orm decomposition, intrinsic material split
- **Common Symptoms**: AI painted shiny highlights and shadows directly onto the flat color image
- **Example Prompt**: Audit PBR Material Decomposition (Albedo/ORM) for clean channel separation.
- **Owning Roles**: `technical_artist`, `art_director`, `ai_pipeline_artist`
- **Guidance**: Verify clean separation of Albedo, Normal, and linear ORM channels with zero baked directional specular.
- **Tradeoff**: Ensures assets relight convincingly across noon, dusk, and indoor scenes.
- **Verification**: Inspect exported BaseColor, Normal, and packed ORM channels separately to verify linear/sRGB color spaces and zero baked highlights in BaseColor.

### Albedo Delighting / Baked-Shadow Removal
- **Plain English**: Stripping unwanted fixed shadows and highlights out of AI or photo textures so dynamic game lighting behaves naturally.
- **Aliases**: albedo delighting, baked-shadow removal, delight texture map
- **Common Symptoms**: character or prop has dark shadows stuck on one side even in bright light
- **Example Prompt**: Apply Albedo Delighting / Baked-Shadow Removal before baking final ORM sets.
- **Owning Roles**: `technical_artist`, `art_director`, `ai_pipeline_artist`
- **Guidance**: Run delighting pass and audit shadow-removal parity under opposite light directions before acceptance.
- **Tradeoff**: Over-aggressive delighting can flatten subtle intentional hand-painted warmth unless guided.
- **Verification**: Compare BaseColor luminance variance across sunlit vs shadowed regions of the source view and assert directional shadows are stripped cleanly.

### Relighting Consistency Audit
- **Plain English**: Testing a textured 3D asset under several different light moods (noon, sunset, cool indoor) to prove its materials hold up everywhere.
- **Aliases**: relighting consistency audit, shifted hdri relighting test, multi-light material test
- **Common Symptoms**: material looks okay in one studio light but breaks in sunset or night scenes
- **Example Prompt**: Run a Relighting Consistency Audit under three shifted HDRI environments.
- **Owning Roles**: `technical_artist`, `art_director`, `ai_pipeline_artist`
- **Guidance**: Render standardized turntable checks under >=3 shifted HDRI rigs and measure albedo/roughness stability.
- **Tradeoff**: Catches fake-baked highlights and broken roughness values before scene integration.
- **Verification**: Render the textured asset under 3 rotated neutral HDRIs (0/120/240 deg) and assert highlights move physically without frozen ghost shadows.

### Cage-Based Normal/AO Baking
- **Plain English**: Using an explicit projection envelope during detail baking so high-res details transfer cleanly with zero cross-part bleed.
- **Aliases**: cage-based baking, normal ao bake hygiene, skew-free normal bake
- **Common Symptoms**: baked normal maps have black seam lines or details projected onto the wrong limb
- **Example Prompt**: Configure Cage-Based Normal/AO Baking to eliminate projection bleed on tight parts.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Bake 16-bit MikkTSpace normals and AO using explicit cage/exploded groups with >=4 px dilation.
- **Tradeoff**: Adds a quick cage setup step that prevents hours of hand-painting bake fixes.
- **Verification**: Inspect baked normal and AO maps along beveled corners and close limbs to verify zero ray-miss projection streaks or cage skewing.

### Tangent-Space Seam Parity
- **Plain English**: Matching normal-map math and green-channel up/down orientation strictly between the 3D authoring tool and target game engine.
- **Aliases**: tangent-space seam parity, mikktspace parity, opengl directx normal parity
- **Common Symptoms**: bumps look inverted or show harsh lighting breaks between Blender and Unreal
- **Example Prompt**: Verify Tangent-Space Seam Parity and normal green-channel handedness for the target engine.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Verify MikkTSpace tangent basis and OpenGL (+Y) vs DirectX (-Y) normal channel convention per engine.
- **Tradeoff**: Eliminates inverted dents and lighting seams across DCC-to-engine exports.
- **Verification**: Inspect mirrored and UV-split normal seams inside the target engine (MikkTSpace) and assert zero inverted green-channel lighting flips.

### Trim Sheet & Decal Atlas Alignment
- **Plain English**: Mapping reusable building edges cleanly onto shared strip textures to maximize sharpness while slashing video memory.
- **Aliases**: trim sheet alignment, decal atlas alignment, shared trim uv mapping
- **Common Symptoms**: architectural trims look blurry or waste huge unique textures per wall
- **Example Prompt**: Check Trim Sheet & Decal Atlas Alignment across modular environment assets.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Validate trim UV strip alignment and DBuffer decal layering across modular architecture kits.
- **Tradeoff**: Maximizes visual crispness while slashing total scene VRAM consumption.
- **Verification**: Verify trim-band UVs snap cleanly to atlas strip coordinates with zero bleed into adjacent strips at mip levels 0 through 4.

### KTX2 BasisU Compression Split
- **Plain English**: Using high-precision GPU compression for delicate normal/ORM data and smaller high-ratio compression for color art.
- **Aliases**: ktx2 basisu split, uastc vs etc1s split, texture gpu compression
- **Common Symptoms**: compressed normal maps turned blocky or mobile VRAM exploded
- **Example Prompt**: Configure KTX2 BasisU Compression Split using UASTC for normals and ETC1S for albedo.
- **Owning Roles**: `technical_artist`, `release_engineer`
- **Guidance**: Split KTX2 UASTC (normals/ORM/UI) vs ETC1S (albedo) and obey Unity glTFast 6.2 gltfpack preset rules.
- **Tradeoff**: Shrinks download and VRAM footprint without introducing normal-map block artifacts.
- **Verification**: Inspect exported KTX2 texture headers to verify ETC1S is used for color maps and UASTC for normal/ORM maps with valid mipmaps.

### sRGB [30-240] PBR Albedo Range
- **Plain English**: Keeping paint brightness inside realistic physical bounds so shadows keep readable folds and sunlight never clips flat white.
- **Aliases**: srgb 30-240 albedo range, pbr albedo legality, no pure black or white albedo
- **Common Symptoms**: dark fabrics look like flat black voids and white shirts clip blindly in sun
- **Example Prompt**: Audit textures against the sRGB [30-240] PBR Albedo Range using visual_pipeline.py.
- **Owning Roles**: `art_director`, `technical_artist`
- **Guidance**: Gate albedo textures via visual_pipeline.py audit-image --check-pbr-albedo against [30-240 sRGB].
- **Tradeoff**: Prevents crushed shadow blobs and runaway GI bounce saturation.
- **Verification**: Compute pixel histogram over dielectric BaseColor textures and assert 99% of pixels lie within physical [30, 240] sRGB bounds.

### Texture Streaming Mip Budget
- **Plain English**: Budgeting total texture memory and mip-level streaming pools so close-up hero art stays sharp without blowing RAM caps.
- **Aliases**: texture streaming mip budget, vram texture pool, mip streaming audit
- **Common Symptoms**: textures stay stuck blurry or mobile devices crash from running out of memory
- **Example Prompt**: Verify Texture Streaming Mip Budget fits within mobile and desktop VRAM caps.
- **Owning Roles**: `technical_artist`, `release_engineer`
- **Guidance**: Verify power-of-two dimensions, full mip chains, and per-scene texture VRAM ceilings across target tiers.
- **Tradeoff**: Prevents sudden blurry mip thrashing and mobile out-of-memory crashes.
- **Verification**: Measure total mip-resident texture VRAM in a populated scene and verify streaming stays inside the target platform memory ceiling without blurry lockups.

## Rigging

### Cross-Skeleton Joint Correspondence
- **Plain English**: Matching every bone in one character skeleton cleanly to its true partner in another skeleton so shared animations transfer accurately.
- **Aliases**: joint correspondence, cross-skeleton correspondence, retarget bone map
- **Common Symptoms**: animations retargeted onto a new character bend elbows or wrists backwards
- **Example Prompt**: Verify Cross-Skeleton Joint Correspondence before batch animation retargeting.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Validate canonical 56+8 / Humanoid bone mapping tables and joint axes before batch retargeting.
- **Tradeoff**: Eliminates twisted wrists, inverted knees, and broken shoulder retargets.
- **Verification**: Validate every exported bone against the canonical 56+8 skeleton mapping table and assert zero missing required humanoid joints or mismatched hierarchy parents.

### Neutral Bind Pose (45 deg A-Pose)
- **Plain English**: Building and rigging characters with arms relaxed halfway down (A-Pose) so both raising arms and resting arms bend cleanly.
- **Aliases**: neutral bind pose, 45 degree a-pose, bind pose standardization
- **Common Symptoms**: arms pinch horribly at the shoulders when lowered to the character sides
- **Example Prompt**: Standardize character rigging on a Neutral Bind Pose (45 deg A-Pose).
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Standardize humanoid rigging on symmetric 45-degree A-Pose with clean zeroed rest transforms.
- **Tradeoff**: Splits shoulder deformation range evenly between arms-down idle and arms-up reach.
- **Verification**: Measure left/right clavicle and upper-arm bind angles in rest pose and assert symmetrical 45-degree A-pose with applied unit transforms.

### Forearm & Shoulder Twist Distribution
- **Plain English**: Spreading forearm and upper-arm rotation smoothly across helper twist bones so wrists and sleeves never pinch flat.
- **Aliases**: forearm twist distribution, shoulder twist bones, candy-wrapper twist fix
- **Common Symptoms**: wrists collapse into a pinched candy-wrapper when turning a hand palm-up
- **Example Prompt**: Verify Forearm & Shoulder Twist Distribution using sibling twist bones.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Require sibling twist bones (canonical 56+8 rig) distributing 50-75% axial twist smoothly along limbs.
- **Tradeoff**: Adds 8 cheap sibling bones while permanently curing candy-wrapper wrist collapse.
- **Verification**: Rotate wrist 150 degrees and inspect forearm twist-bone weight gradients to confirm smooth distribution with zero candy-wrapper wrist collapse.

### Corrective Blendshapes (PSD / RBF)
- **Plain English**: Automatic sculpted mini-fixes that blend in smoothly whenever a joint bends sharply, keeping anatomy and armor crisp.
- **Aliases**: corrective blendshapes, psd correctives, rbf pose driver
- **Common Symptoms**: shoulders or hips dent inward awkwardly during extreme poses
- **Example Prompt**: Add Corrective Blendshapes (PSD / RBF) to preserve shoulder and hip volume under extreme bends.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Drive sculpted PSD/RBF corrective shapes from joint twist/swing angles on hero characters where budget allows.
- **Tradeoff**: Adds modest GPU morph cost on hero LOD0 while delivering AAA deformation polish.
- **Verification**: Drive shoulder-raise and knee-bend poses to extremes and verify RBF corrective shapes activate smoothly without popping or volume inversion.

### 4-Bone LBS Weight Cap & Normalization
- **Plain English**: Limiting every point on a character skin to at most 4 influencing bones summing to exactly 100% so real-time engines deform cleanly.
- **Aliases**: 4-bone lbs weight cap, skin weight normalization, max 4 influences
- **Common Symptoms**: vertices spike or explode in-engine even though they looked fine in Blender
- **Example Prompt**: Audit 4-Bone LBS Weight Cap & Normalization using scripts/rig_pipeline.py validate.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Enforce <=4 normalized bone weights per vertex with zero NaN/unweighted verts via scripts/rig_pipeline.py validate.
- **Tradeoff**: Matches standard real-time GPU skinning limits across Unity, Godot, Unreal, and WebGL.
- **Verification**: Audit vertex skin weights on exported meshes and assert max_influences <= 4 and |sum(weights) - 1.0| <= 1e-4 on 100% of skinned vertices.

### Extreme Range-of-Motion (ROM) Stress Test
- **Plain English**: Putting every rigged character through a demanding workout of crouches, reaches, twists, and squats to catch deformation flaws early.
- **Aliases**: extreme rom stress test, rom deformation audit, pose stress test
- **Common Symptoms**: character looked fine standing still but broke when crouching or waving
- **Example Prompt**: Run an Extreme Range-of-Motion (ROM) Stress Test before approving this rig.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Render automated multi-pose ROM stress sheets (crouch, overhead reach, twist, sit) before rigging sign-off.
- **Tradeoff**: Reveals hidden skinning spikes and garment clipping before animation production starts.
- **Verification**: Scrub the rigged character through T-pose, crouch, high-kick, overhead reach, and twist stress frames and inspect multi-angle renders for tears or collapses.

### Garment Poke-Through / Clipping Audit
- **Plain English**: Checking layered outfits across extreme poses and hiding covered body faces so skin never pokes out through fabric.
- **Aliases**: garment poke-through audit, clothing clipping check, pose poke-through
- **Common Symptoms**: skin pokes straight through shirts or skirts or sleeves while animating
- **Example Prompt**: Run a Garment Poke-Through / Clipping Audit across extreme locomotion poses.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Transfer skin weights cleanly, mask covered body faces, and verify zero poke-through across ROM poses.
- **Tradeoff**: Eliminates jarring skin-through-cloth flashes during animations and cutscenes.
- **Verification**: Run pose-aware body-vs-garment clearance checks across locomotion and crouch frames and assert zero visible base-body poke-through.

### Modular Seam Weld / Crack Check
- **Plain English**: Verifying that interchangeable heads, outfits, and limbs share identical boundary rings, normals, and skin weights at seams.
- **Aliases**: modular seam weld check, neck wrist seam crack, swappable part seam
- **Common Symptoms**: swappable heads or gloves or outfits show a glowing gap or dark crease at the joint
- **Example Prompt**: Run Modular Seam Weld / Crack Check across swappable head and outfit boundaries.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Audit modular boundary vertex/normal/weight parity against locked seam contracts across extreme poses.
- **Tradeoff**: Prevents neck and wrist cracks when players mix and match modular wardrobe pieces.
- **Verification**: Assemble modular head, torso, hand, and boot meshes in-pose and verify boundary ring vertices share identical transforms and normals with zero cracks.

### Rigid Hardware Warp Prevention
- **Plain English**: Assigning solid metal pieces 100% to a single bone so clasps, buttons, and plates stay rigid instead of bending like taffy.
- **Aliases**: rigid hardware warp prevention, armor buckle stretch fix, rigid prop weights
- **Common Symptoms**: metal belt buckles or armor plates or jewelry stretch like rubber when moving
- **Example Prompt**: Apply Rigid Hardware Warp Prevention so buckles and badges stay solid during motion.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Assign hard accessories single-bone rigid weights or bone sockets; ban smooth multi-bone falloff on metal.
- **Tradeoff**: Prevents rubbery warping on metal clasps, buttons, and holsters.
- **Verification**: Pose strapped buckles, badges, and armor plates across extreme bends and assert rigid-element dihedral stretch stays <= 1%.

### Automated Skin Weighting (SkinTokens/UniRig)
- **Plain English**: Using commercial-safe open AI rigging models (MIT SkinTokens/UniRig in safe .safetensors format) as a fast starting point before QA.
- **Aliases**: skintokens, unirig, automated skin weighting, ai auto-rigging
- **Common Symptoms**: hand-painting skin weights for dozens of characters is a huge bottleneck
- **Example Prompt**: Run Automated Skin Weighting (SkinTokens/UniRig) using .safetensors weights followed by ROM QA.
- **Owning Roles**: `technical_animator`, `ai_pipeline_artist`, `character_artist`
- **Guidance**: Run MIT SkinTokens/UniRig (.safetensors only) followed by deterministic 4-bone normalization and ROM checks.
- **Tradeoff**: Accelerates initial skinning while still requiring deterministic weight hygiene and ROM checks.
- **Verification**: Verify auto-weighted outputs originate strictly from .safetensors weights and pass full 4-bone normalization and ROM deformation gates.

### Facial FACS / ARKit 52 Rig Contract
- **Plain English**: Standardizing facial blendshape names and symmetry so dialogue tools, lip-sync, and emotion presets work across every character.
- **Aliases**: facs rig contract, arkit 52 blendshapes, facial expression contract
- **Common Symptoms**: lip-sync or dialogue expressions fail to move eyebrows or eyelids or lips cleanly
- **Example Prompt**: Validate the Facial FACS / ARKit 52 Rig Contract for blink and lip-sync parity.
- **Owning Roles**: `character_artist`, `technical_animator`, `voice_director`
- **Guidance**: Validate required ARKit 52 / FACS shape-key naming, non-clipping blinks, and clean left/right split parity.
- **Tradeoff**: Allows universal dialogue/viseme animation sharing across every character cast member.
- **Verification**: Assert all 52 canonical ARKit blendshape channels exist with expected names, non-zero deltas, and clean symmetric Left/Right splits.

### Dual-Quaternion vs LBS Deformation Tradeoff
- **Plain English**: Choosing between fast standard engine skinning (LBS + twist bones) and volume-preserving skinning (DQS) per target platform budget.
- **Aliases**: dual-quaternion vs lbs, dqs vs lbs skinning, volume-preserving skinning
- **Common Symptoms**: tight limb twists lose volume or joints bulge awkwardly during bends
- **Example Prompt**: Evaluate Dual-Quaternion vs LBS Deformation Tradeoff for our hero character rig.
- **Owning Roles**: `technical_animator`, `technical_artist`
- **Guidance**: Default to 4-bone LBS + 8 sibling twist bones for cross-engine parity; use DQS/correctives only where profiled.
- **Tradeoff**: DQS preserves twist volume but can bulge hinges and costs more shader ALU than LBS.
- **Verification**: Compare elbow/shoulder volume retention and GPU skinning cost between LBS + twist bones and DQS on target hardware profiles.

### Creature Non-Humanoid Articulation Rig
- **Plain English**: Designing custom skeleton layouts for creatures, wings, and tails instead of forcing them onto a human skeleton template.
- **Aliases**: creature articulation rig, quadruped rig, non-humanoid skeleton
- **Common Symptoms**: four-legged creatures or wings or tails break humanoid auto-riggers
- **Example Prompt**: Benchmark Creature Non-Humanoid Articulation Rig correspondence and limb balance.
- **Owning Roles**: `technical_animator`, `character_artist`
- **Guidance**: Benchmark creature rigs separately in the 6-category 3D suite checking spine arcs, hock joints, and ground contact.
- **Tradeoff**: Prevents forcing quadrupeds or winged creatures through mismatched humanoid rigs.
- **Verification**: Verify quadruped/winged creature limbs have clean pole targets, non-flipping IK chains, and zero skin-weight bleed across adjacent limbs.

### ACL Skeletal Compression Fidelity
- **Plain English**: Shrinking animation memory cleanly using modern curve compression without introducing jittery hands or sliding feet.
- **Aliases**: acl skeletal compression, animation compression audit, bone jitter compression
- **Common Symptoms**: compressed animations make hands shake or feet drift off the floor
- **Example Prompt**: Verify ACL Skeletal Compression Fidelity keeps planted foot and hand drift <= 1 cm.
- **Owning Roles**: `technical_animator`, `gameplay_animator`
- **Guidance**: Audit ACL compression error tolerances keeping end-effector drift <=1 cm on hands and planted feet.
- **Tradeoff**: Slashes animation RAM footprint while guarding against end-effector jitter.
- **Verification**: Compare compressed ACL clip joint transforms against uncompressed keyframes and assert max end-effector position error stays <= 1 mm.

## Animation

### Foot Contact Locking
- **Plain English**: Pinning a character supporting foot firmly to the floor during stance phases so weight feels solid and grounded.
- **Aliases**: foot contact locking, planted foot lock, contact lock constraint
- **Common Symptoms**: planted feet wobble or slide slightly during walk and idle clips
- **Example Prompt**: Enable Foot Contact Locking during walk and turn stance phases.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Detect stance contact phases and enforce foot-lock IK constraints keeping planted slide <=1 cm.
- **Tradeoff**: Requires clean stance-curve metadata so feet release smoothly at lift-off.
- **Verification**: Measure stance-phase foot world translation while grounded and assert lock error stays <= 1 cm across idle, walk, and run cycles.

### Foot Skating / Sliding Threshold (<= 1 cm)
- **Plain English**: Measuring how far a planted foot slips across the ground—requiring under 1 centimeter so running and turning feel rock-solid.
- **Aliases**: foot skating threshold, foot slide metric, 1cm foot slide gate, foot skating
- **Common Symptoms**: character looks like they are moonwalking or ice skating across the floor
- **Example Prompt**: Audit locomotion clips against the Foot Skating / Sliding Threshold (<= 1 cm).
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Gate locomotion clips and blendspaces against <=1 cm planted-foot horizontal slip in automated rig checks.
- **Tradeoff**: Quantitative foot-slide check catches subtle floatiness immediately in CI.
- **Verification**: Run automated stance-interval foot-slide extraction on exported clips and fail any clip exceeding 1.0 cm horizontal drift during plant frames.

### Ground Penetration Detection
- **Plain English**: Checking automatically that feet, knees, and props never dip below the ground plane during walks, crouches, or falls.
- **Aliases**: ground penetration detection, foot floor clipping, sink-through floor check
- **Common Symptoms**: toes or heels sink underneath the floor or stairs during animation
- **Example Prompt**: Run Ground Penetration Detection on generated and retargeted animations.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Measure vertical foot/mesh clearance against ground plane across all animation frames and flag <0 penetration.
- **Tradeoff**: Catches floor clipping across uneven stairs and retargeted character heights.
- **Verification**: Sample foot and toe bone world-Y heights across every locomotion frame and assert zero frames penetrate below ground plane y = 0 beyond tolerance.

### Root-Motion Drift Audit
- **Plain English**: Checking that in-place loops stay centered and root-motion clips travel the exact intended distance with zero sideways creep.
- **Aliases**: root-motion drift audit, animation drift check, loop root drift
- **Common Symptoms**: looping animations slowly drift sideways or forward out of alignment
- **Example Prompt**: Run Root-Motion Drift Audit on looping locomotion and combat clips.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Compare start/end root deltas on looping clips and match root-motion velocity against locomotion tuning tables.
- **Tradeoff**: Prevents subtle sideways creep during long sprints or looped idles.
- **Verification**: Integrate root-motion delta over a full forward loop and assert lateral/vertical unintended drift stays <= 2 mm with clean loop closure.

### Motion Warping & Target Alignment
- **Plain English**: Gently stretching or compressing an animation trajectory in real time so hands and feet land squarely on doors, chairs, or ledges.
- **Aliases**: motion warping, target alignment warp, vault grab alignment
- **Common Symptoms**: character grabs empty air a foot short of a ledge or chair or interaction target
- **Example Prompt**: Use Motion Warping & Target Alignment for chair sitting and ledge mantling.
- **Owning Roles**: `gameplay_animator`, `game_programmer`
- **Guidance**: Warp root translation/rotation smoothly across bounded sync windows without violating max stride speed limits.
- **Tradeoff**: Over-stretching warp distances looks skatey unless bounded to tight entry zones.
- **Verification**: Trigger vault, mantle, and finisher warps from varied approach distances and verify hands/feet land accurately on target contact anchors.

### Trajectory Alignment Error
- **Plain English**: Measuring how closely the animated body path matches the player intended steering curve without feeling floaty or laggy.
- **Aliases**: trajectory alignment error, path following error, locomotion path drift
- **Common Symptoms**: character turns sluggishly wide of where the player steered
- **Example Prompt**: Measure Trajectory Alignment Error during sharp player turns and stops.
- **Owning Roles**: `gameplay_animator`, `systems_designer`
- **Guidance**: Track predicted vs actual character path error across sharp turns and stop-start sprints.
- **Tradeoff**: Balances naturalistic momentum against crisp player control responsiveness.
- **Verification**: Compare actual character root velocity vector against requested movement trajectory across sharp 90- and 180-degree turns and assert bounded phase lag.

### Inertialization Blend Transitions
- **Plain English**: A smooth mathematical handoff between animations that avoids blurry double-blending and cuts CPU cost on fast combat transitions.
- **Aliases**: inertialization, inertialization blend, instant pose transition
- **Common Symptoms**: switching rapidly between animations looks muddy or doubles up limbs
- **Example Prompt**: Use Inertialization Blend Transitions for snappy combat and locomotion switches.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Use inertialization for rapid locomotion/combat switches with bounded blend durations (0.10-0.25 s).
- **Tradeoff**: Cuts CPU evaluation cost in half during transitions compared to dual-tree crossfades.
- **Verification**: Interrupt locomotion and attack states mid-frame under inertialization blending and verify zero velocity spikes, pops, or knee flips.

### Physical Plausibility & Force Evaluation (ManyBody)
- **Plain English**: Evaluating generated motions against real body proportions, balance, gravity, and ground forces so movement looks physically believable.
- **Aliases**: manybody, physical plausibility animation, force balance evaluation
- **Common Symptoms**: AI-generated animations lean at impossible angles or defy gravity
- **Example Prompt**: Evaluate generated locomotion with Physical Plausibility & Force Evaluation (ManyBody).
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Score generated locomotion/action clips for physical balance, contact forces, and penetration per ManyBody (arXiv:2612.00865).
- **Tradeoff**: Catches floaty or off-balance AI motions before shipping into AnimGraphs.
- **Verification**: Evaluate center-of-mass support, momentum conservation, and contact timing against ManyBody plausibility metrics on generated clips.

### Proportion-Aware Motion Retargeting
- **Plain English**: Adjusting stride length, hip height, and IK targets for each character height and limb ratio so shared animations look bespoke.
- **Aliases**: proportion-aware retargeting, tall-to-short retargeting, stride scale retarget
- **Common Symptoms**: retargeting an adult walk onto a shorter character makes feet float or cross
- **Example Prompt**: Apply Proportion-Aware Motion Retargeting across tall and short cast members.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Scale root translation by leg-length ratio and solve foot/hand IK targets post-retarget.
- **Tradeoff**: Eliminates hovering feet and crossing knees when sharing clips across body heights.
- **Verification**: Retarget a reference locomotion clip onto tall and short character skeletons and assert zero foot floating, floor sinking, or arm self-intersection.

### Loop Boundary Pop / Hitch Detection
- **Plain English**: Checking that the very last frame of a looping clip flows smoothly into frame one in position and velocity with zero jerk.
- **Aliases**: loop boundary pop, animation seam hitch, cycle pop check
- **Common Symptoms**: walking or idle animation visibly snaps once every second when it repeats
- **Example Prompt**: Run Loop Boundary Pop / Hitch Detection on every idle and walk cycle.
- **Owning Roles**: `gameplay_animator`, `technical_animator`
- **Guidance**: Assert position and velocity continuity across loop wrap-around frames in headless Blender/engine checks.
- **Tradeoff**: Catches jarring single-frame loop pops automatically before export.
- **Verification**: Measure joint pose and angular velocity delta between last and first frame of every looping clip and assert seamless continuity below threshold.

### Combat AnimNotify Frame Parity
- **Plain English**: Confirming that attack hitboxes, hitstop, sparks, and foley sounds fire on the exact millisecond the limb visibly connects.
- **Aliases**: animnotify frame parity, combat frame sync, hitbox animation sync
- **Common Symptoms**: sword hit or footstep sound fires noticeably before or after the visual contact
- **Example Prompt**: Check Combat AnimNotify Frame Parity against our 3Cs frame-data table.
- **Owning Roles**: `gameplay_animator`, `systems_designer`
- **Guidance**: Verify AnimNotify timestamps match designer 3Cs startup/active/recovery tables within <=1 tick.
- **Tradeoff**: Keeps combat impacts, VFX sparks, and foley locked tight to visual frames.
- **Verification**: Verify hit-box enable/disable, VFX spawn, and SFX AnimNotify timestamps align within +/-1 frame of the visual weapon impact pose.

### Viseme & Lip-Sync Timing (BT.1359-1)
- **Plain English**: Keeping mouth shapes tightly aligned to voice audio within human perceptual tolerance so dialogue feels alive, not badly dubbed.
- **Aliases**: viseme lip-sync timing, bt.1359-1 lip sync, mouth sync tolerance
- **Common Symptoms**: character mouth moves noticeably out of sync with spoken words
- **Example Prompt**: Verify Viseme & Lip-Sync Timing (BT.1359-1) across localized voice clips.
- **Owning Roles**: `gameplay_animator`, `voice_director`
- **Guidance**: Enforce ITU-R BT.1359-1 audio-visual lip-sync tolerance (-45 ms to +125 ms) via Rhubarb/Audio2Face checks.
- **Tradeoff**: Prevents uncanny out-of-sync dialogue during close-up conversations.
- **Verification**: Measure audio-to-viseme offset across dialogue lines and assert synchronization stays inside ITU-R BT.1359-1 (-125 ms to +45 ms) perceptibility bounds.

### Ragdoll-to-Animation Recovery
- **Plain English**: Blending smoothly from a limp physics tumble into a natural face-up or face-down stand-up animation.
- **Aliases**: ragdoll recovery, get-up pose blend, physics-to-anim recovery
- **Common Symptoms**: knocked-down character snaps upright instantly or twists into a pretzel
- **Example Prompt**: Implement Ragdoll-to-Animation Recovery choosing face-up vs face-down get-up clips.
- **Owning Roles**: `gameplay_animator`, `technical_animator`, `game_programmer`
- **Guidance**: Select face-up/face-down get-up clip from pelvis orientation, snapshot ragdoll pose, and blend over 0.25-0.40 s.
- **Tradeoff**: Eliminates jarring upright snaps or tangled limbs after knockdowns.
- **Verification**: Drop a character into physics ragdoll on uneven terrain and trigger get-up blend; verify smooth spine orientation match with zero snap-flips.

### Cloth & Secondary Motion Stability
- **Plain English**: Adding damping caps and teleport resets to flowing cloth and hair so sudden cuts never launch ribbons across the room.
- **Aliases**: cloth stability, secondary motion damping, spring-bone teleport reset
- **Common Symptoms**: skirts or hair explode wildly when the character teleports or spins fast
- **Example Prompt**: Verify Cloth & Secondary Motion Stability across teleports and 180-degree spin bursts.
- **Owning Roles**: `technical_animator`, `gameplay_animator`
- **Guidance**: Clamp per-frame velocity impulses, run ResetDynamics on teleports, and test rapid 180-degree spin bursts.
- **Tradeoff**: Stops flowing hair and skirts from exploding during camera cuts or fast turns.
- **Verification**: Trigger hard camera cuts, instant teleports, and rapid 360-degree spins to confirm ResetDynamics prevents cloth/hair explosions or NaN vertices.

## Procedural generation

### Wave Function Collapse (WFC) Constraint Solver
- **Plain English**: Solving tile-by-tile layout rules with deterministic seeds so generated structures always fit cleanly together.
- **Aliases**: wfc constraint solver, procedural wfc, tile adjacency solver
- **Common Symptoms**: procedural rooms connect mismatched walls or dead-end corridors
- **Example Prompt**: Implement Wave Function Collapse (WFC) Constraint Solver with 1000-seed reachability checks.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `level_designer`, `environment_artist`
- **Guidance**: Implement deterministic WFC solver with adjacency validation, backtracking, and 1,000-seed solvability sweeps.
- **Tradeoff**: Over-constrained tilesets backtrack frequently unless adjacency rules are verified.
- **Verification**: Run deterministic WFC generation across 100 fixed seeds and assert 100% valid adjacency rules with zero mismatched tile connectors.

### Constraint Propagation & Contradiction Backtrack
- **Plain English**: Automatically rolling back impossible layout choices during generation instead of leaving broken holes or silent fallbacks.
- **Aliases**: constraint propagation, contradiction backtrack, pcg solver backtrack
- **Common Symptoms**: procedural generator crashes or leaves ugly empty holes when rules clash
- **Example Prompt**: Verify Constraint Propagation & Contradiction Backtrack fails closed rather than dropping empty rooms.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `level_designer`
- **Guidance**: Track constraint propagation stacks and backtrack cleanly; return explicit FAIL rather than silent placeholders.
- **Tradeoff**: Bounded backtracking keeps generation time predictable while banning silent fallbacks.
- **Verification**: Feed tight high-constraint tile sets to the solver and verify contradiction backtracking terminates cleanly within step limits without infinite loops.

### Biome Transition Blending
- **Plain English**: Softly blending terrain textures, props, lighting, and foliage across neighboring zones so the world feels organic.
- **Aliases**: biome transition blending, biome edge blend, world boundary blend
- **Common Symptoms**: forest abruptly cuts off in a harsh straight line into desert or town
- **Example Prompt**: Tune Biome Transition Blending across terrain splats, foliage scatter, and lighting scripts.
- **Owning Roles**: `environment_artist`, `gameplay_ai_pcg_engineer`, `level_designer`
- **Guidance**: Drive biome borders with noise-perturbed weights, shared transition props, and consistent lighting gradients.
- **Tradeoff**: Adds transition buffer strips while eliminating artificial straight biome seams.
- **Verification**: Walk across every generated biome border pair and verify smooth terrain height, splat-weight, and foliage density transitions with zero hard seams.

### Cross-Build Seed Stability
- **Plain English**: Guaranteeing that entering the same seed builds the exact same layout reliably across runs and platforms.
- **Aliases**: cross-build seed stability, deterministic pcg seed, seed regression check
- **Common Symptoms**: the exact same world seed builds a completely different map after a patch
- **Example Prompt**: Test Cross-Build Seed Stability with isolated deterministic PRNG streams.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `game_programmer`
- **Guidance**: Use isolated deterministic PRNG streams per subsystem and test seed hashes across builds.
- **Tradeoff**: Adding new scatter passes requires dedicated sub-streams so existing seeds stay stable.
- **Verification**: Generate world hashes for 20 fixed seeds across two clean process runs and assert bit-identical layouts and entity placements.

### Level Connectivity & Reachability Graph
- **Plain English**: Running an automatic map-walk check on every generated level to prove players can reach every required room and exit.
- **Aliases**: level connectivity graph, reachability graph, pcg flood-fill check
- **Common Symptoms**: randomly generated dungeon sealed off the boss room or exit door
- **Example Prompt**: Validate Level Connectivity & Reachability Graph from spawn to every key and exit.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `level_designer`
- **Guidance**: Run BFS/NavMesh reachability from player spawn to every objective and key item via audit-pcg.
- **Tradeoff**: Eliminates unwinnable blocked seeds before players ever encounter them.
- **Verification**: Run BFS/DFS over the generated room/nav graph from spawn and assert 100% of required objectives and exits are reachable.

### 1,000-Seed Solvability Sweep
- **Plain English**: Automatically generating and verifying 1,000 different random seeds in seconds to stamp out rare broken layouts.
- **Aliases**: 1000-seed solvability sweep, thousand seed sweep, batch pcg soak
- **Common Symptoms**: one rare random seed out of hundreds creates an unwinnable softlock
- **Example Prompt**: Run a 1,000-Seed Solvability Sweep in CI whenever procedural rules change.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `autonomous_qa_engineer`
- **Guidance**: Run >=1,000-seed headless solvability and pacing sweeps in CI whenever PCG rules change.
- **Tradeoff**: Catches rare 0.1% seed softlocks automatically in headless verification.
- **Verification**: Execute a headless 1,000-seed sweep asserting 100% reachability, valid key-before-lock ordering, and zero crash/timeout seeds.

### World Partition & Data Layers Automation
- **Plain English**: Organizing large open worlds into automatic streaming grid cells and toggleable layers (day/night, quest states) managed cleanly.
- **Aliases**: world partition automation, ue59 data layers, streaming cell automation, world partition
- **Common Symptoms**: huge open levels lag the editor or load wrong seasonal/quest props
- **Example Prompt**: Automate UE 5.9 World Partition & Data Layers with streaming-seam verification.
- **Owning Roles**: `engine_harness_engineer`, `level_designer`, `environment_artist`
- **Guidance**: Automate UE 5.9 World Partition cells and Data Layers via scoped MCP/Python with streaming-seam audits.
- **Tradeoff**: Requires careful cell-size and HLOD budgeting to prevent streaming hitches.
- **Verification**: Toggle Data Layers and stream cells via automated harness scripts and assert expected actors load/unload cleanly without orphaned references.

### Spatial Revisit Consistency (Nostos)
- **Plain English**: Verifying that when a player leaves an area and comes back later, landmarks, doors, and placed items stay faithfully consistent.
- **Aliases**: nostos, spatial revisit consistency, world revisit consistency, revisit drift
- **Common Symptoms**: returning to a room or street I visited earlier looks changed or broken
- **Example Prompt**: Audit Spatial Revisit Consistency (Nostos) across world streaming seams and revisits.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `level_designer`, `autonomous_qa_engineer`
- **Guidance**: Audit revisited area landmarks, object persistence, and visual hashes per Nostos (arXiv:2612.04759).
- **Tradeoff**: Catches streaming-unload bugs that reset or morph previously explored areas.
- **Verification**: Visit landmark A, travel across streaming distance to B, return to A, and assert landmark geometry, state, and persistent objects match pre-departure snapshot.

### Streaming Seam & Pop-In Audit
- **Plain English**: Testing world-chunk loading borders so distant landmarks fade in smoothly ahead of the player with zero frame hitches.
- **Aliases**: streaming seam audit, world pop-in check, cell boundary hitch
- **Common Symptoms**: buildings pop into thin air or the game freezes when crossing a street boundary
- **Example Prompt**: Run a Streaming Seam & Pop-In Audit across neighboring World Partition boundaries.
- **Owning Roles**: `environment_artist`, `technical_artist`, `level_designer`
- **Guidance**: Verify HLOD proxy transitions, pre-load margins, and frame-time spikes across every zone border.
- **Tradeoff**: Eliminates jarring pop-in and boundary hitches in open worlds.
- **Verification**: Sprint continuously across cell boundaries while recording frametimes and screenshots to confirm zero terrain cracks, hitch spikes, or sudden pop-in.

### NavMesh Island Orphan Detection
- **Plain English**: Detecting tiny disconnected islands of walkable floor where enemies or pickups could spawn unreachable.
- **Aliases**: navmesh island orphan, disconnected navmesh island, stranded ai check
- **Common Symptoms**: NPCs spawn on tiny isolated walkable patches with no way out
- **Example Prompt**: Run NavMesh Island Orphan Detection across generated levels before spawn placement.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `level_designer`
- **Guidance**: Scan NavMesh connected components and reject objectives, pickups, or spawns on disconnected islands.
- **Tradeoff**: Prevents unreachable loot and stranded enemies on tiny isolated geometry ledges.
- **Verification**: Extract connected NavMesh polygons after generation and assert zero playable objectives, chests, or spawn points sit on disconnected nav islands.

### Poisson-Disc Environmental Scattering
- **Plain English**: Spacing trees, rocks, and flowers with natural minimum breathing room so worlds look organic instead of clumpy or grid-like.
- **Aliases**: poisson-disc scattering, blue-noise prop scatter, natural foliage spacing
- **Common Symptoms**: randomly scattered trees and rocks clump unnaturally or overlap each other
- **Example Prompt**: Use Poisson-Disc Environmental Scattering filtered by slope and path masks.
- **Owning Roles**: `environment_artist`, `gameplay_ai_pcg_engineer`
- **Guidance**: Use seeded Poisson-disc sampling filtered by slope, height, and walkable path exclusion masks.
- **Tradeoff**: Produces natural organic spacing while guaranteeing zero prop overlaps on pathways.
- **Verification**: Measure minimum pairwise distance across scattered props/trees and assert zero radius violations and zero placement inside playable paths.

### Graph Grammar Mission/Room Pacing
- **Plain English**: Generating the story and challenge flow first (intro, puzzle, breather, climax) before laying out physical rooms.
- **Aliases**: graph grammar pacing, dormans graph grammar, procedural pacing graph
- **Common Symptoms**: generated levels feel like aimless mazes with no tension curve
- **Example Prompt**: Apply Graph Grammar Mission/Room Pacing before placing physical dungeon geometry.
- **Owning Roles**: `level_designer`, `gameplay_ai_pcg_engineer`, `systems_designer`
- **Guidance**: Separate abstract mission/pacing graph generation from physical room geometry instantiation.
- **Tradeoff**: Guarantees Kishotenketsu pacing arcs even in procedurally generated worlds.
- **Verification**: Validate generated mission graphs against Kishotenketsu pacing constraints (intro, twist, climax, breather) across 100 sampled seeds.

### Procedural Dead-End & Key-Gating Check
- **Plain English**: Verifying mathematically that every key or required ability is reachable BEFORE the gate that requires it.
- **Aliases**: key-gating check, procedural lock-and-key validation, unwinnable key check
- **Common Symptoms**: key spawned behind the exact locked door it is supposed to open
- **Example Prompt**: Run Procedural Dead-End & Key-Gating Check on every procedural dungeon seed.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `level_designer`
- **Guidance**: Run ordered lock-and-key progression graph verification across all generated seeds.
- **Tradeoff**: Guarantees mathematically solvable progression chains across all generated maps.
- **Verification**: Simulate progression order on generated dungeon graphs and assert zero circular key-door softlocks or unreachable required switches.

### PCG Silent-Fallback Prohibition
- **Plain English**: Forbidding procedural tools from quietly substituting fake hand-placed clutter when generation fails—forcing an honest alert.
- **Aliases**: pcg silent-fallback ban, no silent pcg workaround, fail-closed pcg
- **Common Symptoms**: broken PCG graph quietly spawned random dummy boxes instead of alerting us
- **Example Prompt**: Enforce PCG Silent-Fallback Prohibition so broken graphs return explicit FAIL verdicts.
- **Owning Roles**: `gameplay_ai_pcg_engineer`, `engine_harness_engineer`, `qa_lead`
- **Guidance**: Fail closed with exact graph diagnostics whenever a PCG execution fails; never swap silent fallback meshes.
- **Tradeoff**: Prevents broken procedural graphs from hiding behind hand-placed fake meshes.
- **Verification**: Inject an unsatisfiable constraint into the PCG pipeline and assert explicit FAIL/HOLD error output instead of silently returning a hardcoded fallback map.

## Gameplay vision

### HUD OCR & Numeric Readout Extraction
- **Plain English**: Reading visible numbers and labels straight off captured game screenshots to prove players actually see the right values.
- **Aliases**: hud ocr, numeric readout extraction, screen text reading, gameplay computer vision, computer vision
- **Common Symptoms**: automated test needs to read coin counts or HP directly off the screen
- **Example Prompt**: Verify visible counters with HUD OCR & Numeric Readout Extraction against game state.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`, `qa_lead`
- **Guidance**: Extract HUD readouts from fixed/scaled ROIs and assert exact equality with authoritative game state.
- **Tradeoff**: Must anchor ROIs to safe-area layout rects so resolution scaling does not break reads.
- **Verification**: Run OCR/template readout extraction against rendered health, ammo, and currency HUD crops and assert 100% numeric agreement with engine state.

### Multi-Frame Object Tracking
- **Plain English**: Following moving characters and items across consecutive captured frames to verify motion, animations, and targeting.
- **Aliases**: multi-frame object tracking, gameplay entity tracking, visual trajectory track
- **Common Symptoms**: verify a moving enemy or ball or character actually tracked smoothly across frames
- **Example Prompt**: Track character displacement using Multi-Frame Object Tracking in visual QA runs.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`
- **Guidance**: Track visual centroids/bounding boxes across frame sequences and detect unexpected freezes or teleports.
- **Tradeoff**: Distinguishes real on-screen movement from stuck animation loops.
- **Verification**: Track a moving target across 60 sequential frames including a brief occlusion and assert consistent track ID continuity without false splits.

### Optical Flow Motion Analysis
- **Plain English**: Measuring pixel movement between frames to tell whether the scene is genuinely moving forward or stuck jogging in place.
- **Aliases**: optical flow analysis, frame motion detection, visual stall detector
- **Common Symptoms**: detect when a character is stuck running in place against a wall
- **Example Prompt**: Use Optical Flow Motion Analysis to detect stuck avatars and frozen viewports.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`
- **Guidance**: Compute frame-to-frame motion delta inside gameplay playbooks to catch stalls and frozen cameras.
- **Tradeoff**: Fast visual stall check that catches softlocks invisible to non-crash exit checks.
- **Verification**: Feed intentional camera pans versus frozen-frame replays into optical-flow checks and assert frozen stalls register zero motion reliably.

### Semantic Frame Segmentation
- **Plain English**: Dividing a live screenshot into meaningful regions (HUD bars, player, enemies, walkways) for smart automated QA inspection.
- **Aliases**: semantic frame segmentation, gameplay scene parsing, hud vs world mask
- **Common Symptoms**: distinguish HUD overlays from world characters and hazards and floors visually
- **Example Prompt**: Use Semantic Frame Segmentation to separate HUD widgets from world playfield checks.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`
- **Guidance**: Partition captured frames into HUD ROIs and playfield zones before running semantic perception checks.
- **Tradeoff**: Isolates UI bugs from 3D rendering regressions cleanly.
- **Verification**: Verify segmented HUD, player, enemy, and hazard masks align with ground-truth scene bounds without leaking background clutter.

### Visual Grounding of Interactables
- **Plain English**: Verifying that objects the game code claims are clickable or interactable actually appear clearly visible on the player screen.
- **Aliases**: visual grounding, interactable visual detection, button affordance check
- **Common Symptoms**: confirm interactive doors or pickup items and prompts are visibly present on screen
- **Example Prompt**: Verify Visual Grounding of Interactables so prompts never appear clipped or invisible.
- **Owning Roles**: `autonomous_qa_engineer`, `ui_designer`, `qa_lead`
- **Guidance**: Cross-check authoritative interactable coordinates against rendered screen visibility and contrast checks.
- **Tradeoff**: Catches off-screen, z-occluded, or zero-alpha broken UI prompts automatically.
- **Verification**: Click or interact using visually grounded screen coordinates of doors and pickups and verify authoritative engine state registers each interaction.

### HUD-vs-Authoritative-State Parity
- **Plain English**: Comparing what the screen visibly shows (health bar fill, ammo count) against internal engine math so silent UI bugs never slip through.
- **Aliases**: hud parity, hud vs state oracle, stale health bar detection, semantic hud, gameplay perception, hud bar visual mismatch
- **Common Symptoms**: drinking a health potion raised HP in code but the health bar on screen stayed empty
- **Example Prompt**: Enforce HUD-vs-Authoritative-State Parity after every gameplay action and save reload.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`, `qa_lead`
- **Guidance**: Assert visual HUD bar fill/readout matches authoritative engine state within strict tolerance after every action.
- **Tradeoff**: Catches broken UI bindings even when underlying simulation math is 100% correct.
- **Verification**: Mutate player HP while deliberately freezing the HUD widget and assert the parity oracle flags the mismatch immediately.

### Action-History-Overrides-Vision Detection
- **Plain English**: Catching an AI tester that stubbornly repeats past button habits while ignoring fresh visual changes on screen.
- **Aliases**: action history overrides vision, stale observation loop, blind repetition detector
- **Common Symptoms**: playtest bot kept repeating the old action even after the screen changed
- **Example Prompt**: Enable Action-History-Overrides-Vision Detection in autonomous gameplay loops.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`, `qa_lead`
- **Guidance**: Detect repeated identical actions after significant visual frame changes per arXiv:2612.05412.
- **Tradeoff**: Prevents autonomous playtest agents from looping blindly past state changes.
- **Verification**: Change an on-screen obstacle mid-sequence and assert the agent updates its action choice rather than blindly repeating prior history.

### Health/Resource Bar Fill-Ratio Oracle
- **Plain English**: Measuring the exact filled pixel width of on-screen health or stamina bars to catch broken UI bindings automatically.
- **Aliases**: health bar fill oracle, resource bar pixel check, hud bar ratio check
- **Common Symptoms**: verify health or mana or progress bars actually fill and empty visually on screen
- **Example Prompt**: Run the Health/Resource Bar Fill-Ratio Oracle during potion and damage tests.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`, `qa_lead`
- **Guidance**: Measure ROI filled-pixel ratio in PNG/PPM screenshots and assert monotonic parity with authoritative HP/resource ratios.
- **Tradeoff**: Deterministic pure-Python pixel oracle requiring zero heavyweight ML dependencies.
- **Verification**: Sample pixel fill ratios across 0%, 25%, 50%, 75%, and 100% HP fixtures and assert extracted fill matches authoritative HP within +/-3%.

### Perceptual SSIM / PSNR Regression Diff
- **Plain English**: Comparing new screenshots against approved golden images using human-perception math to catch accidental visual regressions.
- **Aliases**: ssim psnr diff, perceptual visual regression, golden screenshot diff
- **Common Symptoms**: a shader or UI edit accidentally broke lighting or layout in another scene
- **Example Prompt**: Run Perceptual SSIM / PSNR Regression Diff via scripts/engine_qa_pipeline.py diff-frames.
- **Owning Roles**: `autonomous_qa_engineer`, `qa_lead`, `art_director`
- **Guidance**: Run scripts/engine_qa_pipeline.py diff-frames enforcing SSIM >= 0.92 (or stricter per scene).
- **Tradeoff**: Must update golden frames deliberately when intentional art changes land.
- **Verification**: Compare candidate screenshots against golden baselines and assert genuine visual regressions drop below SSIM threshold while identical renders score 1.0.

### Frame Sequence Blackout / Freeze / Magenta Audit
- **Plain English**: Scanning captured gameplay frames automatically for all-black screens, stuck freezes, or neon-magenta missing materials.
- **Aliases**: blackout freeze magenta audit, missing shader pink check, blank frame detector
- **Common Symptoms**: game loaded into a black screen or frozen frame or bright pink missing texture
- **Example Prompt**: Run Frame Sequence Blackout / Freeze / Magenta Audit via engine_qa_pipeline.py audit-sequence.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`, `qa_lead`
- **Guidance**: Run scripts/engine_qa_pipeline.py audit-sequence rejecting blackouts, frozen stretches, and magenta pixels.
- **Tradeoff**: Zero-tolerance safety net catching missing shaders and frozen boots immediately.
- **Verification**: Feed synthetic all-black, frozen-duplicate, and missing-shader magenta frames into the visual audit and assert 100% fault detection.

### Viewport Blank-Frame Guard
- **Plain English**: Checking every captured editor or game screenshot immediately so empty captures never count as visual proof.
- **Aliases**: viewport blank-frame guard, empty editor screenshot check, white screen guard
- **Common Symptoms**: editor screenshot tool returned a blank white or empty grey image
- **Example Prompt**: Enforce Viewport Blank-Frame Guard on all UE 5.9 and headless engine screenshots.
- **Owning Roles**: `engine_harness_engineer`, `autonomous_qa_engineer`
- **Guidance**: Reject near-uniform variance/all-white/all-black captures before accepting any visual verification artifact.
- **Tradeoff**: Stops broken headless capture setups from passing visual gates with empty images.
- **Verification**: Verify headless capture hooks wait for first presented non-blank frame and fail explicitly if the swapchain emits empty/uninitialized pixels.

### Blind VLM FTUE Readability Audit
- **Plain English**: Having a fresh visual reviewer inspect screenshots with zero spoilers to test whether buttons, goals, and icons speak for themselves.
- **Aliases**: blind vlm ftue audit, first-time screen readability check, visual jargon check
- **Common Symptoms**: new players cannot tell what to click or where to go on first glance
- **Example Prompt**: Run a Blind VLM FTUE Readability Audit paired with playtester_casual_newcomer.
- **Owning Roles**: `ux_researcher`, `autonomous_qa_engineer`, `playtester_casual_newcomer`
- **Guidance**: Run blind first-screen visual comprehension checks paired with playtester_casual_newcomer reports.
- **Tradeoff**: Surfaces jargon and clutter early while leaving human RITE studies explicitly open.
- **Verification**: Pass raw first-minute gameplay frames without source code to a fresh reviewer/VLM and verify goal clarity, focal contrast, and legible UI hierarchy.

### Visual Feedback Latency Verification
- **Plain English**: Counting how many frames pass between pressing a button and seeing the screen visibly react (glow, animation, counter bump).
- **Aliases**: visual feedback latency, input-to-visual reaction check, frame reaction audit
- **Common Symptoms**: pressing a button feels delayed because visual feedback shows up late
- **Example Prompt**: Measure Visual Feedback Latency Verification across button press and combat hit frames.
- **Owning Roles**: `autonomous_qa_engineer`, `ui_designer`, `systems_designer`
- **Guidance**: Measure input-tick to visible-pixel-change frame delta in deterministic capture tapes (<=1-2 frames for UI).
- **Tradeoff**: Verifies tactile snappiness quantitatively alongside human feel checks.
- **Verification**: Measure elapsed frames from synthetic input injection to first visible HUD/animation change and assert feedback lands within target latency budget.

### Software-Rasterizer vs Physical-GPU Scope Partition
- **Plain English**: Clearly separating logic/layout tests that run cleanly in headless CI from real shader/FPS checks that require a physical GPU.
- **Aliases**: software rasterizer vs physical gpu, nullrhi scope boundary, headless vs gpu qa
- **Common Symptoms**: headless CI passed but real graphics card showed shader glitches
- **Example Prompt**: Document Software-Rasterizer vs Physical-GPU Scope Partition in our QA evidence reports.
- **Owning Roles**: `engine_harness_engineer`, `release_engineer`, `qa_lead`
- **Guidance**: Tag every visual/perf check with execution backend and keep physical-GPU visual sign-off explicit.
- **Tradeoff**: Prevents false confidence from NullRHI or SwiftShader passes on real GPU shaders.
- **Verification**: Verify software-rasterizer CI runs gate logic/layout only and never sign off final PBR lighting, shader perf, or GPU-specific visual fidelity.

## Autonomous testing

### Softlock & Progression-Stall Detection
- **Plain English**: Automatically spotting when a player or test bot can no longer make forward progress even though the game has not crashed.
- **Aliases**: softlock detection, progression stall detector, unwinnable state check
- **Common Symptoms**: player got trapped in a room or quest state with no way to continue
- **Example Prompt**: Enable Softlock & Progression-Stall Detection across our autonomous playtest runs.
- **Owning Roles**: `autonomous_qa_engineer`, `qa_lead`, `engine_harness_engineer`
- **Guidance**: Track progress milestones and spatial/state novelty; flag softlock if zero progression occurs past threshold.
- **Tradeoff**: Catches quiet unwinnable states that crash-only tests completely miss.
- **Verification**: Inject a progression blocker where an objective never advances and assert the watchdog flags a softlock within the bounded inactivity window.

### Spatial & State Exploration Coverage
- **Plain English**: Check which rooms and game states the bot reaches on maps it has never seen.
- **Aliases**: exploration coverage, state coverage metric, bot map coverage, held-out level seeds, playtest seed coverage
- **Common Symptoms**: automated bot only walked in circles and missed 80 percent of the level; test bot clears the demo path but fails on a different level seed
- **Example Prompt**: Does our bot clear the same objectives on levels it never practiced?
- **Owning Roles**: `autonomous_qa_engineer`, `qa_lead`
- **Guidance**: Have QA reserve level seeds before tuning. Freeze the bot and record visited cells, state transitions and objective outcomes per seed.
- **Tradeoff**: A bot can visit every room and still miss the exit trigger.
- **Verification**: Keep tuning and held-out seeds disjoint. Require the exit on each valid map and report the failing seed and first missed checkpoint.

### Deterministic Input Tape Replay
- **Plain English**: Replay the same buttons on the same level and find the first instant where the two runs disagree.
- **Aliases**: deterministic input tape, input tape replay, repro tape playback, tick-by-tick replay check
- **Common Symptoms**: bug happened once during playtesting and nobody can reproduce it; same replay ends with the same score but the player moves differently halfway through
- **Example Prompt**: Do our runs diverge before they reach the same final score?
- **Owning Roles**: `engine_harness_engineer`, `autonomous_qa_engineer`, `qa_lead`
- **Guidance**: Pin the build, initial state, seed, tick rate and input tape. Compare complete per-tick traces with engine_qa_pipeline.py verify-replay.
- **Tradeoff**: Two runs can match even when both make the same gameplay mistake.
- **Verification**: Require matching nonempty traces over the full tape. Change one middle tick and restore the next. Verify that the first difference is reported even when the final states match.

### Authoritative State Oracle
- **Plain English**: Check what each action actually changes in the game, even if the screen looks right.
- **Aliases**: authoritative state oracle, game state oracle, ground truth state check, gameplay mutation testing, tick-level gameplay oracle, gameplay test mutant
- **Common Symptoms**: automated test only checked that the app did not crash while missing broken gameplay math; gameplay test passes even when the jump mechanic is removed; test misses a one-tick health drop
- **Example Prompt**: Why does our gameplay test still pass after we disable jumping?
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`, `qa_lead`
- **Guidance**: Derive the expected launch tick and upward motion from the jump rule. Check the simulation state and visual response against that expectation.
- **Tradeoff**: A final screenshot can hide a missed jump or a one-tick error.
- **Verification**: Replay a grounded jump on the original build and on a mutant with launch disabled. Require the original to pass and the mutant to fail at the launch tick. A no-jump control must stay grounded on both.

### Delta Failure Minimization (10s Repro)
- **Plain English**: Automatically trimming a long failing playtest recording down to the shortest ~10-second sequence that still triggers the bug.
- **Aliases**: delta failure minimization, 10s repro tape, minimal failing replay
- **Common Symptoms**: bug occurred 40 minutes into a soak test and takes forever to debug
- **Example Prompt**: Run Delta Failure Minimization (10s Repro) on failing soak tapes automatically.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`
- **Guidance**: Binary-search/delta-minimize failing input tapes to <=10 seconds while confirming failure reproduction.
- **Tradeoff**: Turns painful hour-long soak failures into crisp 10-second developer repros.
- **Verification**: Feed a 90-second failing input tape into delta minimization and verify output shrinks to a <= 10-second deterministic repro triggering the exact same fault.

### Closed-Loop Perception-Action-Verify Cycle
- **Plain English**: An 8-step autonomous playtest loop that reads goals, observes pixels and state, acts, checks visual results, saves repros, and retests.
- **Aliases**: closed-loop playtesting, closed-loop autonomous playtesting, perception-action-verify, autonomous qa loop
- **Common Symptoms**: dumb scripted test breaks or passes blindly without checking screen feedback
- **Example Prompt**: Run a Closed-Loop Perception-Action-Verify Cycle verifying gameplay objectives end-to-end.
- **Owning Roles**: `autonomous_qa_engineer`, `qa_lead`, `engine_harness_engineer`
- **Guidance**: Execute closed-loop objective->observe->act->receipt->visual-verify->detect->minimize->retest cycles.
- **Tradeoff**: Connects visual perception, state oracles, and episodic memory into one verifiable loop.
- **Verification**: Execute the 6-point health potion loop (inventory drop, HP rise, HUD bar update, feedback, save/reload, persistence) and assert all 6 assertions pass.

### Interaction Trajectory Checkpoints (UniGameBench)
- **Plain English**: Check the steps a player takes to reach a goal and what changes if they act a little sooner or later.
- **Aliases**: unigamebench, interaction trajectory checkpoints, observable gameplay checkpoints, gameplay regression neighbors, adjacent input timing tests
- **Common Symptoms**: need a benchmark proving a generated game actually plays end-to-end; gameplay test fails when the same action happens one tick later
- **Example Prompt**: Does the jump fix still work either side of the last legal tick?
- **Owning Roles**: `autonomous_qa_engineer`, `qa_lead`, `engine_harness_engineer`
- **Guidance**: Keep ordered interaction checkpoints (UniGameBench, arXiv:2612.10323). Vary one input tick at a time and define the expected outcome for each neighboring case.
- **Tradeoff**: A fix for one recorded path can change the rules for nearby inputs.
- **Verification**: Replay a jump one tick before, on and one tick after the last allowed tick. Require launch on both legal ticks and reject the late input. Keep all three cases after the fix.

### Staged Production Benchmark (GameFactory-GameBench)
- **Plain English**: Scoring greyboxing, asset creation, integration, and playtesting separately so bottlenecks are isolated accurately.
- **Aliases**: gamefactory-gamebench, 3agamefactory-gamebench, 4-stage game benchmark
- **Common Symptoms**: cannot tell whether a game failed at greyboxing or asset art or integration or playtesting
- **Example Prompt**: Score all four stages with Staged Production Benchmark (GameFactory-GameBench).
- **Owning Roles**: `autonomous_qa_engineer`, `qa_lead`, `studio_curator`
- **Guidance**: Evaluate 4 decoupled production stages per 3AGameFactory-GameBench (arXiv:2612.01413).
- **Tradeoff**: Pinpoints exactly which production stage failed without conflating art and gameplay bugs.
- **Verification**: Score greybox, asset creation, integration, and playtesting stages independently so a strong asset stage cannot mask a broken playtest stage.

### Save-Reload Persistence Roundtrip Test
- **Plain English**: Automatically testing that health, inventory, and quest changes survive a full save, quit, and reload intact.
- **Aliases**: save-reload roundtrip, persistence roundtrip test, potion save reload oracle
- **Common Symptoms**: drinking a potion or unlocking an item resets back after saving and reloading
- **Example Prompt**: Execute the 6-point Save-Reload Persistence Roundtrip Test for health potion usage.
- **Owning Roles**: `autonomous_qa_engineer`, `qa_lead`, `game_programmer`
- **Guidance**: Run 6-point potion/item oracle: inventory drops, HP rises, HUD updates, feedback plays, save/reload persists.
- **Tradeoff**: Catches volatile in-memory state forgotten by serialization code immediately.
- **Verification**: Mutate inventory, HP, and quest flags, trigger save, cold-restart process, reload save, and assert 100% state parity.

### Dual-Run Nondeterminism Flake Separation
- **Plain English**: Running the exact same replay twice back-to-back to distinguish deterministic gameplay bugs from timing/randomness flakes.
- **Aliases**: nondeterminism flake separation, dual-run parity check, flaky test isolation
- **Common Symptoms**: automated test fails randomly and nobody knows if it is a real bug or flake
- **Example Prompt**: Use Dual-Run Nondeterminism Flake Separation before triaging intermittent QA failures.
- **Owning Roles**: `autonomous_qa_engineer`, `engine_harness_engineer`, `qa_lead`
- **Guidance**: Compare state hashes across 2 identical replay runs and fail immediately on nondeterministic divergence.
- **Tradeoff**: Eliminates hours wasted chasing unseeded RNG or frame-order race flakes.
- **Verification**: Run failing tests twice in isolated processes and classify differing outcomes as nondeterminism flakes rather than silent passes.

### UI Focus-Graph BFS Reachability & Trap Check
- **Plain English**: Mathematically walking every menu button link to guarantee zero unreachable buttons and zero navigation dead-ends.
- **Aliases**: ui focus graph audit, controller focus trap check, keyboard menu trap
- **Common Symptoms**: controller or keyboard users get stuck in a menu and cannot reach Back
- **Example Prompt**: Run UI Focus-Graph BFS Reachability & Trap Check via engine_qa_pipeline.py audit-focus-graph.
- **Owning Roles**: `ux_researcher`, `ui_designer`, `autonomous_qa_engineer`
- **Guidance**: Run scripts/engine_qa_pipeline.py audit-focus-graph verifying 100% reachability and exit paths.
- **Tradeoff**: Guarantees zero-mouse controller and keyboard accessibility in every UI screen.
- **Verification**: Traverse every menu screen via gamepad/keyboard focus BFS and assert 100% reachable controls with zero dead-end focus traps.

### Endurance Soak Memory/Handle Leak Slope
- **Plain English**: Running long continuous playtest sessions while graphing RAM and handle growth to catch slow leaks before release.
- **Aliases**: endurance soak leak slope, long soak memory check, 8h soak test
- **Common Symptoms**: game runs fine for 5 minutes then crashes after an hour of playing
- **Example Prompt**: Measure Endurance Soak Memory/Handle Leak Slope across repeated scene reload cycles.
- **Owning Roles**: `autonomous_qa_engineer`, `release_engineer`, `qa_lead`
- **Guidance**: Monitor RSS/VRAM/handle slope over repeated scene-cycle soaks and fail on sustained upward leak trend.
- **Tradeoff**: Catches slow render-target, audio-handle, and event-listener leaks before certification.
- **Verification**: Run a sustained automated soak session logging RSS memory and open handles every minute and assert linear leak slope stays near zero.

### Chaos / Monkey Interrupt Fuzzing
- **Plain English**: Deliberately throwing messy rapid inputs, pause interrupts, and out-of-order sequences at the game to harden edge cases.
- **Aliases**: chaos monkey fuzzing, interrupt fuzzing, button mashing soak
- **Common Symptoms**: players breaking the game by mashing Pause and Alt-Tab and Interact at once
- **Example Prompt**: Run Chaos / Monkey Interrupt Fuzzing over menus, saves, and scene transitions.
- **Owning Roles**: `autonomous_qa_engineer`, `playtester_chaos_breaker`, `qa_lead`
- **Guidance**: Pair deterministic chaos fuzz tapes with playtester_chaos_breaker exploit audits.
- **Tradeoff**: Uncovers re-entrancy crashes and sequence breaks missed by golden-path testing.
- **Verification**: Inject rapid pause/unpause, device unplug, alt-tab, and random button chords during transitions and assert zero crashes or corrupted state.

### Synthetic vs Human Playtest Evidence Separation
- **Plain English**: Keeping automated bot proof strictly separate from real human playtesting so automation never pretends to judge emotional fun.
- **Aliases**: synthetic vs human playtest, human feel gate separation
- **Common Symptoms**: bot passed all checks so team skipped real human game-feel testing
- **Example Prompt**: Enforce Synthetic vs Human Playtest Evidence Separation in milestone sign-off packets.
- **Owning Roles**: `qa_lead`, `autonomous_qa_engineer`, `ux_researcher`
- **Guidance**: Label automated bot transcripts separately and leave human feel/accessibility sign-off explicitly open.
- **Tradeoff**: Prevents automated test green lights from masking dull feel or unclear onboarding.
- **Verification**: Submit a playtest report with synthetic bot runs labeled as human_participant_data and assert schema validation rejects the forgery.

### Zero-Server Static Review Hub
- **Plain English**: A self-contained folder of plain HTML and JavaScript files you can double-click directly off your drive to audition voices and review assets cleanly—with zero local servers, ports, or background processes to break.
- **Aliases**: zero server review hub, file url static review bundle, offline casting review board
- **Common Symptoms**: local preview web server ports collide or fail CORS when opening review boards
- **Example Prompt**: Build a Zero-Server Static Review Hub bundle that opens directly via file URL with safe DOM nodes and deterministic JSON export.
- **Owning Roles**: `ui_designer`, `voice_director`, `qa_lead`
- **Guidance**: Emit static index.html + app.js + columnar data bundles using textContent/createTextNode (zero innerHTML), \u003c-escaped inline JSON, localStorage schema migration, and --dry-run JSON approval appliers instead of fragile ad-hoc servers.
- **Tradeoff**: Eliminates leaked background server processes and CORS hiccups while keeping review artifacts portable and archivable.
- **Verification**: Open the generated static bundle offline without a web server and assert deterministic byte-identical builds plus valid approval JSON round-trip.

### Tautological Assertion AST Check
- **Plain English**: An automated code checker that catches self-fulfilling unit tests—like clamping a variable to a minimum and then asserting it meets that minimum—so fake green tests never mask real bugs.
- **Aliases**: tautological assertion check, fake unit test ast detector, lockstep counter test guard
- **Common Symptoms**: unit tests all say green yet never actually test real behavior because they assert their own clamp
- **Example Prompt**: Run a Tautological Assertion AST Check to catch clamped self-assertions and lockstep test counters before grading.
- **Owning Roles**: `qa_lead`, `autonomous_qa_engineer`, `game_programmer`
- **Guidance**: Scan Python and C# test suites via AST for max/min-clamped immediate bound assertions, lockstep unused twin counters, and fixed-size array length tautologies paired with grading_rubric.py <3.0 hard caps.
- **Tradeoff**: Adds a fast static AST pass in CI that prevents hollow test suites from inflating milestone confidence.
- **Verification**: Feed synthetic clamped-bound and lockstep-counter test fixtures into the AST detector and assert 100% failure detection with 0 false positives on real tests.

## MMO networking

### Area of Interest (AoI) Partitioning
- **Plain English**: Dividing a large online world into spatial zones and bubbles so each server tracks only nearby players cleanly.
- **Aliases**: aoi partitioning, spatial aoi grid, mmo interest partitioning
- **Common Symptoms**: server slows down trying to track everyone in a massive shared world
- **Example Prompt**: Design Area of Interest (AoI) Partitioning for our multi-zone persistent world.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`, `release_engineer`
- **Guidance**: Partition world entities into spatial cells with hysteresis borders bounding per-client update counts.
- **Tradeoff**: Essential for large worlds; never add to single-player games.
- **Verification**: Move a client across spatial cells populated with 200 entities and verify replication includes only nearby AoI cells within bounded bandwidth.

### Entity Relevance Filtering & Priority Accumulator
- **Plain English**: Scoring nearby players and critical actions higher so vital updates always reach your screen first under tight bandwidth.
- **Aliases**: entity relevance filtering, priority accumulator, network update priority
- **Common Symptoms**: distant background props starve updates for enemies right next to me
- **Example Prompt**: Configure Entity Relevance Filtering & Priority Accumulator for crowded hubs.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Sort replication candidates by distance, visibility, and accumulated staleness within per-client byte budgets.
- **Tradeoff**: Protects combat clarity while capping downlink bandwidth in dense plazas.
- **Verification**: Simulate bandwidth saturation with 100 visible entities and verify high-priority combatants update smoothly while low-priority props throttle without starvation.

### Cross-Zone / Shard Handoff
- **Plain English**: Smoothly transferring a player from one world server to the neighboring server as they cross a region border without interrupting play.
- **Aliases**: cross-zone handoff, shard handoff, zone transfer, mmo zone transfer, mmo shard handoff
- **Common Symptoms**: walking across a world border disconnects players or wipes items
- **Example Prompt**: Implement crash-safe Cross-Zone / Shard Handoff with fencing tokens and WAL replay.
- **Owning Roles**: `netcode_backend_engineer`, `account_engineer`
- **Guidance**: Execute 2-phase zone handoff with monotonic fencing tokens and WAL persistence before releasing old ownership.
- **Tradeoff**: High distributed-systems complexity; opt-in strictly for multi-zone worlds.
- **Verification**: Move a player across the zone-a/zone-b boundary while modifying inventory and assert zero lost updates and single-owner continuity.

### Entity Authority Migration
- **Plain English**: Passing official control of a moving character, vehicle, or NPC cleanly from one server to another with zero overlap.
- **Aliases**: entity authority migration, authority migration, ownership handoff
- **Common Symptoms**: dropped item or monster duplicates or vanishes when crossing a zone border
- **Example Prompt**: Verify Entity Authority Migration rejects stale old-zone writes during handoffs.
- **Owning Roles**: `netcode_backend_engineer`, `account_engineer`
- **Guidance**: Transfer authoritative ownership atomically via lease/fencing token so at most one zone writes entity state.
- **Tradeoff**: Prevents item duplication and split-brain state across zone boundaries.
- **Verification**: Crash the departing shard mid-2-phase handoff and verify clean authority recovery with zero dual-owned entity duplicates.

### Spatial Zone Ownership Map
- **Plain English**: A single authoritative map showing which server currently controls every neighborhood of a persistent world.
- **Aliases**: spatial zone ownership map, world shard routing table, zone directory
- **Common Symptoms**: servers disagree on which node owns a neighborhood or coordinate
- **Example Prompt**: Define a versioned Spatial Zone Ownership Map with lease epochs per region.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Maintain versioned zone-boundary ownership tables with strict boundary invariants and lease epochs.
- **Tradeoff**: Single source of routing truth eliminates dual-zone overlap bugs.
- **Verification**: Query zone ownership across boundary coordinates and verify every world point maps deterministically to exactly one authoritative shard.

### Ghost / Border Proxy Replication
- **Plain English**: Showing lightweight read-only mirror copies of players standing just across a server border so horizons look seamless.
- **Aliases**: ghost proxy replication, border proxy entity, seamless zone border view
- **Common Symptoms**: players right across a region border vanish until I step over the line
- **Example Prompt**: Add Ghost / Border Proxy Replication across overlapping zone boundary strips.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Replicate read-only border ghosts across overlapping halo strips while keeping writes single-owner.
- **Tradeoff**: Creates seamless visual horizons at modest inter-zone relay overhead.
- **Verification**: Walk along a zone border with entities on both sides and assert smooth ghost-proxy visibility with zero disappear/reappear pops.

### Dynamic Population Load Balancing
- **Plain English**: Automatically spinning up overflow instances or shifting zone borders when huge crowds gather in one spot.
- **Aliases**: dynamic population balancing, zone split merge, crowd load balancing
- **Common Symptoms**: one crowded festival square crashes its server while nearby zones sit empty
- **Example Prompt**: Configure Dynamic Population Load Balancing to spawn overflow shards before tick overrun.
- **Owning Roles**: `netcode_backend_engineer`, `release_engineer`
- **Guidance**: Monitor zone tick-time and CCU thresholds; trigger overflow sharding or boundary rebalance before overrun.
- **Tradeoff**: Protects peak-launch stability while keeping idle server counts lean.
- **Verification**: Exceed single-zone player threshold in simulation and verify balancer splits or migrates overflow while keeping party groups together.

### Interest-Graph Bandwidth Budgeting
- **Plain English**: Capping total data sent per player per second in dense hubs by lowering update rates on far-away bystanders.
- **Aliases**: interest-graph bandwidth budget, mmo downlink cap, crowd bandwidth throttle
- **Common Symptoms**: crowded hub cities choke mobile and home internet connections
- **Example Prompt**: Enforce Interest-Graph Bandwidth Budgeting under 64 KB/s in crowded hubs.
- **Owning Roles**: `netcode_backend_engineer`, `release_engineer`
- **Guidance**: Enforce per-client kbps ceilings using distance-tiered snapshot cadences and priority culling.
- **Tradeoff**: Keeps mobile and rural connections stable even in packed social plazas.
- **Verification**: Measure per-client server egress bytes/sec under peak crowd density and assert hard cap enforcement via graceful update throttling.

### Reconnect Storm & Login Queue Throttling
- **Plain English**: Pacing reconnects with smooth queues and randomized delays so a brief outage never snowballs into a cascading crash.
- **Aliases**: reconnect storm throttling, login queue backpressure, thundering herd guard
- **Common Symptoms**: short server hiccup caused thousands of players to reconnect at once and crash the database
- **Example Prompt**: Harden login servers with Reconnect Storm & Login Queue Throttling.
- **Owning Roles**: `netcode_backend_engineer`, `account_engineer`, `security_engineer`
- **Guidance**: Apply exponential backoff with jitter, token-bucket login queues, and load-shedding (Diablo II:R lesson).
- **Tradeoff**: Prevents brief outages from escalating into multi-hour cascading database collapses.
- **Verification**: Simulate 500 simultaneous client reconnects after a shard drop and assert token-bucket login queueing prevents DB connection exhaustion.

### Asymmetric WAN Impairment Testing (tc netem)
- **Plain English**: Deliberately simulating realistic lag, jitter, and dropped packets during testing so online play survives real-world internet.
- **Aliases**: asymmetric wan impairment, tc netem testing, packet loss jitter soak
- **Common Symptoms**: multiplayer worked in the office LAN but broke horribly on real home Wi-Fi
- **Example Prompt**: Run Asymmetric WAN Impairment Testing (tc netem) at 150ms RTT and 3% packet loss.
- **Owning Roles**: `netcode_backend_engineer`, `engine_harness_engineer`, `qa_lead`
- **Guidance**: Test under asymmetric RTT (15 ms vs 150-200 ms), 3% loss, and 25 ms jitter via tc netem / audit-netcode.
- **Tradeoff**: Catches prediction and reconciliation defects invisible on localhost LAN tests.
- **Verification**: Run multiplayer sync tests under asymmetric 120 ms RTT, 30 ms jitter, and 3% packet loss and verify bounded rubber-banding and zero desync disconnects.

### Dedicated Server Fleet Autoscaling (Agones)
- **Plain English**: Automatically starting fresh game servers as players log on and draining empty ones cleanly as crowds go to sleep.
- **Aliases**: agones fleet autoscaling, dedicated server orchestration, game server fleet
- **Common Symptoms**: running fixed servers 24/7 wastes money at night and runs out at peak
- **Example Prompt**: Configure Dedicated Server Fleet Autoscaling (Agones) with graceful session drain.
- **Owning Roles**: `netcode_backend_engineer`, `release_engineer`, `ci_expert`
- **Guidance**: Orchestrate containerized dedicated servers via Agones fleets with warm-buffer sizing and graceful drain.
- **Tradeoff**: Matches cloud spend to real player concurrency without dropping active matches.
- **Verification**: Verify fleet warm-buffer allocation scales up under load spikes and recycles idle servers cleanly without terminating active matches.

### Authoritative Match vs Distributed World Split (Nakama)
- **Plain English**: Recognizing that match servers like Nakama excel at rooms and accounts, while seamless mega-worlds need dedicated multi-zone routing.
- **Aliases**: nakama match vs distributed world, single-node match boundary
- **Common Symptoms**: assumed a single-node match framework could automatically run a seamless 10000-player world
- **Example Prompt**: Document Authoritative Match vs Distributed World Split (Nakama) before scaling scope.
- **Owning Roles**: `netcode_backend_engineer`, `account_engineer`
- **Guidance**: Use Nakama for accounts, lobbies, and single-node matches; add persistent-world zone servers only when M0 locks MMO scope.
- **Tradeoff**: Prevents misapplying single-node match servers to distributed MMO world partitioning.
- **Verification**: Verify match-state ticks run on dedicated authoritative loops while accounts, parties, and chat persist cleanly in Nakama storage.

### Split-Brain Ownership Prevention
- **Plain English**: Guaranteeing that if a server loses contact and comes back confused, its stale commands are rejected automatically.
- **Aliases**: split-brain prevention, zombie server rejection, dual-owner protection
- **Common Symptoms**: brief network split let two servers accept contradictory trades for the same player
- **Example Prompt**: Verify Split-Brain Ownership Prevention rejects stale-lease zombie zone writes.
- **Owning Roles**: `netcode_backend_engineer`, `account_engineer`, `security_engineer`
- **Guidance**: Require monotonic fencing tokens checked by storage/ledger on every write so stale owners cannot mutate state.
- **Tradeoff**: Eliminates item dupes and corrupted player state during network partitions.
- **Verification**: Deliver a delayed zombie write from a deposed shard after handoff and assert fencing-token rejection blocks the split-brain mutation.

### Cross-Zone Combat & Projectile Continuity
- **Plain English**: Handing flying projectiles and active abilities cleanly across server borders without cutting effects in half.
- **Aliases**: cross-zone combat continuity, border projectile handoff
- **Common Symptoms**: arrows or spells fired across a zone border vanish into thin air
- **Example Prompt**: Test Cross-Zone Combat & Projectile Continuity across zone-a and zone-b borders.
- **Owning Roles**: `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Forward cross-border projectile/effect events via reliable inter-zone channels tied to target authority.
- **Tradeoff**: Keeps combat seamless near regional boundaries without double-hit exploits.
- **Verification**: Fire a projectile across a zone-a/zone-b seam toward a moving target and verify authoritative hit resolution and damage ledger consistency.

## Persistence

### World-State Event Sourcing
- **Plain English**: Recording every confirmed world change as an ordered ledger entry so state can be audited and rebuilt cleanly after any crash.
- **Aliases**: world-state event sourcing, append-only world log, event log state
- **Common Symptoms**: cannot trace how an item duplicated or restore world state cleanly after an outage
- **Example Prompt**: Use World-State Event Sourcing for auditable persistent world recovery.
- **Owning Roles**: `account_engineer`, `netcode_backend_engineer`, `security_engineer`
- **Guidance**: Append deterministic state-mutation events before acknowledging writes and derive snapshots from the ordered log.
- **Tradeoff**: Enables exact point-in-time auditing and deterministic crash replay.
- **Verification**: Rebuild world state solely by replaying the ordered event stream from genesis and assert bit-identical match to live state.

### Durable World Snapshotting
- **Plain English**: Taking periodic complete backup photographs of the live world so recovery after a crash takes seconds instead of hours.
- **Aliases**: durable world snapshot, world snapshot checkpoint, periodic state snapshot, fencing token world snapshot
- **Common Symptoms**: restarting a persistent world takes 30 minutes replaying days of logs
- **Example Prompt**: Schedule Durable World Snapshotting paired with WAL replay checkpoints.
- **Owning Roles**: `account_engineer`, `netcode_backend_engineer`
- **Guidance**: Write atomic checksummed periodic snapshots paired with WAL truncation checkpoints.
- **Tradeoff**: Bounds crash recovery RTO to seconds while bounding log storage size.
- **Verification**: Write a periodic world snapshot plus trailing WAL tail, restart cold, and verify snapshot + tail replay restores exact post-crash state.

### Write-Ahead Log (WAL) Durability
- **Plain English**: Writing confirmed changes straight to a crash-safe log on disk before telling the player "saved!" so crashes never erase progress.
- **Aliases**: write-ahead log, wal durability, crash-safe wal
- **Common Symptoms**: server crash wiped the last 10 minutes of player crafting and loot
- **Example Prompt**: Enforce Write-Ahead Log (WAL) Durability before acknowledging player mutations.
- **Owning Roles**: `account_engineer`, `netcode_backend_engineer`
- **Guidance**: Flush and fsync WAL entries before client acknowledgement and replay uncommitted tail entries on recovery.
- **Tradeoff**: Trades tiny write flush latency for zero lost acknowledged player progress.
- **Verification**: Kill the simulator immediately after acknowledging a mutation before snapshot flush and assert WAL replay recovers 100% of acknowledged writes.

### Monotonic Fencing Token
- **Plain English**: Stamping every server handoff with an ever-increasing ticket number so storage instantly blocks any outdated server trying to write.
- **Aliases**: monotonic fencing token, fencing token, stale lease rejection
- **Common Symptoms**: a frozen old server woke up and overwrote newer player progress
- **Example Prompt**: Enforce Monotonic Fencing Token checks on every persistent world storage write.
- **Owning Roles**: `account_engineer`, `netcode_backend_engineer`, `security_engineer`
- **Guidance**: Increment lease fencing_token monotonically on every authority transfer and reject any write with token < current.
- **Tradeoff**: Simple integer guard that mathematically eliminates stale zombie-writer corruption.
- **Verification**: Submit a write carrying a stale fencing token (token < current_epoch) and assert hard rejection with zero state corruption.

### Recovery Point & Recovery Time Objectives (RPO / RTO)
- **Plain English**: Setting concrete targets for maximum acceptable lost seconds (RPO, ideally zero for purchases) and maximum downtime (RTO).
- **Aliases**: rpo rto, recovery point objective, recovery time objective
- **Common Symptoms**: no clear promise on how much progress could be lost or how fast servers recover
- **Example Prompt**: Define Recovery Point & Recovery Time Objectives (RPO / RTO) and rehearse recovery drills.
- **Owning Roles**: `account_engineer`, `release_engineer`, `netcode_backend_engineer`
- **Guidance**: Define RPO/RTO targets per data tier and rehearse timed crash-recovery drills against those targets.
- **Tradeoff**: Aligns persistence architecture and hosting spend with explicit player-data guarantees.
- **Verification**: Measure actual data loss window and cold-recovery duration during a chaos crash drill and assert both stay strictly under declared RPO/RTO targets.

### Duplicate Transaction / Reconnect Idempotency
- **Plain English**: Giving every request a unique receipt ID so rapid retries or reconnect storms execute the action strictly once.
- **Aliases**: reconnect idempotency, duplicate transaction prevention, idempotency key
- **Common Symptoms**: lagging player clicked Buy or Claim twice and got charged or rewarded twice
- **Example Prompt**: Enforce Duplicate Transaction / Reconnect Idempotency on all ledger and reward endpoints.
- **Owning Roles**: `account_engineer`, `security_engineer`, `netcode_backend_engineer`
- **Guidance**: Key mutations by (account_id, operation_id) with payload SHA-256 verification and replay stored result on retry.
- **Tradeoff**: Eliminates double charges and duplicate reward exploits during unstable Wi-Fi reconnects.
- **Verification**: Replay the exact same reward-grant request ID 10 times during a reconnect storm and assert the player ledger credits exactly once.

### Distributed Outbox Event Relay
- **Plain English**: Saving the reward and its outgoing message inside the exact same database transaction so events never drop half-way.
- **Aliases**: distributed outbox, transactional outbox relay, atomic event relay
- **Common Symptoms**: player paid coins in the ledger but the reward notification failed to send
- **Example Prompt**: Use a Distributed Outbox Event Relay for atomic ledger-to-telemetry delivery.
- **Owning Roles**: `account_engineer`, `netcode_backend_engineer`
- **Guidance**: Write state mutation and outbox event atomically in one DB transaction; relay asynchronously with idempotent consumers.
- **Tradeoff**: Guarantees at-least-once event propagation without fragile two-phase network commits.
- **Verification**: Crash the relay worker after DB commit and verify at-least-once outbox redelivery paired with idempotent consumer deduplication.

### Persistent NPC & World-Object Lifecycle
- **Plain English**: Tracking durable ownership, version, and recovery state for world objects and NPCs that must remember changes across restarts.
- **Aliases**: persistent npc lifecycle, persistent world objects, durable npc state
- **Common Symptoms**: player-built shops or opened gates or injured NPCs reset after a server reboot
- **Example Prompt**: Design Persistent NPC & World-Object Lifecycle storage separate from ephemeral spawns.
- **Owning Roles**: `account_engineer`, `netcode_backend_engineer`, `game_programmer`
- **Guidance**: Store durable world-object deltas in event-sourced/WAL storage separate from ephemeral respawnable clutter.
- **Tradeoff**: Keeps snapshots compact while preserving meaningful player impact on the world.
- **Verification**: Modify persistent NPC inventory and world props, cycle server restart, and verify state survives without resetting or duplicating entities.

### Regional Failover & Active-Passive Promotion
- **Plain English**: Having a clean rehearsed plan to promote a standby region safely without creating split-brain duplicate data.
- **Aliases**: regional failover, active-passive promotion, datacenter failover drill
- **Common Symptoms**: single cloud region outage took the entire online game offline for hours
- **Example Prompt**: Rehearse Regional Failover & Active-Passive Promotion with fenced primary demotion.
- **Owning Roles**: `netcode_backend_engineer`, `release_engineer`, `account_engineer`
- **Guidance**: Test controlled regional promotion with fenced primary demotion and post-failover reconciliation checks.
- **Tradeoff**: Turns region outages from catastrophic incidents into predictable controlled failovers.
- **Verification**: Promote a standby region after simulated primary outage and verify lease takeover, client reconnection, and zero split-brain writes.

### Post-Outage Economic Reconciliation
- **Plain English**: Auditing the complete transaction ledger after any outage to prove every debit equals every credit with zero dupes or vanished coins.
- **Aliases**: economic reconciliation, post-outage ledger audit, double-entry reconciliation
- **Common Symptoms**: after a server crash need mathematical proof no currency was created or lost
- **Example Prompt**: Run Post-Outage Economic Reconciliation proving SUM(debit) == SUM(credit).
- **Owning Roles**: `account_engineer`, `economy_designer`, `security_engineer`
- **Guidance**: Assert SUM(debit) == SUM(credit), CHECK(balance >= 0), and zero orphaned transfers after every chaos drill.
- **Tradeoff**: Provides mathematical proof of economy integrity before reopening live servers.
- **Verification**: Run the double-entry ledger reconciler after chaos drills and assert SUM(debit) == SUM(credit), zero negative balances, and zero orphaned trades.

### Crash-After-Commit Recovery Drill
- **Plain English**: Deliberately killing a server right in the middle of a save or zone transfer to prove recovery leaves zero lost or duplicated progress.
- **Aliases**: crash-after-commit drill, mid-handoff crash test, chaos failover drill
- **Common Symptoms**: recovery code exists on paper but was never tested under a real crash
- **Example Prompt**: Run a Crash-After-Commit Recovery Drill during mid-handoff chaos testing.
- **Owning Roles**: `account_engineer`, `netcode_backend_engineer`, `qa_lead`
- **Guidance**: Automate mid-handoff crash + zombie-write + reconnect-storm drills asserting 0 dupes and 0 lost acked writes.
- **Tradeoff**: Unrehearsed disaster recovery rarely works during a real production outage.
- **Verification**: Inject a process kill immediately after WAL fsync before client ACK and verify client retry resolves cleanly via idempotency lookup.

### Atomic fsync Save-Swap & .bak Fallback
- **Plain English**: Writing to a temporary save first, flushing safely to disk, swapping atomically, and keeping a backup copy just in case.
- **Aliases**: atomic fsync save-swap, bak save fallback, crash-safe local save
- **Common Symptoms**: power flicker while saving corrupted the player local save file
- **Example Prompt**: Implement Atomic fsync Save-Swap & .bak Fallback with truncation fuzz testing.
- **Owning Roles**: `game_programmer`, `account_engineer`
- **Guidance**: Use write .tmp -> flush -> fsync -> atomic rename with rotating .bak fallback and truncation fuzz tests.
- **Tradeoff**: Protects offline and hybrid saves from mid-write power loss and crashes.
- **Verification**: Corrupt the primary save file mid-write and verify loader falls back cleanly to the verified .bak snapshot with zero progress wipe.

### Forward (v1->vN) & Rollback (N->N-1) Migration
- **Plain English**: Keeping checked-in test saves for every shipped version so upgrades run cleanly and emergency rollbacks never corrupt player data.
- **Aliases**: forward rollback save migration, versioned save migration, expand contract ddl
- **Common Symptoms**: game update broke old player saves or a bad patch could not be rolled back
- **Example Prompt**: Verify Forward (v1->vN) & Rollback (N->N-1) Migration using frozen golden fixtures.
- **Owning Roles**: `account_engineer`, `game_programmer`, `release_engineer`
- **Guidance**: Maintain frozen golden fixtures per schema_version and test pure sequential v1->vN migrations in CI.
- **Tradeoff**: Keeps live patches safe and reversible without stranding returning players.
- **Verification**: Migrate fixture saves forward from v1 to current schema and roll back one version, asserting zero field loss or checksum mismatch.

### Deletion Tombstone Anti-Resurrection
- **Plain English**: Keeping a tiny permanent list of deleted-account tombstones that automatically re-applies after any backup restore.
- **Aliases**: deletion tombstone, anti-resurrection tombstone, gdpr backup restore guard
- **Common Symptoms**: restoring a server backup accidentally brought back deleted user accounts
- **Example Prompt**: Verify Deletion Tombstone Anti-Resurrection via telemetry_pipeline.py tombstone.
- **Owning Roles**: `account_engineer`, `policy_analyst`, `security_engineer`
- **Guidance**: Replay deletion_tombstones automatically post-restore and verify via scripts/telemetry_pipeline.py tombstone.
- **Tradeoff**: Ensures GDPR/COPPA deletion requests survive disaster-recovery backup restores.
- **Verification**: Delete an item offline, sync against an older replica snapshot, and assert tombstone precedence prevents the deleted item from resurrecting.

## Production economics

### Cost & Time per Accepted Engine-Ready Asset
- **Plain English**: The single honest production number: total dollars, GPU minutes, and human repair time divided by assets that actually pass QA.
- **Aliases**: cost per accepted asset, accepted-output cost, time per accepted 3d asset, cost per accepted 3d asset
- **Common Symptoms**: cheap AI tool looked fast per click but took 12 retries and 2 hours of cleanup
- **Example Prompt**: Measure Cost & Time per Accepted Engine-Ready Asset across competing 3D pipelines.
- **Owning Roles**: `ai_pipeline_artist`, `game_director`, `release_engineer`
- **Guidance**: Compute (gen_cost + retry_cost + cleanup_cost) / accepted_assets in comparative AI asset benchmarks.
- **Tradeoff**: Exposes hidden retry and artist cleanup costs behind deceptively cheap per-call pricing.
- **Verification**: Aggregate compute, retries, and manual cleanup minutes across a benchmark batch and emit total dollar and wall-clock cost per accepted asset.

### Retry Amplification Factor
- **Plain English**: How many failed attempts it takes on average to get one usable output—critical for honest cost and schedule planning.
- **Aliases**: retry amplification, generation retry multiplier, discard amplification
- **Common Symptoms**: needing 5 tries to get one usable model silently quintupled our budget
- **Example Prompt**: Track Retry Amplification Factor when sizing AI asset generation budgets.
- **Owning Roles**: `ai_pipeline_artist`, `game_director`
- **Guidance**: Track attempts_total / attempts_accepted per asset category and include rejected GPU time in unit cost.
- **Tradeoff**: Prevents wildly optimistic unit-cost estimates that assume 100% first-try acceptance.
- **Verification**: Log total generation attempts divided by accepted assets per category and alert when retry amplification exceeds budgeted multiplier.

### GPU VRAM Occupancy & Ceiling (RTX 5080 16 GB)
- **Plain English**: Measuring exact peak graphics-card memory so local 16 GB workstations stay fast and heavier jobs route cleanly to cloud GPUs.
- **Aliases**: vram occupancy, rtx 5080 16gb ceiling, local vram profile
- **Common Symptoms**: model card says 24 GB VRAM so it crashes or swaps on our local 16 GB GPU
- **Example Prompt**: Profile GPU VRAM Occupancy & Ceiling (RTX 5080 16 GB) vs stock 24 GB TRELLIS.2.
- **Owning Roles**: `ai_pipeline_artist`, `release_engineer`, `technical_artist`
- **Guidance**: Profile peak MiB on local RTX 5080 (16 GB) separately from stock 24 GB reference configs (e.g., pixal3d.cpp vs TRELLIS.2).
- **Tradeoff**: Prevents OOM crashes on local 16 GB GPUs while maximizing $0 local throughput.
- **Verification**: Sample peak GPU memory during local generation/baking runs and assert sustained occupancy stays <= 15.5 GB with zero OOM fallbacks.

### Cloud Burst Compute Economics (Colab G4 96 GB CU/hr)
- **Plain English**: Tracking cloud GPU hourly burn rates, enforcing automatic session shutdown, and bursting to 96 GB only when local 16 GB is exceeded.
- **Aliases**: colab g4 burst economics, compute unit burn rate, cloud gpu burst budget
- **Common Symptoms**: forgot to shut down cloud GPU session and burned through monthly compute units
- **Example Prompt**: Audit Cloud Burst Compute Economics (Colab G4 96 GB CU/hr) and enforce colab stop hygiene.
- **Owning Roles**: `ai_pipeline_artist`, `game_director`, `release_engineer`
- **Guidance**: Enforce colab_guard.py limits, ephemeral runs, and explicit colab stop + 0 active sessions verification.
- **Tradeoff**: Balances 96 GB Blackwell speed against strict daily CU caps and floor reserves.
- **Verification**: Verify colab_guard.py enforces the 80 CU/day cap, >= 200 CU reserve floor, and zero leftover idle sessions after batch completion.

### Inference Throughput & Batch Amortization
- **Plain English**: Keeping a loaded model warm across a planned batch of 5-20 assets to slash startup overhead and compute bills.
- **Aliases**: inference throughput, batch amortization, assets per hour
- **Common Symptoms**: generating 20 props one by one wasted half the time reloading models
- **Example Prompt**: Optimize Inference Throughput & Batch Amortization for 5-20 asset cloud batches.
- **Owning Roles**: `ai_pipeline_artist`, `release_engineer`
- **Guidance**: Amortize model-load overhead across scheduled batches and log wall-clock seconds per asset.
- **Tradeoff**: Requires staged input queues while cutting per-asset startup overhead dramatically.
- **Verification**: Compare per-asset wall-clock time for single-shot vs batched 10-asset runs and confirm cold-start overhead amortizes as predicted.

### Manual Correction Effort Minutes
- **Plain English**: Tracking real minutes spent fixing topology, UVs, weights, or seams so "fast" AI drafts do not hide huge cleanup costs.
- **Aliases**: manual correction effort, dcc cleanup minutes, artist repair overhead
- **Common Symptoms**: AI generated a mesh in 30 seconds but took 3 hours in Blender to fix
- **Example Prompt**: Log Manual Correction Effort Minutes in every comparative 3D benchmark report.
- **Owning Roles**: `ai_pipeline_artist`, `character_artist`, `game_director`
- **Guidance**: Record cleanup minutes per asset alongside automated geometry scores inside benchmark reports.
- **Tradeoff**: Ensures faster generators that produce messy geometry do not win unfairly.
- **Verification**: Record artist cleanup minutes per AI-drafted asset category and verify automated comparison flags pipelines where cleanup exceeds manual authoring time.

### Token Budget & Context Overhead Accounting
- **Plain English**: Measuring how many tokens rules, skills, and MCP schemas consume so the studio stays fast, sharp, and affordable.
- **Aliases**: token budget accounting, context overhead, mcp schema token cost
- **Common Symptoms**: loading massive MCP tool schemas and docs bloated every AI turn cost
- **Example Prompt**: Run Token Budget & Context Overhead Accounting via scripts/model_efficiency.py token-report.
- **Owning Roles**: `studio_curator`, `engine_harness_engineer`
- **Guidance**: Enforce GEMINI.md <=1200 tokens, agent profiles <=800 tokens, and scoped MCP toolset loading.
- **Tradeoff**: Keeps agent reasoning crisp and avoids paying repeatedly for unused context bloat.
- **Verification**: Run model_efficiency.py token-report and assert GEMINI.md <= 1,200 tokens, every agent profile <= 800 tokens, and compact MCP schemas.

### Unit-Cost Greenlight Sizing (Unit Cost x Count + 20%)
- **Plain English**: Multiplying the measured time/cost of one finished asset by the total planned count plus a 20% safety buffer before committing.
- **Aliases**: unit-cost greenlight, production capacity sizing, 20 percent buffer sizing
- **Common Symptoms**: scope looked small on paper until we multiplied asset cost across 100 levels
- **Example Prompt**: Verify Unit-Cost Greenlight Sizing (Unit Cost x Count + 20%) in M0/M1 PRODUCTION.md.
- **Owning Roles**: `game_director`, `ai_pipeline_artist`
- **Guidance**: Require unit-cost greenlight math in M0/M1 PRODUCTION.md before scaling content production.
- **Tradeoff**: Prevents mid-production scope bankruptcy through empirical capacity math.
- **Verification**: Compute projected milestone spend (unit_cost * asset_count * 1.20) and assert M0 owner budget gate blocks unapproved overruns.

### Local-vs-Cloud Burst Routing Threshold
- **Plain English**: A clear rule: run <=16 GB single assets free on local RTX 5080, and burst to 96 GB Colab G4 only for bf16, Linux wheels, or 5-20 asset batches.
- **Aliases**: local vs cloud threshold, rtx 5080 vs colab g4 routing
- **Common Symptoms**: unsure whether to run a 3D job on the local RTX 5080 or burst to Colab G4
- **Example Prompt**: Apply Local-vs-Cloud Burst Routing Threshold per .agents/rules/colab-blackwell-compute.md.
- **Owning Roles**: `ai_pipeline_artist`, `release_engineer`
- **Guidance**: Apply .agents/rules/colab-blackwell-compute.md routing rules with 0 CU local default.
- **Tradeoff**: Maximizes free local GPU utilization while preserving cloud bursts for heavy jobs.
- **Verification**: Test workload routing decisions for <= 16 GB single assets (local RTX 5080) vs > 16 GB or 5-20 asset batches (Colab G4 burst).

### Asset Rejection / Discard Rate Tracking
- **Plain English**: Tracking what percentage of generated assets fail quality gates so weak pipelines get fixed or replaced immediately.
- **Aliases**: asset rejection rate, discard rate tracking, qa pass yield
- **Common Symptoms**: too many generated assets keep failing QA below 5.0/10
- **Example Prompt**: Monitor Asset Rejection / Discard Rate Tracking across benchmark categories.
- **Owning Roles**: `ai_pipeline_artist`, `qa_lead`, `game_director`
- **Guidance**: Log DISCARD (<5.0/10) and PASS (>=8.0/10) rates per generator and category in benchmark history.
- **Tradeoff**: Triggers deep-research redesign automatically when discard rates spike.
- **Verification**: Compute QA discard percentage per generator and category and verify dashboards highlight models with > 40% rejection rates.

### Dedicated Server Cost per CCU-Hour
- **Plain English**: Estimating cloud server spend per concurrent player hour so multiplayer pricing stays sustainable.
- **Aliases**: server cost per ccu-hour, ccu hosting economics, multiplayer cloud cost
- **Common Symptoms**: do not know how much hosting will cost if 1000 players come online at once
- **Example Prompt**: Estimate Dedicated Server Cost per CCU-Hour before approving multiplayer hosting spend.
- **Owning Roles**: `release_engineer`, `netcode_backend_engineer`, `game_director`
- **Guidance**: Model peak CCU, tick-rate density, and Agones autoscale buffer cost before multiplayer launch approval.
- **Tradeoff**: Prevents runaway hosting bills when player counts surge unexpectedly.
- **Verification**: Calculate simulated hourly fleet compute cost divided by peak concurrent players and assert margin stays sustainable under target monetization.

### CI Runner & Artifact Retention Economics
- **Plain English**: Routing lightweight checks to slim/self-hosted runners, canceling outdated runs, and keeping artifact retention short (3 days).
- **Aliases**: ci runner economics, artifact retention budget, self-hosted runner routing
- **Common Symptoms**: GitHub Actions minutes and stored build artifacts are burning quota rapidly
- **Example Prompt**: Enforce CI Runner & Artifact Retention Economics across all workflow YAML files.
- **Owning Roles**: `ci_expert`, `release_engineer`
- **Guidance**: Enforce dynamic runner selection, concurrency cancellation, and retention-days: 3 across all workflows.
- **Tradeoff**: Slashes CI storage and compute burn without weakening automated quality gates.
- **Verification**: Audit GitHub Actions workflows to verify concurrency cancellation, dynamic runner vars, and retention-days <= 3 across all uploaded artifacts.

### Prompt-Turn Cost vs Manual 5-Minute Heuristic
- **Plain English**: Doing quick <=5-minute single-actor editor nudges by hand instead of spending expensive multi-turn AI loops.
- **Aliases**: 5-minute manual heuristic, prompt turn cost heuristic
- **Common Symptoms**: spent 20 minutes prompting an MCP agent to nudge one lamp two inches left
- **Example Prompt**: Apply the Prompt-Turn Cost vs Manual 5-Minute Heuristic during live editor look-dev.
- **Owning Roles**: `engine_harness_engineer`, `game_director`, `studio_curator`
- **Guidance**: Surface the <=5-minute manual heuristic in delegation briefs for live editor sessions.
- **Tradeoff**: Saves wasted tokens and wall-clock minutes on trivial scalar editor tweaks.
- **Verification**: Log total prompt turns and tokens on repetitive editor tasks and flag workflows exceeding the 5-minute manual threshold for macro conversion.

### Render & Bake Wall-Clock Budgeting
- **Plain English**: Setting time budgets for preview vs final renders (fast drafts for layout, full path-traced finals only on locked assets).
- **Aliases**: render bake wall-clock, cycles optix bake budget, turntable render time
- **Common Symptoms**: overnight baking and look-dev renders are blocking iteration speed
- **Example Prompt**: Enforce Render & Bake Wall-Clock Budgeting using previs/draft vs final profiles.
- **Owning Roles**: `art_director`, `technical_artist`, `vork_specialist`
- **Guidance**: Use tiered quality profiles (previs/draft vs final/path) and measure wall-clock seconds per bake.
- **Tradeoff**: Keeps look-dev feedback loops rapid while preserving cinema quality for final milestones.
- **Verification**: Measure headless Cycles/Vork bake wall-clock time on reference assets and assert compliance with per-asset CI timeout budgets.

## Commercial rights

### AI Model Lineage & Weight Provenance
- **Plain English**: Tracking the exact model version, license, and checkpoint file behind every generated asset so commercial ownership is defensible.
- **Aliases**: model lineage, weight provenance, ai model provenance, commercial licensing
- **Common Symptoms**: need proof of exactly which AI model and checkpoint created this asset
- **Example Prompt**: Verify AI Model Lineage & Weight Provenance in asset_pipeline.py legal-brief.
- **Owning Roles**: `policy_analyst`, `security_engineer`, `studio_curator`
- **Guidance**: Record model ID, version, license, and SHA-256 weight provenance in asset_provenance.json and legal-brief.
- **Tradeoff**: Provides auditable legal chain of title for publishers, storefronts, and counsel.
- **Verification**: Audit model manifests to verify every weight file records exact repo URL, pinned commit/digest, base model lineage, and commercial license.

### Full-Chain Transitive Licensing Audit
- **Plain English**: Checking EVERY step in an AI pipeline—preprocessing, encoder, weights, renderer, baker, exporter—so one non-commercial piece never poisons commercial rights.
- **Aliases**: transitive licensing, transitive license audit, full-chain license check, transitive dependencies
- **Common Symptoms**: main AI model is MIT but one hidden helper library inside it is non-commercial
- **Example Prompt**: Run a Full-Chain Transitive Licensing Audit across every 3D pipeline stage.
- **Owning Roles**: `policy_analyst`, `security_engineer`, `studio_curator`
- **Guidance**: Audit all 8 pipeline stages via transitive license checks and hard-block any NC dependency in the chain.
- **Tradeoff**: Eliminates hidden non-commercial dependency traps like nvdiffrast or nvdiffrec.
- **Verification**: Run transitive_license_audit.py across preprocessing through export stages and assert any single NC dependency fails the entire chain.

### Commercial Output Ownership & ToS Rights
- **Plain English**: Verifying that a tool Terms of Service actually grant you clean commercial rights to sell games containing its outputs.
- **Aliases**: commercial output rights, output rights, tos commercial ownership
- **Common Symptoms**: free web tier tool keeps copyright or restricts commercial game sales
- **Example Prompt**: Verify Commercial Output Ownership & ToS Rights before using generated outputs in game/.
- **Owning Roles**: `policy_analyst`, `game_director`
- **Guidance**: Gate free/prototype tiers (e.g., Tripo Free ToS §5.2.1) as non-shipping stand-ins unless policy_analyst clears rights.
- **Tradeoff**: Protects commercial launches from surprise free-tier IP retention clauses.
- **Verification**: Verify vendor ToS records confirm commercial output ownership and zero royalty/attribution traps before clearing a generator for production.

### Territorial License Restrictions (EU/UK/KR)
- **Plain English**: Checking for geographic bans hidden in community AI licenses so your game is legally cleared to sell worldwide.
- **Aliases**: territorial license restrictions, territorial restrictions, geo-restricted model, eu uk kr exclusion
- **Common Symptoms**: an open-weight model forbids shipping games in Europe or the UK or South Korea
- **Example Prompt**: Audit Territorial License Restrictions (EU/UK/KR) across all 3D and motion models.
- **Owning Roles**: `policy_analyst`, `studio_curator`
- **Guidance**: Flag and block geo-restricted models (Hunyuan3D-2.x, HY-Motion 1.0) from worldwide shipping pipelines.
- **Tradeoff**: Prevents accidental illegal distribution in excluded global storefront regions.
- **Verification**: Submit a worldwide shipping target using Hunyuan3D-2.x or HY-Motion 1.0 weights and assert the audit flags EU/UK/KR territorial blockage.

### Non-Commercial Dependency Quarantine (nvdiffrast/nvdiffrec)
- **Plain English**: Hard-blocking non-commercial helper libraries like nvdiffrast §3.3, nvdiffrec §3.3, BRIA RMBG 2.0, and PartField/PartUV from commercial pipelines.
- **Aliases**: nvdiffrast nvdiffrec quarantine, nvdiffrast, nvdiffrec, nc dependency block, section 3.3 nc
- **Common Symptoms**: pipeline accidentally pulled NVIDIA nvdiffrast or nvdiffrec which ban commercial use
- **Example Prompt**: Enforce Non-Commercial Dependency Quarantine (nvdiffrast/nvdiffrec) across all 3D workflows.
- **Owning Roles**: `policy_analyst`, `security_engineer`, `ai_pipeline_artist`
- **Guidance**: Enforce hard-block lists across visual_pipeline.py, option1_3d_guards.py, and asset_pipeline.py legal-brief.
- **Tradeoff**: Blocks NC taint early even when an upstream repo root license is MIT.
- **Verification**: Inject nvdiffrast or nvdiffrec into a synthetic pipeline dependency list and assert hard FAIL under NVIDIA Source Code License §3.3.

### Safe Weight Format Enforcement (.safetensors/GGUF Only)
- **Plain English**: Refusing unsafe Python pickle checkpoints (.pkl/.pt/.pth/.ckpt) and permitting only memory-safe .safetensors, GGUF, or ONNX weights.
- **Aliases**: safe weight format, safetensors gguf only, block pickle weights
- **Common Symptoms**: downloaded model checkpoint uses unsafe .pkl/.pt pickle files that can run malware
- **Example Prompt**: Verify Safe Weight Format Enforcement (.safetensors/GGUF Only) across all model downloads.
- **Owning Roles**: `security_engineer`, `policy_analyst`, `ai_pipeline_artist`
- **Guidance**: Reject .pkl/.pt/.pth/.ckpt extensions in security and asset preflight checks without exception.
- **Tradeoff**: Neutralizes arbitrary code execution malware hidden inside model weight files.
- **Verification**: Feed .pkl, .pt, .pth, and .ckpt weight paths into the provenance validator and assert 100% hard-block enforcement.

### Acceptable Use Policy Domain Bars (Meta DINOv3 §1(b)(v))
- **Plain English**: Checking special Acceptable Use Policy bans (such as Meta DINOv3 §1(b)(v) military/firearms clauses) against your game theme before adoption.
- **Aliases**: aup domain bars, dinov3 1bv, acceptable use policy check
- **Common Symptoms**: an upstream encoder has special subject-matter restrictions in its license
- **Example Prompt**: Check Acceptable Use Policy Domain Bars (Meta DINOv3 §1(b)(v)) against our project genre.
- **Owning Roles**: `policy_analyst`, `security_engineer`
- **Guidance**: Flag Meta DINOv3 §1(b)(v) and similar AUP clauses in legal briefs whenever a project genre touches restricted domains.
- **Tradeoff**: Catches theme-specific license prohibitions that generic SPDX tags overlook.
- **Verification**: Submit a DINOv3-dependent pipeline manifest to the compliance audit and assert Meta DINOv3 §1(b)(v) AUP review gate fires explicitly.

### Steam AI Disclosure Compliance (Jan 2026)
- **Plain English**: Following Steam updated AI disclosure rules accurately—distinguishing shipping AI assets/live generation from offline dev productivity tools.
- **Aliases**: steam ai disclosure, steamstore ai policy, jan 2026 steam ai
- **Common Symptoms**: unsure what must be disclosed on Steam for pre-rendered vs live AI content
- **Example Prompt**: Audit Steam AI Disclosure Compliance (Jan 2026) for our shipping asset manifest.
- **Owning Roles**: `policy_analyst`, `publishing_strategist`
- **Guidance**: Audit shipping asset manifests against Steam AI disclosure requirements via release_compliance_pipeline.py.
- **Tradeoff**: Prevents storefront review rejections and post-launch disclosure violations.
- **Verification**: Verify release_compliance_pipeline.py flags any build containing AI-assisted assets lacking Steam pre-generated AI disclosure metadata.

### EU AI Act Art. 50 Transparency & C2PA
- **Plain English**: Attaching tamper-evident C2PA provenance metadata and clear synthetic-voice/media disclosures required under EU AI Act Art. 50.
- **Aliases**: eu ai act art 50, c2pa provenance, ai transparency marking
- **Common Symptoms**: European release requires machine-readable provenance for synthetic media
- **Example Prompt**: Verify EU AI Act Art. 50 Transparency & C2PA metadata across AI-assisted assets.
- **Owning Roles**: `policy_analyst`, `security_engineer`
- **Guidance**: Require --require-c2pa verification on shipping AI visual/audio manifests and disclose synthetic media cleanly.
- **Tradeoff**: Ensures European regulatory readiness before commercial marketing and release.
- **Verification**: Audit exported AI-assisted media for valid C2PA provenance metadata and EU AI Act Art. 50 disclosure records before public release.

### USCO Human Authorship Ledger
- **Plain English**: Logging substantive human creative direction, paintover, sculpting, and arrangement alongside AI drafts to document copyrightable authorship.
- **Aliases**: usco human authorship, human authorship ledger, copyright human edits
- **Common Symptoms**: need documentation of human creative direction and edits for copyright protection
- **Example Prompt**: Update the USCO Human Authorship Ledger for hybrid AI-assisted hero assets.
- **Owning Roles**: `policy_analyst`, `art_director`
- **Guidance**: Maintain human_authorship_ledger.json recording human edits and creative selection for shipped assets.
- **Tradeoff**: Preserves contemporaneous authorship evidence for copyright counsel review.
- **Verification**: Verify game/compliance/human_authorship_ledger.json records concrete human creative edits per AI-assisted asset to preserve copyrightability.

### Copyleft Authoring-Tool Shipping Boundary (never_ship_in_game)
- **Plain English**: Keeping offline GPL authoring tools strictly outside game/ so exported art stays clean and shipping builds stay copyleft-free.
- **Aliases**: never_ship_in_game, copyleft authoring boundary, gpl boundary
- **Common Symptoms**: making sure GPL Blender addons or QA tools never accidentally land inside the game build
- **Example Prompt**: Verify Copyleft Authoring-Tool Shipping Boundary via audit-third-party-compliance.
- **Owning Roles**: `policy_analyst`, `security_engineer`, `release_engineer`
- **Guidance**: Verify 0 tools/* or quarantined GPL subcomponents inside game/ via audit-third-party-compliance.
- **Tradeoff**: Protects proprietary commercial builds from accidental GPL contamination.
- **Verification**: Scan game/ and product/ build trees via release_compliance_pipeline.py and assert zero quarantined tools/* or GPL/AGPL binaries appear.

### Upstream License-Drift Detection
- **Plain English**: Re-checking upstream LICENSE files automatically before updating any submodule or vendored skill so surprise license flips are caught.
- **Aliases**: upstream license drift, license change audit, spdx drift check
- **Common Symptoms**: an upstream open-source repo switched from MIT to a restrictive license in a new commit
- **Example Prompt**: Run Upstream License-Drift Detection before accepting submodule or skill updates.
- **Owning Roles**: `studio_curator`, `policy_analyst`, `security_engineer`
- **Guidance**: Verify upstream SPDX license parity in studio_curator.py before accepting any update batch.
- **Tradeoff**: Catches silent upstream relicensing before tainted commits enter the repository.
- **Verification**: Mutate a vendored skill's upstream license field in a fixture manifest and assert studio_curator.py flags P0 license drift.

### SPDX 3.0 Software & Asset SBOM
- **Plain English**: Generating a clean machine-readable inventory of every third-party library, font, shader, and asset bundled in the shipping game.
- **Aliases**: spdx 3.0 sbom, software and asset sbom, shipping notice register
- **Common Symptoms**: storefront or publisher asked for a complete list of third-party libraries and licenses
- **Example Prompt**: Generate and audit our SPDX 3.0 Software & Asset SBOM before release.
- **Owning Roles**: `policy_analyst`, `release_engineer`, `asset_scraper`
- **Guidance**: Generate and audit SPDX 3.0 SBOM + THIRD_PARTY_NOTICES.txt via release_compliance_pipeline.py audit-sbom.
- **Tradeoff**: Satisfies enterprise, publisher, and regulatory supply-chain disclosure audits.
- **Verification**: Generate the SPDX 3.0 SBOM artifact and validate JSON schema, exact package/asset license expressions, and zero UNKNOWN licenses.

### Paid API M0 Owner Budget & ToS Gate
- **Plain English**: Requiring explicit owner budget and Terms of Service approval in PRODUCTION.md before calling any paid generation API.
- **Aliases**: paid api m0 gate, owner budget sign-off, confirm-m0-paid-api
- **Common Symptoms**: agent tried to call a paid commercial API without owner approval
- **Example Prompt**: Enforce Paid API M0 Owner Budget & ToS Gate before enabling any paid API bridge.
- **Owning Roles**: `policy_analyst`, `game_director`
- **Guidance**: Block paid APIs by default unless M0 owner budget and --confirm-m0-paid-api approval are recorded.
- **Tradeoff**: Prevents unauthorized spend and unreviewed commercial API terms.
- **Verification**: Attempt to invoke a paid commercial API without --confirm-m0-paid-api approval and assert fail-closed block.

## Game failure analysis

### Reward Loop Displacement (Diablo III AH)
- **Plain English**: When a side system (like an auction house or idle menu) gives better rewards than actually playing the game—hollowing out the fun.
- **Aliases**: reward loop displacement, diablo iii auction house, secondary system displacement
- **Common Symptoms**: players stopped playing the core game because trading or menus gave better rewards faster
- **Example Prompt**: Check our economy for Reward Loop Displacement (Diablo III AH) failure modes.
- **Owning Roles**: `systems_designer`, `economy_designer`, `qa_lead`
- **Guidance**: Verify via economy simulation that core gameplay yields remain strictly superior to passive/market bypasses.
- **Tradeoff**: Prevents secondary markets or passive systems from hollowing out core gameplay motivation.
- **Verification**: Simulate drop-rate vs market-purchase progression ratios and assert playing core gameplay remains faster and more rewarding than bypassing via trading.

### Onboarding & UI Friction Collapse
- **Plain English**: Losing players right at the start due to jargon walls, cluttered HUDs, unclear goals, or clunky controls before the fun loop begins.
- **Aliases**: onboarding friction collapse, ftue drop-off collapse, confusing menu churn
- **Common Symptoms**: new players quit in the first 5 minutes because menus and goals feel overwhelming
- **Example Prompt**: Audit our first five minutes against Onboarding & UI Friction Collapse patterns.
- **Owning Roles**: `ux_researcher`, `systems_designer`, `ui_designer`, `qa_lead`
- **Guidance**: Gate M2/M4 with blind newcomer FTUE playtests and <=4+-1 cognitive-load UI audits.
- **Tradeoff**: Protects Day-1 retention by catching jargon and UI clutter before launch.
- **Verification**: Run blind casual-newcomer FTUE checks over the first 5 minutes and assert goal comprehension without jargon walls or opaque menu detours.

### Endgame Content Exhaustion
- **Plain English**: Players finishing authored content too quickly with no replayable loops, mastery goals, or sustainable sinks left to enjoy.
- **Aliases**: endgame content exhaustion, content drought, post-story burnout
- **Common Symptoms**: engaged players run out of meaningful goals way faster than planned
- **Example Prompt**: Model replayable loops to prevent Endgame Content Exhaustion post-launch.
- **Owning Roles**: `systems_designer`, `economy_designer`, `game_director`
- **Guidance**: Model hours-to-exhaustion and replayable mastery loops during systems/economy milestone reviews.
- **Tradeoff**: Prevents abrupt post-campaign retention cliffs in live or replayable titles.
- **Verification**: Model content consumption hours versus replayable systems and assert post-campaign loops sustain engagement without dead-end content cliffs.

### Progression & Economy Collapse
- **Plain English**: Reward pacing breaking down into either effortless instant maxing or punishing stalls that drain player motivation.
- **Aliases**: progression collapse, economy collapse, broken reward curve
- **Common Symptoms**: players hit max upgrades on day two or hit an impossible grind wall
- **Example Prompt**: Simulate long-horizon cohorts to guard against Progression & Economy Collapse.
- **Owning Roles**: `economy_designer`, `systems_designer`, `qa_lead`
- **Guidance**: Simulate full progression curves via economy_systems_harness.py checking faucet/sink balance across cohorts.
- **Tradeoff**: Catches runaway inflation and punitive grind walls before players hit them.
- **Verification**: Simulate 100-hour player progression cohorts via economy_systems_harness.py and assert gear tiers and currency purchasing power stay bounded.

### Repeat-Play Retention Deficit
- **Plain English**: A game that looks pretty once but lacks the emotional hook, mastery curiosity, or crisp loop that pulls players back for session two.
- **Aliases**: repeat-play retention deficit, low return motivation, flat retention curve
- **Common Symptoms**: players try the game once and have no compelling reason to come back tomorrow
- **Example Prompt**: Test session-two motivation early to catch Repeat-Play Retention Deficit risks.
- **Owning Roles**: `systems_designer`, `game_director`, `publishing_strategist`
- **Guidance**: Validate repeat-play motivation early via external playtests and Day-1/Day-7 cohort retention metrics.
- **Tradeoff**: Surfaces shallow novelty hooks before investing months of full content production.
- **Verification**: Track simulated Day-1/Day-7/Day-30 core-loop milestone completion and flag steep drop-off beats for immediate systems redesign.

### GUI Invalidated-Object Autosave Crash (Factorio FFF-288)
- **Plain English**: Classic Factorio lesson: saving the game while a menu points at a destroyed/changing object causes hidden crashes unless tested together.
- **Aliases**: factorio fff-288, gui invalidated object crash, autosave ui crash, factorio gui autosave
- **Common Symptoms**: game crashed when an autosave fired while inspecting a deleted or closed object in a menu
- **Example Prompt**: Add a GUI Invalidated-Object Autosave Crash (Factorio FFF-288) regression test.
- **Owning Roles**: `systems_designer`, `qa_lead`, `autonomous_qa_engineer`
- **Guidance**: Add automated GUI-open + object-destruction + concurrent-autosave regression tests to QA suites.
- **Tradeoff**: Catches nasty cross-system UI/autosave crash races before release.
- **Verification**: Trigger autosave while a modal GUI references a freshly destroyed entity and assert safe weak-handle cleanup with zero crash.

### Rapid Session-Recreation Backend Collapse (Diablo II:R)
- **Plain English**: Classic Diablo II:R lesson: real players farm and recreate sessions far faster than polite test scripts—overloading centralized services.
- **Aliases**: diablo ii resurrected outage, rapid session recreation, farming backend overload
- **Common Symptoms**: players rapidly resetting runs overloaded the global login and save database
- **Example Prompt**: Load-test against Rapid Session-Recreation Backend Collapse (Diablo II:R) farming bursts.
- **Owning Roles**: `systems_designer`, `netcode_backend_engineer`, `qa_lead`
- **Guidance**: Load-test rapid session create/quit/reconnect bursts and decouple global database writes from hot loops.
- **Tradeoff**: Protects launch weekend uptime against real player farming patterns.
- **Verification**: Simulate rapid match create/leave/recreate loops (10x/min/player) and assert per-account rate limiting and DB write coalescing hold latency flat.

### Unvalidated Market Demand & Differentiation Gap (Concord)
- **Plain English**: Shipping a high-budget title into a crowded market without early evidence of player demand, standout hook, or repeat uptake.
- **Aliases**: concord postmortem, unvalidated market demand, differentiation gap
- **Common Symptoms**: spent years polishing a game without proving players wanted it over existing favorites
- **Example Prompt**: Audit our hook against Unvalidated Market Demand & Differentiation Gap (Concord) lessons.
- **Owning Roles**: `game_director`, `publishing_strategist`, `systems_designer`
- **Guidance**: Require early external playtest demand signals and a clear Design Razor differentiation gate at M0/M2.
- **Tradeoff**: Prevents years of costly polish on an undifferentiated concept.
- **Verification**: Verify M0 concept review documents measurable comparable-title positioning and player differentiation before committing production budget.

### Epistemic Cause Separation (Verified System vs Commercial Outcome)
- **Plain English**: Keeping verified engineering failures (like Factorio/Diablo outages) strictly distinct from commercial outcomes without one proven design cause (like Concord).
- **Aliases**: epistemic cause separation, verified system vs commercial outcome, postmortem epistemic tag, game failure postmortem
- **Common Symptoms**: need to separate proven engineering root causes from speculation about commercial flops
- **Example Prompt**: Preserve Epistemic Cause Separation (Verified System vs Commercial Outcome) in our postmortem catalog.
- **Owning Roles**: `systems_designer`, `qa_lead`, `game_director`
- **Guidance**: Tag every postmortem entry with explicit cause_classification (verified_system_failure vs commercial_outcome_only).
- **Tradeoff**: Stops speculative folklore from masquerading as proven engineering root causes.
- **Verification**: Audit studio/postmortems/catalog.json and assert market-failure entries carry cause_classification='commercial_outcome_only' without fabricated technical root causes.

### Postmortem-to-Automated-Regression Linkage
- **Plain English**: Turning every real-world game failure lesson into a concrete automated test or design checklist gate in our pipeline.
- **Aliases**: postmortem regression linkage, preventative regression test, failure-to-test link
- **Common Symptoms**: we read postmortems once and still shipped the same avoidable mistake
- **Example Prompt**: Generate automated QA checks via Postmortem-to-Automated-Regression Linkage.
- **Owning Roles**: `systems_designer`, `qa_lead`, `autonomous_qa_engineer`
- **Guidance**: Require every cataloged postmortem to specify both design-gate questions and executable regression checks.
- **Tradeoff**: Converts historical industry mistakes into permanent automated studio guards.
- **Verification**: Verify every technical failure case in the postmortem catalog emits at least one concrete executable regression check.

### Mudflation & Sink-Starvation Spiral
- **Plain English**: Currencies pouring in faster than meaningful sinks remove them, destroying the value of rewards and shop items over time.
- **Aliases**: mudflation, sink starvation, runaway currency inflation
- **Common Symptoms**: long-time players hoard millions of coins and prices become meaningless
- **Example Prompt**: Audit our economy for Mudflation & Sink-Starvation Spiral over 100-hour play spans.
- **Owning Roles**: `economy_designer`, `systems_designer`
- **Guidance**: Run Fisher MV=PQ faucet/sink simulations verifying currency velocity stays bounded across long play spans.
- **Tradeoff**: Preserves long-term excitement and value for rewards and shop items.
- **Verification**: Simulate 60 days of faucet vs sink flows and assert net currency inflation stays inside target band without rendering earned currency worthless.

### LiveOps Rollback & Patch-Regression Cascade
- **Plain English**: Deploying live updates without tested rollback paths, causing each emergency hotfix to break another live system.
- **Aliases**: liveops rollback cascade, patch regression cascade, broken hotfix spiral
- **Common Symptoms**: a rushed live patch broke saves and could not be rolled back cleanly
- **Example Prompt**: Rehearse canary rollbacks to prevent a LiveOps Rollback & Patch-Regression Cascade.
- **Owning Roles**: `release_engineer`, `qa_lead`, `systems_designer`
- **Guidance**: Rehearse N->N-1 client/save rollback and canary kill-switches before any live release.
- **Tradeoff**: Turns emergency patch incidents into calm single-click rollbacks.
- **Verification**: Deploy a faulty hot-config in staging, trigger automated rollback, and verify live players recover cleanly with intact save files.

### Premature Scope Creep / Missing Design Razor
- **Plain English**: Expanding a project into too many genres and systems without a sharp core identity or enforceable Cut Order.
- **Aliases**: premature scope creep, missing design razor, unfocused feature bloat
- **Common Symptoms**: team kept adding half-baked systems until nothing felt great or shippable
- **Example Prompt**: Enforce a Design Razor and Cut Order to block Premature Scope Creep / Missing Design Razor.
- **Owning Roles**: `game_director`, `systems_designer`
- **Guidance**: Lock a 1-sentence Design Razor and explicit Cut Order in PRODUCTION.md before exiting M0.
- **Tradeoff**: Protects core polish and ship dates against unfocused feature sprawl.
- **Verification**: Validate PRODUCTION.md contains an explicit single-question Design Razor and verify out-of-scope proposals log Cut Orders before M3.

### Unverified Feel / Paper-Only Playtest Blindspot
- **Plain English**: Treating green scripts or design docs as proof of fun while skipping real hands-on playtesting of controls, pacing, and mood.
- **Aliases**: unverified feel blindspot, paper-only playtest, unplayed game-feel risk
- **Common Symptoms**: every spreadsheet and automated test passed yet the game felt stiff when a human played it
- **Example Prompt**: Keep human hands-on tests open to prevent an Unverified Feel / Paper-Only Playtest Blindspot.
- **Owning Roles**: `systems_designer`, `qa_lead`, `ux_researcher`
- **Guidance**: Keep human hands-on 3Cs feel and emotional-clarity playtests as mandatory explicit gates before milestone sign-off.
- **Tradeoff**: Ensures real player joy and tactile feel are never assumed from green unit tests alone.
- **Verification**: Reject milestone sign-off reports containing only design-doc review without recorded in-engine playthrough telemetry and feel verification.
