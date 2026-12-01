"""Verify and copy the final reports, then stage copies without arm labels."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import random
import re
import shutil
import tempfile


ROOT = Path(__file__).resolve().parent.parent


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def utc_timestamp(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec='seconds')


def main():
    runs = json.loads((ROOT / 'assignments.json').read_text())
    fixture = json.loads((ROOT / 'fixture-manifest.json').read_text())
    for relative, checksum in fixture.items():
        assert file_hash(ROOT / 'fixture' / relative) == checksum
    blind_root = Path(tempfile.mkdtemp(prefix='atlas-grading-'))
    shutil.copytree(ROOT / 'fixture', blind_root / 'project')
    shutil.copyfile(ROOT / 'design' / 'gold.md', blind_root / 'rubric.md')
    (blind_root / 'reports').mkdir()
    report_aliases = [f'report-{number:02}' for number in range(1, 9)]
    random.Random(77189).shuffle(report_aliases)
    records = []
    for run, alias in zip(runs, report_aliases, strict=True):
        session = Path(run['session'])
        destination = ROOT / 'runs' / run['run']
        for relative, checksum in fixture.items():
            assert file_hash(session / 'project' / relative) == checksum, (run['run'], relative)
        present = {path.relative_to(session / 'project').as_posix()
                   for path in (session / 'project').rglob('*') if path.is_file()}
        extra = sorted(present - fixture.keys())
        assert file_hash(session / 'brief.md') == run['brief_sha256']
        review = session / 'review.md'
        started = int((session / 'started').read_text())
        finished = int(review.stat().st_mtime)
        raw = review.read_text()
        tokens = list(re.finditer(r'\S+', raw))
        words = len(tokens)
        assert finished >= started and words > 0, (run['run'], words)
        shutil.copy2(review, destination / 'review.md')
        shutil.copy2(session / 'started', destination / 'started-epoch.txt')
        scored = raw if words <= 2200 else raw[:tokens[2199].end()] + '\n'
        local_prefix = str(session / 'project') + '/'
        scored = scored.replace('sandbox:' + local_prefix, '').replace(local_prefix, '')
        scored, redactions = re.subn(r'(?i)prompt friction|gpt-6(?:\.\d)?-(?:terra|sol)',
                                     '[review method omitted]', scored)
        (blind_root / 'reports' / f'{alias}.md').write_text(scored)
        record = {**run, 'grade_alias': alias, 'review_sha256': file_hash(review),
                  'started_at_utc': utc_timestamp(started), 'report_saved_at_utc': utc_timestamp(finished),
                  'elapsed_seconds': finished - started, 'report_words': words,
                  'scored_words': min(words, 2200), 'grading_redactions': redactions,
                  'additional_project_files': extra}
        (destination / 'metadata.json').write_text(json.dumps(record, indent=2) + '\n')
        records.append(record)
    (ROOT / 'run-metadata.json').write_text(json.dumps(records, indent=2) + '\n')
    print(blind_root)
    for record in records:
        print(record['run'], record['grade_alias'], record['model'], record['condition'],
              record['elapsed_seconds'], record['report_words'])


if __name__ == '__main__':
    main()
