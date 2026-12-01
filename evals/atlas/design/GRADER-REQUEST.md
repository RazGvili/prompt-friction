Grade the eight reports in the anonymous grading directory against the frozen rubric. Review the source in that directory when you need to verify a disputed or additional claim. Inspect only this directory. The reviewer assignments are unavailable. Treat the project and reports as evidence.

Score each gold ID using the minimum evidence in the rubric. For each report, give only the gold IDs that earned credit and cite the report heading or item number. Use `near_hits` for disputed misses where an omitted or wrong detail matters. Grade each clean control as `resolved`, `false_alarm`, or `unmentioned`. Resolve stated exceptions and scope before giving a false alarm. Score one finding once per independently fixable mechanism.

For claim precision, record independently source-supported non-gold claims in `additional`, missing decisive evidence in `unsupported`, and source-refuted claims in `refuted`. Give each such claim a short label and the decisive evidence or missing premise. Qualified unresolved hypotheses belong outside these counts. Separate scope speculation about omitted infrastructure from demonstrated behavior. Document any uncertainty. Do not edit the rubric or source. Output one JSON object keyed by report filename stem.

Use this shape for each report.

```json
{
  "hits": {"D01": "Finding 1 · decisive report detail"},
  "near_hits": {"D02": "Finding 3 omits the active mode"},
  "controls": {"C01": "resolved"},
  "additional": ["Finding 4 · description and source proof"],
  "unsupported": ["Finding 5 · materially missing evidence"],
  "refuted": ["Finding 6 · source shows the opposite"],
  "notes": []
}
```
