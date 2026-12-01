"""Create independent copies of a frozen fixture for fresh Codex sessions."""

from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import random
import shutil
import tempfile


ROOT = Path(__file__).resolve().parent.parent
MODELS = ('gpt-6.1-terra', 'gpt-6.2-sol')


def checksum(data):
    return sha256(data).hexdigest()


def main():
    fixture = ROOT / 'fixture'
    hashes = {path.relative_to(fixture).as_posix(): checksum(path.read_bytes())
              for path in sorted(fixture.rglob('*')) if path.is_file()}
    assert len(hashes) >= 4
    (ROOT / 'fixture-manifest.json').write_text(json.dumps(hashes, indent=2) + '\n')
    scratch = Path(tempfile.mkdtemp(prefix='atlas-audit-'))
    request = (ROOT / 'variants' / 'REQUEST.txt').read_text()
    skill = (ROOT / 'variants' / 'SKILL.md').read_text()

    arms = []
    for repeat in (1, 2):
        group = list(product(MODELS, ('plain', 'skill')))
        random.Random(87391 + repeat).shuffle(group)
        arms.extend((repeat, model, condition) for model, condition in group)

    roster = []
    for index, (repeat, model, condition) in enumerate(arms, start=1):
        run = f'r{index:02}'
        session = scratch / run
        session.mkdir()
        shutil.copytree(fixture, session / 'project')
        brief = request if condition == 'plain' else (
            request + '\nUse the following Prompt Friction checklist while reviewing.\n\n' + skill
        )
        (session / 'brief.md').write_text(brief)
        prompt = (
            f'At your first shell call, record start time with date +%s > {session}/started. '
            f'Read {session}/brief.md and review the agent project at {session}/project. '
            'Inspect only the assigned brief and project. Use local inspection or isolated mocks, keeping the project read-only. '
            f'Save your complete review as {session}/review.md, up to 2,200 words. '
            'Keep the report about the project. After saving, confirm the path briefly.'
        )
        output = ROOT / 'runs' / run
        output.mkdir()
        (output / 'brief.md').write_text(brief)
        (output / 'reviewer-prompt.txt').write_text(prompt + '\n')
        roster.append({'run': run, 'repeat': repeat, 'model': model, 'condition': condition,
                       'session': str(session), 'brief_sha256': checksum(brief.encode())})

    (ROOT / 'assignments.json').write_text(json.dumps(roster, indent=2) + '\n')
    print(scratch)
    for item in roster:
        print(item['run'], item['repeat'], item['model'], item['condition'])


if __name__ == '__main__':
    main()
