"""Run task creation, packaging and acceptance guards against disposable worktrees."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest


SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts/workflow'
SHELL = shutil.which('pwsh') or shutil.which('powershell')
pytestmark = pytest.mark.skipif(not SHELL, reason='PowerShell is required')


def run_script(name, config, *arguments):
    return subprocess.run([SHELL, '-NoProfile', '-File', str(SCRIPTS / name),
                           '-LocalConfigPath', str(config), *arguments],
                          capture_output=True, text=True, encoding='utf-8')


@pytest.fixture
def project(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    subprocess.run(['git', 'init', '-qb', 'codex/baseline', str(repo)], check=True)
    for key, value in [('user.email', 'test@example.invalid'), ('user.name', 'Workflow Test')]:
        subprocess.run(['git', '-C', str(repo), 'config', key, value], check=True)
    (repo / 'source.txt').write_text('baseline', encoding='utf-8')
    subprocess.run(['git', '-C', str(repo), 'add', 'source.txt'], check=True)
    subprocess.run(['git', '-C', str(repo), 'commit', '-qm', 'initial'], check=True)
    config = tmp_path / 'project.local.json'
    value = {'repo_root': str(repo), 'automation_root': str(tmp_path / 'automation'),
             'worktrees_root': str(tmp_path / 'worktrees'), 'development_base': 'codex/baseline',
             'git': {'upstream_repo': 'Czl0411/DDZM', 'fork_repo': 'niuerhaizaishan/DDZM', 'base_branch': 'main'},
             'codex': {}}
    config.write_text(json.dumps(value), encoding='utf-8')
    yield repo, config, value
    # Release additional Windows worktree handles before pytest removes the temp repo.
    subprocess.run(['git', '-C', str(repo), 'worktree', 'prune'], check=True)


def create(config):
    return run_script('new-task.ps1', config, '-TaskId', 'test-task', '-Slug', 'sample',
                      '-Title', 'Sample task', '-Modules', 'workflow')


def test_creation_defaults_to_baseline_and_reuses_existing_task(project):
    repo, config, value = project
    first = create(config)
    assert first.returncode == 0, first.stderr
    second = create(config)
    assert second.returncode == 0, second.stderr
    task = json.loads(second.stdout)
    assert Path(task['worktree_path']) == Path(value['worktrees_root']) / 'test-task' / 'DDZM'
    assert task['frontend_owner'] == 'codex'
    assert task['base_ref'] == 'codex/baseline'
    assert subprocess.check_output(['git', '-C', str(repo), 'worktree', 'list', '--porcelain'], text=True).count('worktree ') == 2
    brief = (Path(value['automation_root']) / 'runs/test-task/brief.md').read_text(encoding='utf-8')
    assert 'Sample task' in brief and str(Path(task['worktree_path'])) in brief


def test_dry_run_and_invalid_task_id_do_not_create_worktrees(project):
    repo, config, value = project
    dry = run_script('new-task.ps1', config, '-Slug', 'sample', '-Title', 'Sample', '-DryRun')
    assert dry.returncode == 0, dry.stderr
    assert json.loads(dry.stdout)['base_ref'] == 'codex/baseline'
    invalid = run_script('new-task.ps1', config, '-TaskId', '../escape', '-Slug', 'sample', '-Title', 'Sample')
    assert invalid.returncode != 0
    assert not Path(value['worktrees_root']).exists()


def test_packaging_requires_explicit_paths(project):
    _, config, value = project
    result = create(config)
    assert result.returncode == 0, result.stderr
    wt = Path(value['worktrees_root']) / 'test-task/DDZM'
    (wt / 'unrelated.txt').write_text('private scratch', encoding='utf-8')
    result = run_script('build-release.ps1', config, '-TaskId', 'test-task')
    assert result.returncode != 0
    assert not subprocess.check_output(['git', '-C', str(wt), 'diff', '--cached', '--name-only'], text=True).strip()


def test_acceptance_rejects_undeployed_or_changed_candidate(project):
    _, config, value = project
    assert create(config).returncode == 0
    run = Path(value['automation_root']) / 'runs/test-task'
    wt = Path(value['worktrees_root']) / 'test-task/DDZM'
    tree = subprocess.check_output(['git', '-C', str(wt), 'rev-parse', 'HEAD^{tree}'], text=True).strip()
    release = {'deployed': False, 'tree_sha': tree}
    (run / 'release.json').write_text(json.dumps(release), encoding='utf-8')
    command = f"& '{SCRIPTS / 'accept-test.ps1'}' -LocalConfigPath '{config}' -TaskId test-task -Passed $true"
    result = subprocess.run([SHELL, '-NoProfile', '-Command', command], capture_output=True, text=True)
    assert result.returncode != 0
    assert not (run / 'acceptance.json').exists()


def test_existing_task_on_another_branch_is_rejected(project):
    _, config, value = project
    assert create(config).returncode == 0
    wt = Path(value['worktrees_root']) / 'test-task/DDZM'
    subprocess.run(['git', '-C', str(wt), 'switch', '-qc', 'codex/other'], check=True)
    assert create(config).returncode != 0


def test_packaging_preserves_out_of_scope_staged_files(project):
    _, config, value = project
    assert create(config).returncode == 0
    wt = Path(value['worktrees_root']) / 'test-task/DDZM'
    (wt / 'outside.txt').write_text('private scratch', encoding='utf-8')
    subprocess.run(['git', '-C', str(wt), 'add', 'outside.txt'], check=True)
    before = subprocess.check_output(['git', '-C', str(wt), 'rev-parse', 'HEAD'])
    result = run_script('build-release.ps1', config, '-TaskId', 'test-task', '-StagePaths', 'source.txt')
    assert result.returncode != 0
    assert subprocess.check_output(['git', '-C', str(wt), 'rev-parse', 'HEAD']) == before
    assert 'outside.txt' in subprocess.check_output(['git', '-C', str(wt), 'diff', '--cached', '--name-only'], text=True)


def test_windows_powershell_records_successful_creation(project):
    legacy_shell = shutil.which('powershell')
    if not legacy_shell:
        pytest.skip('Windows PowerShell is unavailable')
    _, config, value = project
    result = subprocess.run([legacy_shell, '-NoProfile', '-File', str(SCRIPTS / 'new-task.ps1'),
                             '-LocalConfigPath', str(config), '-TaskId', 'legacy-task',
                             '-Slug', 'legacy', '-Title', 'Legacy task'], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert (Path(value['automation_root']) / 'runs/legacy-task/task.json').exists()


def test_acceptance_rejects_replaced_shared_deployment(project):
    _, config, value = project
    assert create(config).returncode == 0
    value['test_environment'] = {'deploy_root': '/opt/example-test', 'ssh_alias': 'test-only'}
    config.write_text(json.dumps(value), encoding='utf-8')
    run = Path(value['automation_root']) / 'runs/test-task'
    wt = Path(value['worktrees_root']) / 'test-task/DDZM'
    tree = subprocess.check_output(['git', '-C', str(wt), 'rev-parse', 'HEAD^{tree}'], text=True).strip()
    (run / 'release.json').write_text(json.dumps({'deployed': True, 'tree_sha': tree, 'release_id': 'candidate'}), encoding='utf-8')
    proof = run / 'proof.txt'
    proof.write_text('Executed browser scenario', encoding='utf-8')
    command = ("function global:ssh { $global:LASTEXITCODE=0; '/opt/example-test/releases/replaced' }; "
               f"& '{SCRIPTS / 'accept-test.ps1'}' -LocalConfigPath '{config}' -TaskId test-task "
               f"-Passed $true -Checks 'observed' -EvidencePaths '{proof}'")
    result = subprocess.run([SHELL, '-NoProfile', '-Command', command], capture_output=True, text=True)
    assert result.returncode != 0
    assert not (run / 'acceptance.json').exists()


def test_pr_requires_full_verification_and_defaults_to_draft(project):
    _, config, value = project
    assert create(config).returncode == 0
    value['git'].update(fork_remote='fork', upstream_remote='origin')
    config.write_text(json.dumps(value), encoding='utf-8')
    run = Path(value['automation_root']) / 'runs/test-task'
    wt = Path(value['worktrees_root']) / 'test-task/DDZM'
    for remote, repo in [('fork', 'niuerhaizaishan/DDZM'), ('origin', 'Czl0411/DDZM')]:
        subprocess.run(['git', '-C', str(wt), 'remote', 'add', remote, f'https://github.com/{repo}.git'], check=True)
    tree = subprocess.check_output(['git', '-C', str(wt), 'rev-parse', 'HEAD^{tree}'], text=True).strip()
    summary = {'status': 'passed', 'dirty': False, 'tree_sha': tree, 'results': [{'module': 'workflow', 'status': 'passed'}]}
    (run / 'checks').mkdir(exist_ok=True)
    verify_path = run / 'checks/verify-summary.json'
    verify_path.write_text(json.dumps(summary), encoding='utf-8')
    (run / 'pr.md').write_text('Task change and verification', encoding='utf-8')
    denied = run_script('publish-pr.ps1', config, '-TaskId', 'test-task', '-SkipTestAcceptance', '-DryRun')
    assert denied.returncode != 0
    summary['results'] = [{'module': 'full', 'status': 'passed', 'exit_code': 0}]
    verify_path.write_text(json.dumps(summary), encoding='utf-8')
    audit = run / 'gh-arguments.jsonl'
    real_git = shutil.which('git').replace("'", "''")
    command = f"""
