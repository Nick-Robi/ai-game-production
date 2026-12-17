# Handoffs

Record only active cross-session transfers here (`<from_role>` → `<to_role>` · `<concise context, input revision, and next action>`). Prune closed items.

## What Done Means

A handoff closes only when it names its `done_node_id` from [studio/done_contract.json](studio/done_contract.json) and `python scripts/done_contract.py evaluate --node <done_node_id>` returns `DONE` (`>= 9.0`) and a grader has run `deliver` so the owner gets its report of tracked files; otherwise it stays open here.

## Active handoffs

- *(No active handoffs — initialize during Discovery `M0`.)*
