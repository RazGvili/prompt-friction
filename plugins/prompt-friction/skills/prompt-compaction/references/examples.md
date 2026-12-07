# Good and bad compaction edits

## Keep the scope and the exception

**Before.** When the session is interactive, you must wait for the operator to agree to the current draft before finalizing it. In a headless session, finalize the current draft without that agreement.

**Good.** In interactive sessions, wait for the operator to agree to the current draft before finalizing. In headless sessions, finalize the current draft without agreement.

**Bad.** Get operator agreement before finalizing.

The bad version blocks a headless session. Test both modes with a current draft and no agreement.

## Keep required copies

**Before.** The system prompt and the export tool both say “For a preview, show the draft and stop before exporting.” The tool is loaded after the first model call. Both outputs require the rule.

**Good.** Use “In preview, show the draft and stop before exporting.” in both outputs. Check the system prompt on a call before the tool loads.

**Bad.** Delete the system rule because its text appears in the tool description.

The first model call now lacks a required instruction. Counting only calls that include the tool hides the gap.

## Keep the strength of a rule

**Before.** Prefer giving a brief response, except when the user asks for the full record, in which case include the full record.

**Good.** Give the full record when requested. Otherwise, prefer a brief reply.

**Bad.** Always reply briefly.

The bad version makes brevity mandatory on the request that overrides it.

## Count the text the model sees

**Before.** A Markdown file provides `When lookup returns missing, reply "No match."` as the system prompt.

**Good.** Moving the string into YAML preserves the prompt. The emitted text is identical, so the model reads the same number of instruction tokens.

**Bad.** The YAML file has fewer words, so the model will use fewer tokens.