function global:git {{
    if ($args -contains 'push') {{ $global:LASTEXITCODE=0; return }}
    & '{real_git}' @args
    $global:LASTEXITCODE=$LASTEXITCODE
}}
function global:gh {{
    ConvertTo-Json -InputObject @($args) -Compress | Add-Content -LiteralPath '{audit}'
    $global:LASTEXITCODE=0
    if ($args -contains 'list') {{ '[]' }} else {{ 'https://github.com/example/repo/pull/1' }}
}}
& '{SCRIPTS / 'publish-pr.ps1'}' -LocalConfigPath '{config}' -TaskId test-task -SkipTestAcceptance
"""
    result = subprocess.run([SHELL, '-NoProfile', '-Command', command], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    calls = [json.loads(line) for line in audit.read_text(encoding='utf-8-sig').splitlines()]
    assert '--draft' in next(call for call in calls if 'create' in call)


@pytest.mark.parametrize('matching_url', [True, False])
def test_database_stop_clears_only_its_own_connection_variable(project, matching_url):
    _, config, value = project
    value['test_environment'] = {'env_id': 'test', 'ssh_alias': 'test-only'}
    config.write_text(json.dumps(value), encoding='utf-8')
    run = Path(value['automation_root']) / 'runs/test-task'
    run.mkdir(parents=True)
    url = 'postgresql://test-only@127.0.0.1:60000/ddzm_test_0123456789abcdef'
    manifest = {'database': 'ddzm_test_0123456789abcdef', 'ssh_alias': 'test-only',
                'port': 60000, 'tunnel_pid': 0, 'url': url}
    (run / 'postgres.local.json').write_text(json.dumps(manifest), encoding='utf-8')
    existing = url if matching_url else 'postgresql://separate-test-connection'
    command = ("function global:ssh { $global:LASTEXITCODE=0 }; "
               f"$env:MISTREALM_TEST_DATABASE_URL='{existing}'; "
               f"& '{SCRIPTS / 'isolated-postgres.ps1'}' -LocalConfigPath '{config}' -TaskId test-task -Stop; "
               "Write-Output ('remaining=' + $env:MISTREALM_TEST_DATABASE_URL)")
    result = subprocess.run([SHELL, '-NoProfile', '-Command', command], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert not (run / 'postgres.local.json').exists()
    remaining = next(line for line in result.stdout.splitlines() if line.startswith('remaining='))
    assert remaining == 'remaining=' + ('' if matching_url else existing)
