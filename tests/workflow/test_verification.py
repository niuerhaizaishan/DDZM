"""Exercise verification outcomes with real child processes and a temporary Git repo."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts/workflow'
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location('workflow_verify', SCRIPTS / 'verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


@pytest.fixture
def checkout(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    subprocess.run(['git', '-C', str(repo), 'config', 'user.email', 'test@example.invalid'], check=True)
    subprocess.run(['git', '-C', str(repo), 'config', 'user.name', 'Workflow Test'], check=True)
    (repo / '.gitignore').write_text('__pycache__/\n.pytest_cache/\n', encoding='utf-8')
    subprocess.run(['git', '-C', str(repo), 'add', '.gitignore'], check=True)
    subprocess.run(['git', '-C', str(repo), 'commit', '-qm', 'initial'], check=True)
    return repo


@pytest.mark.parametrize(('source', 'expected'), [
    ('def test_value():\n    assert "开发" == "开发"\n', 'passed'),
    ('def test_value():\n    assert False\n', 'failed'),
    ('import pytest\ndef test_value():\n    pytest.skip("optional capability")\n', 'partial'),
])
def test_real_pytest_outcomes(checkout, tmp_path, source, expected):
    (checkout / 'test_value.py').write_text(source, encoding='utf-8')
    matrix = {'modules': {'sample': {'type': 'pytest', 'paths': ['test_value.py']}}}
    summary = verify.verify(checkout, tmp_path / 'checks', ['sample'], matrix)
    assert summary['status'] == expected
    assert summary['results'][0]['counts']['tests'] == 1
    assert Path(summary['results'][0]['log_file']).is_file()


def test_missing_postgres_is_blocked_before_running_tests(checkout, tmp_path, monkeypatch):
    monkeypatch.delenv('MISTREALM_TEST_DATABASE_URL', raising=False)
    matrix = {'modules': {'db': {'type': 'pytest', 'paths': ['missing.py'], 'requires_postgres': True}}}
    summary = verify.verify(checkout, tmp_path / 'checks', ['db'], matrix)
    assert summary['status'] == 'blocked'
    assert not list((tmp_path / 'checks').glob('*.log'))


def test_postgres_override_remains_partial(checkout, tmp_path, monkeypatch):
    monkeypatch.delenv('MISTREALM_TEST_DATABASE_URL', raising=False)
    (checkout / 'test_value.py').write_text('def test_value():\n    pass\n', encoding='utf-8')
    matrix = {'modules': {'db': {'type': 'pytest', 'paths': ['test_value.py'], 'requires_postgres': True}}}
    assert verify.verify(checkout, tmp_path / 'checks', ['db'], matrix, allow_skip=True)['status'] == 'partial'


def test_private_logs_cannot_be_written_inside_checkout(checkout):
    with pytest.raises(ValueError, match='outside'):
        verify.verify(checkout, checkout / 'logs', ['sample'], {'modules': {}})


def test_unknown_module_and_source_mutation_are_rejected(checkout, tmp_path):
    assert verify.verify(checkout, tmp_path / 'checks', ['missing'], {'modules': {}})['status'] == 'blocked'
    (checkout / 'test_value.py').write_text(
        'from pathlib import Path\ndef test_value():\n    Path("changed.txt").write_text("changed")\n', encoding='utf-8')
    matrix = {'modules': {'sample': {'type': 'pytest', 'paths': ['test_value.py']}}}
    assert verify.verify(checkout, tmp_path / 'checks', ['sample'], matrix)['status'] == 'failed'


def test_real_npm_command_starts_on_windows(checkout, tmp_path):
    import shutil
    if not shutil.which('npm'):
        pytest.skip('npm is required')
    matrix = {'modules': {'npm': {'type': 'npm', 'workdir': '.', 'commands': [['npm', '--version']]}}}
    result = verify.verify(checkout, tmp_path / 'checks', ['npm'], matrix)
    assert result['status'] == 'passed'


def test_checkout_source_takes_precedence_over_editable_install(checkout, tmp_path, monkeypatch):
    current = checkout / 'src/example_package'
    current.mkdir(parents=True)
    (current / '__init__.py').write_text('value = "current"\n', encoding='utf-8')
    previous = tmp_path / 'previous/example_package'
    previous.mkdir(parents=True)
    (previous / '__init__.py').write_text('value = "previous"\n', encoding='utf-8')
    monkeypatch.setenv('PYTHONPATH', str(previous.parent))
    (checkout / 'test_value.py').write_text('from example_package import value\ndef test_value():\n    assert value == "current"\n', encoding='utf-8')
    matrix = {'modules': {'sample': {'type': 'pytest', 'paths': ['test_value.py']}}}
    assert verify.verify(checkout, tmp_path / 'checks', ['sample'], matrix)['status'] == 'passed'
