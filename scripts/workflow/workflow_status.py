"""Inspect workflow prerequisites and worktree ownership without changing checkouts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys

from verify import git, read_config, write_json


def inventory(repo, config):
    baseline = config['development_base']
    records = {}
    for path in (Path(config['automation_root']) / 'runs').glob('*/task.json'):
        task = json.loads(path.read_text(encoding='utf-8-sig'))
        records[str(Path(task['worktree_path']).resolve()).casefold()] = task['task_id']
    output = subprocess.check_output(['git', '-C', str(repo), 'worktree', 'list', '--porcelain', '-z'])
    worktrees = []
    for block in output.decode('utf-8').strip('\0').split('\0\0'):
        fields = dict(line.split(' ', 1) if ' ' in line else (line, True) for line in block.split('\0') if line)
        path = Path(fields['worktree'])
        branch = fields.get('branch', 'detached').removeprefix('refs/heads/')
        item = {'path': str(path), 'branch': branch, 'head': fields['HEAD']}
        if not path.exists():
            item['status'] = 'missing'
            worktrees.append(item)
            continue
        changes = git(path, 'status', '--porcelain').splitlines()
        item['tracked_changes'] = sum(not line.startswith('??') for line in changes)
        item['untracked_entries'] = sum(line.startswith('??') for line in changes)
        item['task_id'] = records.get(str(path.resolve()).casefold())
        item['unique_from_baseline'] = int(git(path, 'rev-list', '--count', f'{baseline}..HEAD'))
        item['remote_tracking_refs'] = git(path, 'for-each-ref', '--contains=HEAD', '--format=%(refname:short)', 'refs/remotes').splitlines()
        item['status'] = 'needs-review'
        if changes:
            item['status'] = 'in-progress'
        elif branch == baseline:
            item['status'] = 'development-baseline'
        elif item['unique_from_baseline'] == 0:
            item['status'] = 'archive-candidate'
        # Untracked source is listed by path only. File contents and private logs stay unread.
        names = subprocess.check_output(['git', '-C', str(path), 'ls-files', '--others', '--exclude-standard', '-z'])
        item['untracked_groups'] = dict(Counter(name.split('/')[0] for name in names.decode('utf-8').split('\0') if name))
        worktrees.append(item)
    return {'baseline': baseline, 'worktrees': worktrees,
            'counts': dict(Counter(item['status'] for item in worktrees))}


def doctor(repo, config):
    checks = []
    for name in ('git', 'gh', 'python', 'node', 'ssh', 'powershell'):
        checks.append({'name': name, 'status': 'passed' if shutil.which(name) else 'failed'})
    for name, command in [('pytest', [sys.executable, '-X', 'utf8', '-m', 'pytest', '--version']),
                          ('gh-auth', ['gh', 'auth', 'status'])]:
        code = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        checks.append({'name': name, 'status': 'passed' if code == 0 else 'failed'})
    for remote, expected in [('origin', config['git']['upstream_repo']), ('fork', config['git']['fork_repo'])]:
        checks.append({'name': remote, 'status': 'passed' if expected in git(repo, 'remote', 'get-url', remote) else 'failed'})
    code = subprocess.run(['git', '-C', str(repo), 'rev-parse', '--verify', config['development_base']],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
    checks.append({'name': 'development-base', 'status': 'passed' if code == 0 else 'failed'})
    proxy = subprocess.run(['git', '-C', str(repo), 'config', '--get', 'http.proxy'], capture_output=True, text=True).stdout.strip()
    if proxy:
        from urllib.parse import urlsplit
        import socket
        parsed = urlsplit(proxy)
        try:
            with socket.create_connection((parsed.hostname, parsed.port or 8080), timeout=2):
                pass
            status = 'passed'
        except OSError:
            status = 'warning'
        checks.append({'name': 'git-proxy', 'status': status})
    return {'checks': checks, 'status': 'failed' if any(item['status'] == 'failed' for item in checks) else 'passed'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['inventory', 'doctor', 'resume'])
    parser.add_argument('--repo-root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--local-config', type=Path, default=Path('D:/Deepseek/DDZM-automation/project.local.json'))
    parser.add_argument('--output', type=Path)
    parser.add_argument('--task-id')
    args = parser.parse_args()
    config = read_config(args.local_config, args.repo_root)
    if args.action == 'inventory':
        report = inventory(args.repo_root, config)
        if not args.output:
            parser.error('Inventory needs --output outside the checkout')
    elif args.action == 'doctor':
        report = doctor(args.repo_root, config)
    else:
        if not args.task_id or any(char not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for char in args.task_id):
            parser.error('Valid --task-id required')
        run = Path(config['automation_root']) / 'runs' / args.task_id
        task = json.loads((run / 'task.json').read_text(encoding='utf-8-sig'))
        state = json.loads((run / 'state.json').read_text(encoding='utf-8-sig'))
        report = {'task': {key: task[key] for key in ('task_id', 'title', 'branch', 'worktree_path')},
                  'status': state['status'], 'last_success_stage': state.get('last_success_stage'),
                  'worktree_exists': Path(task['worktree_path']).exists(),
                  'pr_url': state.get('pr_url')}
    if args.output:
        if args.output.resolve().is_relative_to(args.repo_root.resolve()):
            parser.error('Private report must be outside the checkout')
        write_json(args.output, report)
    if args.action == 'inventory':
        print(json.dumps({'counts': report['counts'], 'report': str(args.output)}, ensure_ascii=False))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report.get('status') == 'failed' else 0


if __name__ == '__main__':
    raise SystemExit(main())
