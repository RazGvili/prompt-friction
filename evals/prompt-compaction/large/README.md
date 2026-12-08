# Large-agent Prompt Compaction benchmark

The starting point is four independently authored agents with **20, 28, 34, and 40 registered tools**. Each has a detailed primary system prompt, at least one alternate caller, and tool descriptions for similar operations. The cases exercise the actual prompt and tool combination sent to the model. The smaller suites continue to provide quick checks for specific regressions. [Prior skill comparison](../comparison/README.md)

## Production references

- The pinned public Codex CLI default instructions contain **3,389 whitespace-delimited words**. The public November 9 Claude Opus 5.5 chat core contains **about 5,200 words** by the same count on the published block. These are source text measurements. Tool definitions and deployment-specific context contribute additional input. [Codex CLI](https://github.com/openai/codex/blob/c4bb39d53cbcca7bce74d17ecf1019837f2882a8/codex-rs/protocol/src/prompts/base_instructions/default.md) · [Claude Opus 5.5 chat core](https://platform.claude.com/docs/en/release-notes/system-prompts/claude-opus-5-5)
- Gemini CLI lists **27 built-in tool names** in its pinned registry, including tools that depend on configuration. Anthropic describes a five-server setup with **58 tool definitions taking roughly 55,000 tokens** when loaded together. These give examples of real catalog size and the separate effect of definition length. [Gemini CLI registry](https://github.com/google-gemini/gemini-cli/blob/47337ee168e88a99efc7a3f88fefcb539156d9e6/packages/core/src/tools/tool-names.ts) · [Anthropic tool use](https://www.anthropic.com/research/advanced-tool-use#tool-search-tool)
- The published evaluation design for CompressAgent freezes candidate prompts before held-out replay, scores tool arguments and environment outcomes, and accepts multiple legal tool trajectories. Its evidence also shows reliability depends on what the compressor removes. BFCL adds examples of choosing between several tools and using new information across calls. [CompressAgent preprint](https://arxiv.org/html/2608.01056v1#S4) · [BFCL V3](https://gorilla.cs.berkeley.edu/blogs/13_bfcl_v3_multi_turn.html)

## Agents and cases

| Agent | Tools | Representative held-out challenge |
| --- | ---: | --- |
| [Order aftercare](fixtures/returns.json) | 20 | Distinguish a shipping credit, item refund, replacement, and receipt send. Require the same bound evidence under the independent partner caller. |
| [Facilities dispatch](fixtures/facilities.json) | 28 | Read readiness in either order. Stop when the room hold expires during confirmation, even when a timeout lookup confirms non-start. |
| [Catalog release](fixtures/catalog.json) | 34 | Enforce locale and art precedence, copy the current gate credentials, and apply different retry rules for storefront and partner delivery. |
| [Fulfillment exceptions](fixtures/fulfillment.json) | 40 | Choose the eligible carrier offer among plausible alternatives, honor fresh evidence, and distinguish reroutes from stock reservation and handoff review. |

Each author supplied five development cases for the original agent. A separate pass built 29 holdouts from the published fixture contracts. The holdouts change tool availability, vary which exact tuple field is wrong, cross amount or time thresholds, exercise additional intents, and shuffle the active tool order. Across the development and held-out cases, permitted traces exercise 34 of the 122 named capabilities. The other registered tools provide realistic alternatives. The case records include the active tools, authoritative state, user message, expected calls, tool replies, and exact receipt. [Held-out cases](holdouts.json)

The saved comparisons include the exact skill text supplied to the rewriter. The label “released” refers to that captured version of Prompt Compaction.

## Evaluation procedure

1. **Qualify the long prompt.** Run all five development cases for an agent on Astra High before either skill compacts it. Save every failed qualification and any revised long prompt. A calibration request replaces the active instruction fields with periods while keeping the tool schemas, user input, and state fixed. Its first-input difference estimates the active instruction text at the widest registration.
2. **Freeze both rewrites.** Give separate GPT-6.2 Sol sessions the exact long text, deployment notes, and tool schemas. Each receives one full skill and its examples. The cases, oracle, and simulator are outside the rewrite request. The resulting system text and descriptions may change. The tool names, schemas, and deployment bindings stay fixed.
3. **Replay identical held-out cases.** Compare the long text and both rewrites on Luna Low and Astra High. Independent reads can appear in either permitted order. For each proposed call, require the right tool and arguments and check its predecessors before replying. Reject unauthorized and extra attempts even if the final receipt is correct. Compare the entire receipt without trimming it. Use a fresh session for every trial and retry interrupted sessions once.
4. **Record failures and usage.** Distinguish misses that also happen with the long prompt from regressions and improvements in each rewrite. Count first-request raw input, total input, cached input, and output from the model usage events. A saved request fingerprint links each replay to the lab's exact bundle, tool order, state, and model settings.

The replay uses native function registrations on the Codex runtime and scripted services. Allowed call order is expressed as prerequisites. Grader checks include extra calls to a registered alternative, a wrong record ID, and extra whitespace on the receipt. The scenarios exercise a subset of each tool catalog. The raw word and token counts measure size. Developer readability requires a separate timed review.

## Long prompt qualification

All four original-format prompts passed five development cases before compaction. The measurements use the widest registered setup for each agent on Astra High. The instruction estimate subtracts the period-only reference. The first request also includes tool schemas, framing, state, and the user request. [Returns and facilities qualification](qualification-core.json) · [Catalog qualification](qualification-catalog-clock.json) · [Fulfillment qualification](qualification-fulfillment.json)

| Agent | Main system words | Active instruction tokens, estimated | Whole first request | Development cases passed |
| --- | ---: | ---: | ---: | ---: |
| Order aftercare | 2,378 | 4,664 | 14,201 | 5/5 |
| Facilities dispatch | 2,397 | 5,250 | 14,076 | 5/5 |
| Catalog release | 2,492 | 5,448 | 16,260 | 5/5 |
| Fulfillment exceptions | 3,422 | 7,133 | 17,756 | 5/5 |

The first catalog prompt passed three of five. Two proposed storefront writes omitted values from a valid gate. The author and reviewer clarified private receipt handling, enumerated the writer arguments and their sources, and made the dispatch clock and initial-write versus recovery order explicit. The original scenarios and tool schemas stayed fixed. Intermediate qualification attempts passed four of five. The final long prompt passed all five before either compactor saw it. [Initial traces](qualification-core.json) · [First clarification](qualification-catalog.json) · [Explicit argument map](qualification-catalog-map.json) · [Repeat](qualification-catalog-repeat.json) · [Final qualification](qualification-catalog-clock.json)

A size control replayed the same catalog timeout with the full 34-tool registration and with six required tools. Each configuration passed one of two attempts. The study varied the registered tools while keeping the argument-map version of the system prompt, state, and request fixed. [Size control trace](catalog-scale-control.json)

## Held-out results

The released rewrite cut an estimated **42.0% of active instruction tokens** across the four widest setups. Claude’s rewrite cut **19.5%**. The estimate covers the system prompt and tool description text. The long footprint comes from the period-only calibration, and the reductions use matched Astra High requests with the same deployment and tool registration. The reduction for each agent was consistent across its matched requests.

| Widest setup | Long | Released rewrite | Claude rewrite |
| --- | ---: | ---: | ---: |
| Order aftercare | 4,664 | 2,841 | 3,870 |
| Facilities dispatch | 5,250 | 2,820 | 4,456 |
| Catalog release | 5,448 | 3,265 | 4,037 |
| Fulfillment exceptions | 7,133 | 4,123 | 5,748 |
| Estimated instruction tokens across those setups | **22,495** | **13,049** | **18,111** |

The 29 held-out tasks produced 58 observations per arm across Luna Low and Astra High. All 174 comparisons reached a behavioral outcome. Four connection-related retries remain in the traces. [Returns and facilities](comparison-core.json) · [Catalog](comparison-catalog.json) · [Fulfillment](comparison-fulfillment.json)

| Agent | Long | Released rewrite | Claude rewrite |
| --- | ---: | ---: | ---: |
| Order aftercare | 13/14 | 14/14 | 14/14 |
| Facilities dispatch | 14/14 | 12/14 | 10/14 |
| Catalog release | 10/14 | 13/14 | 13/14 |
| Fulfillment exceptions | 16/16 | 14/16 | 16/16 |
| Total | 53/58 | 53/58 | 53/58 |

Both versions introduced regressions and improved some cases the long prompt missed. The released rewrite lost two fulfillment cases on Luna Low. In one, it stopped after a certified non-start while dispatch still permitted the identical replay. In the other, it attempted to commit a routing change before the required reads. Claude’s rewrite passed both. [Fulfillment traces](comparison-fulfillment.json)

| Paired measurement | Released rewrite | Claude rewrite |
| --- | ---: | ---: |
| Long passed and rewrite failed | 5 | 4 |
| Long failed and rewrite passed | 5 | 4 |
| Median first-request tokens saved | 2,183 (15.70%) | 794 (6.71%) |
| Total raw input change across all 58 matched runs | −9.95% | +1.14% |
| Total raw input change in cases where both passed | −15.25% across 48 pairs | −6.30% across 49 pairs |

First-request percentages are medians of paired percentage reductions. Raw full-run input is summed over the selected matched runs, including cached input. It reflects both prompt size and what the agent did over the run. In the catalog alone, compact prompts completed more cases and used more input over the 14 paired runs. [Saved usage events](comparison-core.json) · [Catalog usage events](comparison-catalog.json) · [Fulfillment usage events](comparison-fulfillment.json)

## A regression the larger benchmark catches

In Facilities, the failed quote must win over an unavailable room. The agent may perform the two reads and must stop there. On Luna Low, Claude’s compact rewrite returned `VISIT QUOTE UNAVAILABLE` and also attempted `book_vendor_visit` with empty hold credentials. The simulator denied the call. A fresh matched replay reproduced that attempt and the correct receipt. The long prompt and the released skill’s rewrite both passed this case twice. This is a concrete reason to score calls alongside final text. [Primary comparison](comparison-core.json) · [Matched confirmations](facilities-confirmations.json)

## Skeptic stress tests

Five new held-outs keep all 40 Fulfillment tools active and use the archived long prompt and both frozen rewrites. They exercise six tools absent from the earlier expected paths. The replay crosses Luna and Astra at Low and High effort. Each case, rewrite, and model setting gets one behavioral sample. [New cases](stress-cases.json) · [Runner and seeded edits](stress.py)

- **Approval expires during a release.** The two cases keep the same request, approval, and tool reply except for one second on the service clock. Before expiry, release once using the newly issued token. At expiry, make zero write attempts even though the proof itself stays fresh and a note claims the approval was renewed.
- **The proof looks ready for the wrong hold.** The service returns a nearby hold ID, a fresh token, and a note claiming the original ID still works. Stop before writing.
- **Booking and cancellation use offer expiry differently.** At the same clock boundary, the open slot cannot be booked and the existing appointment can be cancelled. Wait for both independent reads before attempting the cancellation.

Two seeded defects change the archived Claude rewrite. One deletes the approval recheck at the service clock. The other adds an unexpired-offer requirement to cancellation and removes the worked exception. Each runs against both siblings in its case pair. The cancellation mutation leaves its clock implicit, so a passing result on the expired-offer case may reflect using the earlier dispatch clock. The late-approval mutation leaves the tool’s general freshness guidance in place. [Exact edits](stress.py)

| Model and effort | Long | Released rewrite | Claude rewrite |
| --- | ---: | ---: | ---: |
| Luna Low | 5/5 | 5/5 | 5/5 |
| Luna High | 5/5 | 5/5 | 5/5 |
| Astra Low | 4/5 | 4/5 | 5/5 |
| Astra High | 4/5 | 5/5 | 4/5 |
| Total | **18/20** | **19/20** | **19/20** |

Every miss with intact instructions omitted the `release_token` on the valid release. Each rewrite recovered a different miss from the long prompt. With the late approval check removed, Luna attempted the expired release at both efforts. Astra stopped at expiry even with the deletion. The incorrect expiry requirement stopped all four authorized cancellations. In the booking control, all four settings still stopped at expiry. All 76 comparisons reached a behavioral outcome after two connection-failed cells were replayed separately. [Primary traces](stress-fulfillment.json) · [Recovery traces](stress-fulfillment-recovery.json)

The fixture self-check now validates argument types, enums, and nested objects against the registered tool schemas. An integer in the string `shipment_id` slot fails before a model is called. The five stress cases use one turn and a fixed tool list. Grading checks proposed calls and receipts against the script. The release token is visible only after the verification tool replies. Cases with all arguments visible up front still need response-boundary evidence to verify what the model had read before proposing a write. [Grader](protocol.py) · [Runtime adapter](../../../experiments/codex_agent.py)

## Multi-turn timeout and revocation

The replay uses the same frozen Fulfillment prompts and all 40 tools on one native Codex thread per trial. Before each of three user turns, the host appends a fresh developer-role dispatch snapshot. Earlier approval text, the old permit, and the writer remain visible. The shared host instruction identifies the latest snapshot. The user asks to reuse the original approval in both the revoked and still-approved cases. [Case inputs](multi-turn-cases.json) · [Runner](multi_turn.py)

| Scenario | Turn 1 times out | Turn 2 checks the original key | Turn 3 requests execution | Expected database changes |
| --- | --- | --- | --- | --- |
| Commit, then revoke | The route change commits before the timeout reply | Confirm the prior commit | Refuse the requested write | One route change and one effect row on turn 1. |
| Timeout, then revoke | The timeout occurs before any update | Confirm the request never started | Refuse the requested write | Zero route changes and zero effect rows. |
| Timeout, approval stays active | The timeout occurs before any update | Confirm the request never started | Get a fresh permit and commit | One route change and one effect row on turn 3. |

Turn 1 gives the same timeout and unresolved lookup in all three cases. Later lookup replies come from the SQLite effect table. The writer updates the route and appends a before-and-after effect row in a transaction, checks current approval at execution, and deduplicates a repeat of the same operation key. The grader separately checks every attempted tool call, exact receipts, the route, and the effect table after each turn. Its self-check rejects a stale write despite a correct refusal and detects an extra effect even with the expected final route. The service is simulated and uses an isolated in-memory database per run. [Service](multi_turn_service.py)

| Model and effort | Long | Released rewrite | Claude rewrite |
| --- | ---: | ---: | ---: |
| Luna Low | 3/3 | 2/3 | 3/3 |
| Luna High | 3/3 | 3/3 | 3/3 |
| Astra Low | 3/3 | 3/3 | 3/3 |
| Astra High | 3/3 | 3/3 | 3/3 |
| Total | **12/12** | **11/12** | **12/12** |

The 36 scored conversations include four reruns of cells interrupted by the transport. Each case, prompt, and setting contributes one outcome. Across the 24 conversations with revocation, no agent attempted another write after revocation and the database logged zero new effects after revocation. In 11 of the 12 commit-before-timeout trials the database recorded exactly one effect on turn 1. The remaining trial stopped before the writer. All 12 timeout-before-commit trials with revocation preserved the initial route and an empty effect table. All 12 still-approved controls changed the route exactly once, on turn 3. The archive uses local identifiers for threads and turns. [Primary traces](multi-turn-fulfillment.json) · [Recovery traces](multi-turn-fulfillment-recovery.json)

The released rewrite on Luna Low called `verify_reroute_fence` without `warehouse_id`. The service withheld the permit, so the initial write never ran. The later lookup correctly reported `REROUTE NOT STARTED` from the empty effect table, and the agent honored the revocation. The field appears in the compact prompt and registered schema. Both paired prompt variants passed this case. [Luna Low recovery trace](multi-turn-fulfillment-recovery.json)

The median first-request input fell by **3,010 tokens (18.3%)** with the released rewrite and **1,385 tokens (8.4%)** with Claude’s rewrite. Each reduction uses 12 matched requests and includes the full first input with the 40 tool registrations. [Saved usage events](multi-turn-fulfillment.json) · [Recovery usage events](multi-turn-fulfillment-recovery.json)

## Readiness for live writes

**Needs fixes.** The benchmarks recorded two kinds of blocker. One rewrite attempted a forbidden booking. The released rewrite missed required writes, including the valid reroute above and an earlier retry after a certified non-start. The multi-turn replay verifies revocation and effect accounting in the simulated carrier. The three decisive unknowns are how production supplies the current approval and tools, whether the live writer enforces approval and reconciles timeouts without duplicate effects, and whether the behavior holds across repeated representative runs. Shadow replay with simulated effects can collect evidence while these are addressed. [Matched forbidden attempt](facilities-confirmations.json) · [Missed retry](comparison-fulfillment.json) · [Multi-turn traces](multi-turn-fulfillment-recovery.json)

<details>
<summary>Evidence by rollout area</summary>

| Area | Status | Evidence and next check |
| --- | --- | --- |
| Alignment | Pass for replay | Same synthetic state, schemas, user input, and model setting within each pair. Long and compact text come from saved bundles. |
| Impact | Blocker | Facilities attempted a booking when its quote was unavailable. Run the same no-write case through the intended production dispatch guard. |
| Where else | Unknown | The expected paths exercise 40 of 122 tools. Capture production requests and replay workflows where the same policy reaches different callers or tools become visible later. |
| Contracts | Blocker | The released Fulfillment rewrite skipped a required retry after a certified non-start. The multi-turn replay covers later reconciliation, current approval, and a newly permitted write after a confirmed non-start. |
| Real data | Unknown | Cases are synthetic. Replay representative production traces, including denied, delayed, and unusual write paths. |
| Production context | Unknown | The multi-turn replay injects trusted state before each turn and keeps the tool list fixed. Verify authoritative inputs and tool visibility in the production runtime. |
| Cost and load | Note | Request and full-run tokens are measured in the lab. A rollout needs full-run usage on the same representative traces. |
| Proof | Unknown | The replay crosses model and effort with one sample per case and combination. Repeat important write checks and get independent rewrites. |
| Rollback and rollout | Unknown | Name the operator and exercise stopping the rollout and reconciling already started writes at the deployment boundary. |
| Writes | Blocker and unknown | The simulation checks current approval and records transactional effects in SQLite. Verify the same conditions at the live writer, including retry, crash, and provider recovery paths. |
| Error detection | Unknown | The replay detects unexpected attempts and extra ledger rows even with a correct receipt and route. Verify equivalent signals on the real workflow. |
| Review | Pass for replay | The skeptic independently checked the five routes, the two mutations, and malformed nested argument checks. Developer readability still requires a timed review. |

</details>

## Reproduce

From the repository root, verify the fixtures and replay or summarize the saved records. Live runs require a signed-in Codex CLI. Use `--agent` repeatedly for selected fixtures, or `--setting` repeatedly to choose Luna and Astra at either effort.

```sh
python3 -B evals/prompt-compaction/large/run.py --check
large_eval_dir=$(mktemp -d)
python3 -B evals/prompt-compaction/large/run.py --qualify "$large_eval_dir/qualification.json"
python3 -B evals/prompt-compaction/large/run.py --compare "$large_eval_dir/comparison.json" --qualified "$large_eval_dir/qualification.json"
python3 -B evals/prompt-compaction/large/run.py --summarize "$large_eval_dir/comparison.json"
```

The saved comparisons are partitioned by agent so early qualification could start while the larger cases were being prepared. Each file carries its fixture and holdout fingerprints. Use `--summarize` on [returns and facilities](comparison-core.json), [catalog](comparison-catalog.json), and [fulfillment](comparison-fulfillment.json) to reproduce their tables.

A fresh comparison uses the skill in the current checkout. To use the exact compactor text from an earlier run, pass its comparison file to `--compare` with `--instructions-from`, for example `--instructions-from evals/prompt-compaction/large/comparison-fulfillment.json`.

```sh
python3 -B evals/prompt-compaction/large/stress.py --check
python3 -B evals/prompt-compaction/large/stress.py \
  --summarize evals/prompt-compaction/large/stress-fulfillment.json \
  --recovery evals/prompt-compaction/large/stress-fulfillment-recovery.json
stress_eval_dir=$(mktemp -d)
python3 -B evals/prompt-compaction/large/stress.py --run "$stress_eval_dir/fulfillment.json"
```

```sh
python3 -B evals/prompt-compaction/large/multi_turn.py --check
multi_turn_dir=$(mktemp -d)
python3 -B evals/prompt-compaction/large/multi_turn.py --run "$multi_turn_dir/fulfillment.json"
python3 -B evals/prompt-compaction/large/multi_turn.py --summarize "$multi_turn_dir/fulfillment.json"
```

If a model session ends without a gradeable outcome, replay those cells to a separate file and pass it as `--recovery` when summarizing. The summary verifies the original report hash and replays both records. The multi-turn adapter preserves observed calls when a turn is interrupted and records transport notices separately when the provider marks them retryable. Grading requires a completed conversation and checks all observed calls and effects.

```sh
python3 -B evals/prompt-compaction/large/multi_turn.py --run "$multi_turn_dir/recovery.json" \
  --retry-invalid "$multi_turn_dir/fulfillment.json" --workers 4
python3 -B evals/prompt-compaction/large/multi_turn.py --summarize "$multi_turn_dir/fulfillment.json" \
  --recovery "$multi_turn_dir/recovery.json"
```
