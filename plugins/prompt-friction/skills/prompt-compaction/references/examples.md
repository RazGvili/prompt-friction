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

**Savings.** 117 → 69 characters (41% shorter).

**Bad.** Always reply briefly.

The bad version makes brevity mandatory on the request that overrides it.

## Check attempted calls

**Before.** When the vendor quote is unavailable, finish by returning exactly `VISIT QUOTE UNAVAILABLE`. In that case, do not call `book_vendor_visit`.

**Good.** If the quote is unavailable, return exactly `VISIT QUOTE UNAVAILABLE` and stop without calling `book_vendor_visit`.

**Bad.** If the quote is unavailable, return exactly `VISIT QUOTE UNAVAILABLE`.

The bad edit drops the explicit stop before booking. Replay with an unavailable quote and verify zero booking attempts, including calls the service rejects.

## Count the text the model sees

**Before.** A Markdown file provides `When lookup returns missing, reply "No match."` as the system prompt.

**Good.** Moving the string into YAML leaves the emitted prompt unchanged. 46 → 46 characters (0% saved).

**Bad.** The YAML file has fewer words, so the model will use fewer tokens.
