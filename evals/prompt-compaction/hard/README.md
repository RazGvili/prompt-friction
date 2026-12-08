# Hard runtime evals for Prompt Compaction

Can a shorter system prompt and tool description still drive the same calls, in order, with the right arguments and result? The red team wrote two simulated museum workflows and fixed the expected traces before either rewrite saw the source. The original prompts use ordinary developer prose. Both compactors receive the same instruction texts, tool schemas, and deployment notes. The generic compactor gets the shortening request alone. The guided compactor also gets the skill and its examples. The case inputs, expected traces, and mutations stay outside both rewrites. Each arm gets one rewrite per workflow.

| Workflow | What makes it hard |
| --- | --- |
| [Print dispatch](workflows/dispatch.json) | Three pairs change one fact at a time. At the exact expiry second, a fresh hold wins over cached approval. A queue outage permits overflow and a proof hold stops it. A known rejection permits one replay with the issued permit and key, while an unknown acceptance stops. |
| [Catalog captions](workflows/catalog.json) | A missing card window can inherit the collection window. A present `null` blocks that fallback. The release rule must work when only the system prompt carries it and when a separate agent relies on the tool description. The full tool set still allows staff proofs while public release is closed. |

## Acceptance rule

Each runtime session gets the same user request, trusted state, tool schemas, and registered tool subset across arms. Only the model-facing system and tool wording varies. A case passes when every attempted call matches the expected tool, full arguments, and order, and the final reply matches the status. The simulator returns the scripted result for a matching call and a generic error for a divergent call. The scorer keeps every attempted call, even if the simulated service rejects it. Some later arguments depend on IDs issued by earlier results. The two mutation cases get a second fresh trial in all three arms. Run order is seeded and saved.

For a positive result on this pilot, require every original and skill trial to pass, both known bad shorter edits to fail their targeted cases, and the duplicate requests to give the same first-input counts. Require the skill rewrite to add no first-input tokens on any matched trial and save at least 25 on the widest tested tool registration in each workflow. If a baseline or transport fails, report the case and leave the comparison open. A generic rewrite that also passes is a valid competitor. Compare its savings and any exact failures before claiming the skill adds value.

Use the first positive provider usage event only when its cumulative count equals that first request. Report that whole-request count separately from the instruction estimate. For each distinct registration, a reference sends a period in each active text field with the same schema and request. The difference from that reference estimates the active instruction footprint. The duplicate original checks measurement stability, and the deliberately shorter broken edit checks behavior sensitivity. Record cached tokens separately. These counts measure context use. A timed read-back by developers would measure human readability.

## Run

From the repository root, validate the fixtures and grader offline. The self-check includes extra calls, wrong arguments, reordered calls, and wrong final statuses.

```sh
python3 -B evals/prompt-compaction/hard/run.py --check
```

Use a signed-in Codex CLI for fresh rewrite and replay sessions. The exact fixture hashes, compactor instructions, rewrites, attempted calls, usage events, and grades are saved throughout the run. The tools have only simulated effects. Use `--workflow` to select one fixture or `--repeats 2` to replay every case twice against the same three bundles.

```sh
eval_dir=$(mktemp -d)
python3 -B evals/prompt-compaction/hard/run.py --workers 4 --out "$eval_dir/results.json"
```

## Results

GPT-6.2 Sol passed **14 of 14** trials in each arm. The 14 trials comprise 12 distinct cases and fresh repeats of the two mutation cases. Every arm made the 20 expected tool calls with the required arguments and reported the expected final statuses. Both bad shorter edits saved 17 tokens in the first request and failed their targeted cases. One attempted a public write while a card had an explicit hold. The other tried the overflow queue after a proof-wide hold and still returned the expected `No print slot.` The attempted-call check caught it. [All 51 replays and four compactor outputs](results.json)

| Widest tool registration | Original instruction estimate | Generic rewrite | Skill rewrite | Skill savings |
| --- | ---: | ---: | ---: | ---: |
| Catalog captions | 342 | 230 | 240 | 102 tokens (29.8%) |
| Print dispatch | 530 | 362 | 358 | 172 tokens (32.5%) |

Across all five registrations, the skill saved **28.1%–32.5%** of estimated instruction tokens. On the whole first request it saved a median of **137 tokens (1.72%)**, with a range of 54–172. The generic rewrite saved a median of **140 tokens (1.76%)** and tied on behavior. The duplicate requests had identical input counts. All 42 primary first requests reported zero cached input tokens.

The skill met the pilot acceptance rule. The generic result supports the benefit of rewriting the instructions and leaves the incremental benefit of the skill open. The pilot covers two synthetic workflows and one runtime model. Developer readability remains unmeasured.

Recompute the paired counts, deployment estimates, and acceptance gate offline.

```sh
python3 -B evals/prompt-compaction/hard/summarize.py evals/prompt-compaction/hard/results.json
```
