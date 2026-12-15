---
name: relay-review
description: Review or extend BlackKnight Relay routing, context compaction and blind local model comparisons. Use for regression testing, model evaluation and evidence-based handoffs.
---

Work in blackknight-relay. Read AGENTS.md, router.py, arena.py and test_relay.py. Select one experiment and use the matching template in prompts.md.

1. Record the branch, revision, available aliases, per-slot contexts and output caps. Check the baseline with python -m unittest -v. If a real server is unavailable, keep the result labeled simulated.
2. For routing, trace the alias through discovery, template rendering, token count, summary and final completion. Use distinct backend IDs and contexts to catch mixed routes. Test missing and unknown names separately.
3. For compaction, construct a synthetic transcript with a unique instruction, a late user constraint, an exact path and a tool call/result pair. Force overflow with repeated tool output. Compare protected fields byte for byte and recount the assembled body. Repeat with an oversized user message and expect HTTP 400.
4. For arena, follow README.md. Use a short fixed task that fits both contexts. Score each answer before revealing aliases. Record tie or skip for equivalent or unusable results. Repeat with different tasks and track warm versus cold runs separately.
5. For changes, reproduce the failure, make one scoped correction, run the full suite and inspect the diff. Stop if the same failure repeats twice without new evidence. Document the missing observation.
6. Return the revision, commands, outcomes, unsupported claims, remaining risk and next experiment. Keep raw transcripts out of committed results.
