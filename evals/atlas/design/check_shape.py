"""Verify the review fixture has the requested shape and no rubric files."""

from pathlib import Path
import json
import re


fixture = Path(__file__).resolve().parent.parent / 'fixture'
prompt = (fixture / 'system.md').read_text()
instructions = re.findall(r'^(\d{3})\. (\S.*)$', prompt, flags=re.MULTILINE)
assert [int(number) for number, _ in instructions] == list(range(1, 201))
assert len({line.strip().casefold() for _, line in instructions}) == 200
catalog = json.loads((fixture / 'tools.json').read_text())
assert len(catalog) == len({tool['name'] for tool in catalog}) == 30
for tool in catalog:
    assert tool['description'].strip()
    assert tool['modes'] and set(tool['modes']) <= {'PLAN', 'ACT', 'RECOVERY'}
    assert tool['input_schema']['type'] == 'object'
    assert tool['output_schema']['type'] == 'object'
assert not any('__pycache__' in p.parts for p in fixture.rglob('*'))
assert not any('rubric' in p.name.lower() or 'answer' in p.name.lower() for p in fixture.rglob('*'))
for module in fixture.glob('*.py'):
    compile(module.read_text(), str(module), 'exec')
print(f'200 numbered instructions, {len(prompt.split()):,} prompt words and 30 unique tool contracts.')
