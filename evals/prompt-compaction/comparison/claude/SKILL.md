---
name: prompt-compaction
description: Cut tokens from the instructions an agent receives (system prompt, tool descriptions, shared prompt blocks, CLAUDE.md, skill files) without changing what the agent does, or review a diff that claims to. Use for requests to shorten, compress, trim, condense, or reduce the tokens of a prompt. Not for changing or fixing behavior, and not for summarizing conversation history.
---

# Prompt Compaction

A compaction changes wording only. Every rule keeps its condition, strength, scope, and position. Do not add, fix, or drop a rule. Report a defect instead.

## Find the rendered prompts

Edit the source and compare the rendered text. Render each variant the source feeds: every agent and judge that includes it, each conditional section on and off, and each call where the tool set differs. Report any variant you did not render.

## Cut inside rules

Cut words inside a rule. You may change list, table, or numbering format when every item, its order, and its literals survive.

These are not filler: reasons, hedges (`when available`, `usually`), emphasis (capitalized words, emoji, bold), examples (good and bad), and output templates. Cutting one makes the hunk RISK at least.

Delete a copy only when another copy with the same condition, strength, and scope sits in the same section. A copy in another section, in another source, in a closing checklist or reminder, or in a tool description stays. A general rule and a scoped rule are two rules.

Keep the order of sections and rules, including their side of a conditional section. A heading scopes and weights the rules under it: keep its scope words and emphasis, and do not turn a label into an instruction. Keep each rule's form: a prohibition, a precondition, a default, and a required action stay what they are. Do not swap a noun for a near synonym: "the plugin manifest" and "the README" are two sources.

Preserve who acts, which facts count, required arguments, exact literals, step order, limits, fallbacks, and stopping conditions. If a rewrite requires guessing the intended behavior, keep the rule and flag the ambiguity. See [good and bad edits](references/examples.md).

## Check the diff

Count before and after with a command, not by reading: quoted strings, code literals, numbers, emphasis markers, and hedges. Explain each drop.

For each removed or merged line, quote the line that survives and name what the cut drops: a copy, a position, emphasis, an example, a reason, or a hedge. Mark the hunk SAFE when it drops nothing, RISK when the meaning survives and one of those is gone, and CHANGED when a condition, strength, scope, source, form, or literal differs, or a step is gone. Revert CHANGED hunks: restore the original text and delete its replacement. A diff review uses the same marks and gives one input for each CHANGED hunk. Have someone other than the editor mark the hunks.

## Prove the behavior held

Name the eval case that exercises each RISK hunk. Run the original and the revision the same number of times, at least three per case, side by side in the same hour, and compare per run: pass counts and the tools each run called. A harness verdict that folds runs together hides both. Cases that flip when the original runs against itself are noise. Rerun every case that moved on both sides at the same time, ten or more times each, and call it changed only when a significance test (Fisher exact) on those paired runs says so. Runs from different hours drift: do not pool them. A shift in which tools run, with equal pass counts, is a behavior change. When a case changed, revert hunks in groups until it returns, and mark the hunk that brings it back CHANGED. If a judge reads an edited source, grade both sides with the judge on the original text. Keep RISK hunks in a separate patch from SAFE hunks, so a regression can be reverted alone. Without runs, or for a RISK hunk no case exercises, ship SAFE hunks only and list the rest as unproven. Keep the original when the proven saving does not pay for the runs it took.

## Report

Give a diff per source that applies to the original. Give token counts per variant before and after, from the production model's own counter or the input-token usage of one call to it; other models' counters can differ by a third. Without one, say the savings are unmeasured. Give the cases, runs per case, pass counts on both sides, tool-call shifts, and the noise. List unproven hunks, variants not rendered, and defects found and not fixed.
