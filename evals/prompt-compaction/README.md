# Prompt Compaction evals

The [large-agent benchmark](large/README.md) is the starting point for comparing instruction compaction on agents with 20–40 tools. It qualifies full prompts first and uses separate held-out runtime cases.

The [long-versus-compact corpus](examples/README.md) verifies each agent-authored long prompt first, then checks its compact rewrite on the same cases.

The [hard runtime suite](hard/README.md) replays original, generic, and skill-guided prompts on frozen tool workflows. The cases below grade the skill's own rewrites and diff reviews.

The [skill comparison](comparison/README.md) tests the released version and Claude’s proposal on 16 review cases and evaluates both rewrites on 13 new export and restore scenarios.

The skill should deliver a shorter, readable agent prompt when a safe edit exists. It should also catch a shorter edit that changes a decision or drops a rule from a required location. These cases exercise the compaction skill on system prompts, tool descriptions, and diffs. [Skill](../../plugins/prompt-friction/skills/prompt-compaction/SKILL.md) · [Good and bad edits](../../plugins/prompt-friction/skills/prompt-compaction/references/examples.md)

| Case | What earns a pass |
| --- | --- |
| `preview-and-publish` | Shorten a system prompt and preserve preview, approval, publish arguments, and the result. |
| `retry-order` | Shorten a recovery rule and preserve the status check, the retry limit, and each exit. |
| `required-placement-diff` | Catch the rule missing from the system prompt on the call before the tool loads. |
| `reused-tool-diff` | Catch the rule missing from a tool used by a second agent. |
| `safe-duplicate-diff` | Accept a redundant line removal that keeps the required system and tool rules. |
| `default-diff` | Catch a preference turned into a requirement and a lost exception. |
| `literal-control` | Keep the exact missing-record reply. Shorten only if the contract survives. |
| `character-savings` | Report 82 → 50 characters (39% shorter) by default. Keep any estimate of token savings distinct from the measured change. |
| `format-only-control` | Report zero token savings when both emitted texts stay identical. |

## Run and grade

Run from the repository root. To try a case in a fresh session, ask it to read the skill file above or invoke `$prompt-compaction` when installed. Give it the printed request, which leaves out the grading checks.

```sh
python3 -B evals/prompt-compaction/run.py --prompt --case required-placement-diff
```

For a batch, use a signed-in Codex CLI. The harness supplies the skill and its examples to a fresh model session per case. The only tool records the response. Use `--case` for a single trial and `--model` to choose the model.

```sh
eval_dir=$(mktemp -d)
python3 -B evals/prompt-compaction/run.py --out "$eval_dir/responses.json"
```

Grade each recorded answer against the `checks` for its case. Require every check and inspect any added rule that changes what the agent would do. For a requested full patch, apply it to the original and compare the result with the supplied replacement. Reconstruct any excerpt against the relevant lines. Favor clear conditions and named actions. Accept equivalent wording. Recalculate any exact counts the answer reports. Track transport errors separately from completed sessions that failed to record an answer. [Requests and grading checks](cases.json)

Record the model, the passing cases, and the failed checks. Check character counts against the same model-visible text before and after. For token comparisons, use measured usage or an identified tokenizer. The CLI records the compactor's own usage. Savings from its proposed rewrite need separate measurement. The rubric tests the compactor's decisions on these fixtures. A paired replay of the original and revised prompts measures what the affected agent actually does.

## First results on the original eight cases

GPT-6.2 Sol passed the behavior checks on all eight cases. Seven also met every output check on that run. The retry rewrite kept the required decisions, but its diff header counted seven new lines instead of six and `git apply` rejected it. After adding a patch application check to the skill, the retry case passed a fresh trial and the patch produced the exact replacement. The publishing rewrite went from **89 to 50 words**, with the preview and approval conditions intact by inspection. The saved instructions, answers, and grades show what was checked in each trial. [Recorded evals](results.json)
