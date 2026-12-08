# Good and bad compaction edits

## Keep the scope and the exception

**Before.** When the session is interactive, you must wait for the operator to agree to the current draft before finalizing it. In a headless session, finalize the current draft without that agreement.

**Good.** In interactive sessions, wait for the operator to agree to the current draft before finalizing. In headless sessions, finalize the current draft without agreement.

**Bad.** Get operator agreement before finalizing.

The bad version blocks a headless session. Test both modes with a current draft and no agreement.

## Keep required copies

**Before.** The system prompt and the export tool both say “For a preview, show the draft and stop before exporting.” The tool is loaded after the first model call.

**Good.** Use “In preview, show the draft and stop before exporting.” in both places. Check the variant for a call before the tool loads.

**Bad.** Delete the system rule because its text appears in the tool description.

The first model call now lacks a required instruction.

## Keep the closing checklist

**Before.** The prompt ends with “Check each reply: every figure came from a tool; no internal name appears; any cap on results is stated.” Each item repeats a rule from an earlier section.

**Bad.** Delete the checklist because every item has a rule above.

The checklist is a step, and its place at the end is its job. Mark this cut CHANGED.

## Keep the copy another source holds

**Before.** The template says “A plugin is installed only if the list call returns it.” A shared block that other agents include says the same in other words.

**Bad.** Delete the template line and rely on the shared block.

The copy at the top of this prompt is gone, and the survivor is text this edit does not own. Mark this cut RISK.

## Keep the strength of a rule

**Before.** Prefer giving a brief response, except when the user asks for the full record, in which case include the full record.

**Good.** Give the full record when requested. Otherwise, prefer a brief reply.

**Bad.** Always reply briefly.

The bad version makes brevity mandatory on the request that overrides it.

## A hedged copy is a different rule

**Before.** One section says “Suggest a follow-up.” A later section says “Suggest a follow-up when useful.”

**Bad.** Delete the second line as a duplicate of the first.

The hedge was the only text that allowed a reply with no follow-up. Count `when useful` before and after.

## Keep the bad example

**Before.** A rule says “Never invent an endpoint.” An example shows a user question, a bad reply with an invented endpoint and parameters, and why it is bad.

**Bad.** Delete the example because the rule already quotes a violation.

The example is the only worked case of the failure. Cut it only with a run on a case that asks for an endpoint.

## A label is not an instruction

**Before.** **Paging (internal, not for the reply):** to get the next page, pass `cursor`.

**Good.** **Paging (internal, not for the reply):** pass `cursor` for the next page.

**Bad.** Page internally: pass `cursor`.

The bad version orders the agent to page, and drops the words that keep the detail out of the reply.

## Do not swap a noun

**Before.** Follow the setup steps the plugin manifest gives.

**Bad.** Follow the setup steps in the README.

The manifest and the README are two sources. The bad version points at a different one.

## Change the format, keep the items

**Before.** A heading “Status emoji”, then seven bullets, one emoji and its meaning each, then a second list of three places where emoji are never used.

**Good.** One line with the seven emoji and meanings, and one line with the three never-cases, in the same order.

All ten items and their order survive. Mark this cut SAFE.

## Count the text the model sees

**Before.** A Markdown file provides `When lookup returns missing, reply "No match."` as the system prompt.

**Good.** Moving the string into YAML preserves the prompt. The rendered text is identical, so the saving is zero tokens.

**Bad.** The YAML file has fewer words, so the model will use fewer tokens.
