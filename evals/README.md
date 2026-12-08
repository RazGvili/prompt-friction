# Prompt Friction evaluations

| Study | Skill | Result |
| --- | --- | --- |
| [Atlas synthetic agent](atlas/README.md) | v1.1.1 | Sol averaged 14.5/16 defects found with the skill vs. 13/16 with plain review. Terra averaged 8.5/16 in both conditions. |
| [Three-project development benchmark](project-reviews/README.md) | v1.1.0 | The skill found 18/19 predefined defects vs. 12/19 in the same round of plain review. |
| [Checklist experiments](checklist-experiments/README.md) | v1.1.1 and proposed edits | The v1.1.1 checklist stayed in place after the follow-up tests. |
| [Prompt compaction](prompt-compaction/README.md) | Prompt Compaction and a proposed revision | Replays long and compact instructions on the same requests and checks replies, tool calls, and recorded effects. |

The review studies compare fresh Codex reviews with and without the skill. Their scores count verified findings from a predefined list of defects.
