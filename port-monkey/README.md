# Port Monkey repair review

Use the repair reviewer when a build-failure conversation needs several model calls. The model chooses each part and describes the next one. The reviewer validates complete JSON parts, saves them under numbered IDs, and renders a Markdown report for each source. It keeps partial streams out of the reports.

Put the build rules and runner in a shared text file. Put one build's failure evidence in each case file. Include the exact command or the relevant source excerpt when available. Each request goes through Relay's per-call context checks.

```sh
python3 port-monkey/repair_review.py \
  --relay http://127.0.0.1:18180 --model r730-agent \
  --rules rules.txt --out review compton.txt icmake.txt gimp.txt
```

Use `--relay-route qwen4` with a listener launched with `--directives` to
exercise the same optional triage directive available to editor users. The
route must already be configured on that listener.

Rerun the same command to resume. An input fingerprint protects against mixing results after the rules, log, or model changes. Use a new output directory for a revised case. If a part reaches the output cap, the reviewer asks the model for a shorter complete part. If both attempts reach the cap, increase `--budget` within the Relay server's output limit and rerun. The `--first-budget` option can deliberately reproduce a cutoff, then retry that part with the normal budget.

The Markdown reports are drafts. Each saved part contains an exact line from the case, a separate observation and hypothesis, and a proposed read-only evidence check. The reviewer verifies the quoted line and record structure. The other fields still need technical review. This command does not accept a patch artifact or run a check. A complete report means the evidence request is ready for review.

Keep the numbered JSON parts as the local record, and link the report and build evidence from a Gitea issue when publishing is authorized.
