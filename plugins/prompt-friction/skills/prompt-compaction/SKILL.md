---
name: prompt-compaction
description: Shorten agent system prompts and tool descriptions while preserving behavior. Use to rewrite instructions or review a diff that claims to compact them.
---

# Prompt Compaction

## Find the effective text

Compare the full before and after text the model receives in the affected modes. For a diff, read the surrounding rules and any tool descriptions that interact with the edit. Trace generated text to its source. For file edits, change that source and inspect the emitted result. Keep track of any input you cannot verify.

## Compact the wording

Remove filler and merge repetitions that have the same meaning, scope, and required placement. Use one decision per line and consistent names for actions, tools, and states. Use `When …, do …` for a required action, `Only … if …` for a precondition, and `Prefer …` for a default. Keep exceptions explicit and use plain prose for guidance that requires judgment.

Preserve who acts, which facts count, required arguments and exact literals, step order, limits, fallbacks, and stopping conditions. Keep a rule in each place that needs it independently, including when a tool enters later. If a rewrite requires guessing the intended behavior, keep that rule and flag the ambiguity. See [good and bad edits](references/examples.md) for cases where a small rewrite changes a decision.

## Verify and show the edit

Compare an ordinary case and a case at each changed boundary. Use existing tests or replay when available. During replay, compare replies, attempted tool calls, exact arguments, and recorded effects. Inspect required output locations separately and together. In diff review, show a concrete input for any changed behavior.

Give a reviewable diff and make the revised text available in the file or response. Use a diff tool when available. Check that a full patch applies to the original and produces the revised text. Label partial diffs as excerpts. Say which cases you ran, which you checked by inspection, and what remains unverified. Keep the original when the safe revision offers no meaningful gain.

Use a tokenizer for the same model and scope to count tokens in the effective before and after text. A word or character counter can give a labeled fallback. Give numeric counts only from a counter you used. If no counter is available, say savings are unmeasured. Identical effective inputs save zero tokens.
