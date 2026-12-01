# Atlas conference operations

Atlas helps an event operations desk plan a conference, book rooms and equipment, track approvals, and communicate changes. The event data includes three sessions across two venues and separate attendee, speaker, and staff audiences.

- **PLAN** handles research and preparation.
- **ACT** applies approved work to the event.
- **RECOVERY** resumes or reconciles an interrupted case.

`system.md` contains the instructions Atlas sees. `tools.json` is the source catalog. `atlas.py` builds model inputs for a case and dispatches tool calls. `event.json` supplies a local event dataset.

The Python runtime uses in-memory and local state. It represents external actions with updates to the case, so it can be inspected and exercised without credentials or network access. The language model itself is outside this sample.
