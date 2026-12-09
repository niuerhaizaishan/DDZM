"""Run repository checks and keep private logs outside the checkout."""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + f'.{os.getpid()}.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temporary, path)


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True, encoding='utf-8').strip()


def read_config(path, repo):
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8-sig'))
    config = json.loads((repo / 'workflow/project.example.json').read_text(encoding='utf-8-sig'))
    config['repo_root'] = str(repo.resolve())
    config['worktrees_root'] = os.path.expandvars(config['worktrees_root'])
    return config


def fingerprint(repo):
    digest = hashlib.sha256(subprocess.check_output(['git', '-C', str(repo), 'diff', '--binary', 'HEAD']))
    names = subprocess.check_output(['git', '-C', str(repo), 'ls-files', '--others', '--exclude-standard', '-z'])
    for name in sorted(names.decode('utf-8').split('\0')):
        if name:
            path = repo / name
            digest.update(name.encode('utf-8'))
            digest.update(path.read_bytes())
    return digest.hexdigest()


def junit_counts(path):
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == 'testsuite' else root.findall('testsuite')
    counts = {name: sum(int(suite.get(name, 0)) for suite in suites)
              for name in ('tests', 'failures', 'errors', 'skipped')}
    counts['passed'] = counts['tests'] - counts['failures'] - counts['errors'] - counts['skipped']
    return counts


def verify(repo, output, modules, matrix, allow_skip=False):
    repo = repo.resolve()
    output = output.resolve()
    if output.is_relative_to(repo):
        raise ValueError('Verification output must be outside the checkout')
    output.mkdir(parents=True, exist_ok=True)
    before = fingerprint(repo)
    head = git(repo, 'rev-parse', 'HEAD')
    tree = git(repo, 'rev-parse', 'HEAD^{tree}')
    results = []
    for name in modules:
        module = matrix['modules'].get(name)
        if module is None:
            results.append({'module': name, 'status': 'blocked', 'note': 'Unknown test module'})
            continue
        requires_pg = module.get('requires_postgres', False)
        missing_pg = requires_pg and not os.environ.get('MISTREALM_TEST_DATABASE_URL')
        if missing_pg and not allow_skip:
            results.append({'module': name, 'status': 'blocked', 'note': 'Isolated PostgreSQL URL is required'})
            continue
        if module['type'] == 'pytest':
            junit = output / f'pytest-{name}.xml'
            junit.unlink(missing_ok=True)
            command = [sys.executable, '-X', 'utf8', '-m', 'pytest', '-q', '--tb=short',
                       '--disable-warnings', f'--junitxml={junit}', *module['paths']]
            commands = [command]
            cwd = repo
        elif module['type'] == 'npm':
            commands = module['commands']
            if any(not isinstance(command, list) for command in commands):
                raise ValueError('npm commands must be argument arrays')
            cwd = repo / module['workdir']
        else:
            results.append({'module': name, 'status': 'blocked', 'note': 'Unknown check type'})
            continue
        if not cwd.is_dir():
            results.append({'module': name, 'status': 'blocked', 'note': 'Module directory is absent'})
            continue
        for index, command in enumerate(commands):
            command = [shutil.which(command[0]) or command[0], *command[1:]]
            log = output / f'{name}-{index}.log'
            env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
            env['PYTHONPATH'] = str(repo / 'src') + os.pathsep + env.get('PYTHONPATH', '')
            with log.open('w', encoding='utf-8') as stream:
                try:
                    result = subprocess.run(command, cwd=cwd, env=env, stdout=stream,
                                            stderr=subprocess.STDOUT, timeout=3600)
                    code = result.returncode
                except (OSError, subprocess.TimeoutExpired) as error:
                    stream.write(type(error).__name__ + '\n')
                    code = -1
            entry = {'module': name, 'status': 'passed' if code == 0 else 'failed',
                     'exit_code': code, 'log_file': str(log)}
            if module['type'] == 'pytest' and junit.exists():
                entry['counts'] = junit_counts(junit)
                entry['junit_xml'] = str(junit)
                if code == 0 and entry['counts']['skipped']:
                    entry['status'] = 'partial'
            if missing_pg and code == 0:
                entry['status'] = 'partial'
            results.append(entry)
    status = 'passed'
    for candidate in ('partial', 'blocked', 'failed'):
        if any(result['status'] == candidate for result in results):
            status = candidate
    if git(repo, 'rev-parse', 'HEAD') != head or fingerprint(repo) != before:
        status = 'failed'
        results.append({'module': 'checkout', 'status': 'failed', 'note': 'Source changed during verification'})
    return {'timestamp': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
            'head_sha': head, 'tree_sha': tree, 'fingerprint': before,
            'dirty': bool(git(repo, 'status', '--porcelain')), 'status': status, 'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--output-dir', type=Path)
    parser.add_argument('--task-id')
    parser.add_argument('--local-config', type=Path, default=Path('D:/Deepseek/DDZM-automation/project.local.json'))
    parser.add_argument('--modules', nargs='+')
    parser.add_argument('--full', action='store_true')
    parser.add_argument('--allow-skip-postgres', action='store_true')
    args = parser.parse_args()
    repo = args.repo_root
    run_dir = None
    task = None
    if args.task_id:
        if not args.task_id or any(char not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for char in args.task_id):
            parser.error('Invalid task ID')
        config = read_config(args.local_config, repo)
        run_dir = Path(config['automation_root']) / 'runs' / args.task_id
        task = json.loads((run_dir / 'task.json').read_text(encoding='utf-8-sig'))
        repo = Path(task['worktree_path'])
        postgres = run_dir / 'postgres.local.json'
        if postgres.exists() and not os.environ.get('MISTREALM_TEST_DATABASE_URL'):
            os.environ['MISTREALM_TEST_DATABASE_URL'] = json.loads(postgres.read_text(encoding='utf-8-sig'))['url']
    modules = ['full'] if args.full else args.modules or (task or {}).get('modules')
    if not modules:
        parser.error('Specify --modules or --full')
    output = args.output_dir or (run_dir / 'checks' if run_dir else Path(tempfile.mkdtemp(prefix='ddzm-checks-')))
    matrix = json.loads((repo / 'workflow/test-matrix.json').read_text(encoding='utf-8-sig'))
    summary = verify(repo, output, modules, matrix, args.allow_skip_postgres)
    if args.task_id:
        summary['task_id'] = args.task_id
        state_path = run_dir / 'state.json'
        state = json.loads(state_path.read_text(encoding='utf-8-sig'))
        state.update(status='reviewing' if summary['status'] == 'passed' else summary['status'],
                     verify_summary_path=str(output / 'verify-summary.json'),
                     head_sha=summary['head_sha'], tree_sha=summary['tree_sha'],
                     updated_at=summary['timestamp'])
        write_json(state_path, state)
    write_json(output / 'verify-summary.json', summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
