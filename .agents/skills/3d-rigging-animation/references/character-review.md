# Character review stops

Require `python scripts/character_art.py character.json --through texture` first. Use the [review packet](../../character-artist/SKILL.md) after each step and proceed only on PASS.

Read `scripts/character_studio/workflow.txt`. Offer live marker placement or unattended binding. In guide mode use the latest saved revision, replay it through the batch rig command, and compare actual posed vertices. Run the six sample poses plus gameplay extremes, inspect high strain and reject flips or collapse before artistic approval.

1. **skin** Bind the approved low mesh. Inspect normalized weights, influence count, shoulder elevation, forearm twist, deep bends, lids and jaw in the weight and extreme-pose sheets. Compare to the pre-UV proxy bind. Correct weights or add corrective shapes. Any connectivity edit returns to retopo.
2. **animation** Sample contacts, passing poses, extremes and both sides of the loop seam. Compare spacing, foot locks, root displacement and silhouette at native speed and frame by frame. Review a contact sheet and loop boundary independently before export.
3. **engine** Import the exact export into the target build and play it in an active scene. Match the approved camera, compare skin, shading, root motion and transitions, then capture gameplay views and playback frames. Record build, device, engine version, frame timings versus budget and clean import/runtime logs in the recipe and QA handoff. Run the engine audit and full character gate before market grading.
