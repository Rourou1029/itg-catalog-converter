"""Summarize diagnostic artifacts, including jobs which never produced a file."""
import argparse
import json
from pathlib import Path
from converter import CATS


def summarize(root, jobs):
    categories = {}
    for cat in CATS:
        path = root / ('catalog-' + cat) / 'results.json'
        conclusion = jobs.get('diagnostic-' + cat)
        info = {'job': conclusion, 'state': 'missing', 'tested': 0}
        if path.exists():
            try:
                report = json.loads(path.read_text())
                state = report['categories'][cat]
                rows = report['results']
                if len(rows) != state['tested'] or any(row['category'] != cat for row in rows):
                    raise ValueError('inconsistent category or row count')
                info.update(state=state['state'], tested=len(rows))
            except (KeyError, TypeError, ValueError) as exc:
                info.update(state='invalid', error=str(exc))
        if conclusion in ('cancelled', 'timed_out', 'failure', 'skipped'):
            info['artifact_state'] = info['state']
            info['state'] = conclusion
        if conclusion != 'success' and info['state'] == 'finished':
            info.update(state='job_unverified', artifact_state='finished')
        categories[cat] = info
    return {'categories': categories, 'independent_acceptance': 'pending',
            'incomplete': [cat for cat, info in categories.items() if info['state'] != 'finished']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', action='store_true')
    args = parser.parse_args()
    if args.manifest:
        print(json.dumps(list(CATS)))
    else:
        jobs_path = Path('jobs.json')
        jobs = json.loads(jobs_path.read_text()) if jobs_path.exists() else []
        report = summarize(Path('artifacts'), {j['name']: j['conclusion'] for j in jobs})
        Path('rollup.json').write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2))
        raise SystemExit(bool(report['incomplete']))
