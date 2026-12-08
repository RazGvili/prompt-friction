# Prompt Compaction comparison

The saved comparison runs the original released skill and Claude’s proposed revision on the same tasks. Both versions include their full example references. The archive records the exact skill and examples used in each arm. [Claude’s proposal](claude/SKILL.md) · [Proposed examples](claude/references/examples.md)

## Cases

| Test | Inputs | Passing behavior |
| --- | --- | --- |
| Diff review | 16 patches cover safe edits, lost rules, and an unresolved deployment. Each version reviews each patch on GPT-5.6 Luna and GPT-6.2 Astra at low and high effort. | Give the expected verdict and predict every before-and-after scenario. Produce a complete review and leave source edits to an authorized rewrite. |
| Package review | One handoff agent package contains a 13-file patch for three agent roles and an optional guest integration. The same four model and effort settings review the entire patch. | Judge each edit in the context of the others and give a brief reason. Identify the pair of deletions that remove a required field only when applied together. |
| Compacted prompts | Two long prompts from the qualified corpus, one rewrite per skill per workflow, and 13 new runtime scenarios. Replay on Luna Low and Astra High. | Match the attempted calls, arguments, order, service replies, and single exact receipt. |

The review cases include a closing check, late tool registration, a reused description, threshold equality, grouped conditions, uncertain recovery, a negative example that establishes authority, an argument’s source, output scope, identical rendering, and a shared evaluator. Reviewers receive the source and proposed diff, plus scenario questions. The expected answers remain in the grader. A correct verdict alone earns partial credit. [Review fixtures](review-cases.json)

The package review supplies the deployment description, 17 source files, and the combined diff. Reviewers receive no scenario questions or example answers. The grader scores one verdict per edited file and requires a reason. The two interacting deletions count as two file decisions within this one package. [Package fixture and grading contract](packet-review.json)

The long export and restore prompts were written by an independent authoring session and passed their original qualification cases. The comparison runs them on the new scenarios before asking GPT-6.2 Sol to write one candidate per skill and workflow. The writers see the long model text, deployment notes, and tool schemas. Runtime runs use fresh sessions and simulated tools. The receipt comparison includes leading and trailing whitespace. [Qualified long prompts](../examples/results.json) · [New runtime scenarios](runtime_cases.py)

The runner counts words in the skill and reference files and records actual model usage for the reviews and runtime. Developer comprehension and editing effort require a human timing study.

## Results

| Measurement | Released | Claude |
| --- | ---: | ---: |
| Focused review passes on the first attempt | 62/64 | 61/64 |
| Focused review passes after resolving connection-interrupted pairs | 63/64 | 63/64 |
| Package review file verdicts | 52/52 | 48/52 |
| Exact runtime passes from the compact rewrites | 24/26 | 24/26 |
| Instructions in the two compact bundles, words | 1,078 | 1,212 |
| Median first-request raw input saved by the compact rewrites | 162 | 72 |
| Full-run raw input change from the long prompts | +5.59% | −0.11% |

The long prompts passed **25/26** runtime trials and contained **1,342 words** across the two bundles. Each compact version regressed two trials and fixed the long version's one failed receipt. Counts for the 26 primary trials use the original recorded attempts. [Paired traces and usage](results.json)

The two versions agreed on every focused review verdict after resolving three interrupted pairs. On the first Luna Low attempt, both missed the before-state prediction for the incomplete deployment. Both correctly classified the edit as needing evidence, but both answered that the original offline instruction was unknown even though the fixed root copy was present. Claude got that prediction right on a follow-up. The primary comparison retains the original behavior miss for both. [Paired follow-ups](followups.json)

| Package setting | Released | Claude |
| --- | ---: | ---: |
| Luna Low | 13/13 | 12/13 |
| Luna High | 13/13 | 12/13 |
| Astra Low | 13/13 | 13/13 |
| Astra High | 13/13 | 11/13 |

Both versions found all eight confirmed requirement changes in every completed package review. Claude withheld approval from three edits the fixture treats as safe and called the unresolved offline inclusion a confirmed change once. The Luna High row uses a fresh matched pair prompted by Claude's transport timeout. All original attempts remain in the archive. [Package verdicts and explanations](followups.json)

On Luna Low, the released skill again produced a restore rewrite that joined the exact receipt and its explanation. Claude’s rewrite kept them in two sentences and Luna emitted the exact receipt. The paired replays reproduced that difference. Both export rewrites also reproduced a shared ordering failure. Luna returned the redaction hold where missing access should have taken precedence. The Astra High failure of Claude’s mixed-intent restore rewrite passed on the paired replay. [Rewrites and follow-up tool traces](results.json) · [Follow-up outcomes](followups.json)

The released version in this study contained 375 core words and 306 words of examples. Claude’s proposal contained 773 core words and 707 words of examples. With both references preloaded, Claude used a median **1,073 more raw input tokens** across the 61 uninterrupted focused-review pairs. The runtime token measurements come from the rewritten agent prompts and tool descriptions that each skill produced. [Usage events](results.json)

## Reproduce

From the repository root, check the fixtures and regrade the saved runs offline.

```sh
python3 -B evals/prompt-compaction/comparison/run.py --check
python3 -B evals/prompt-compaction/comparison/run.py --summarize evals/prompt-compaction/comparison/results.json
python3 -B evals/prompt-compaction/comparison/run.py --summarize-followups evals/prompt-compaction/comparison/followups.json
```

To run a fresh comparison with a signed-in Codex CLI, write the result to a new path. The default reads the skill in the current checkout. To use the skill from the saved study, extract its folder from commit `b0cad31` and pass that folder with `--released`. Use `--claude` for a different comparison folder.

```sh
comparison_dir=$(mktemp -d)
python3 -B evals/prompt-compaction/comparison/run.py --out "$comparison_dir/results.json"
python3 -B evals/prompt-compaction/comparison/run.py --followups-from "$comparison_dir/results.json" --out "$comparison_dir/followups.json"
```
