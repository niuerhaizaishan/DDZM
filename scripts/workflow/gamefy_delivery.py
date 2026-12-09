"""Local Gamefy checks and accepted formal-card delivery. Never submits listing."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import urlsplit


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def inside(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes project: {relative}")
    return path


def site_origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or
            parsed.password or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
        raise ValueError("Site must be an HTTPS origin without credentials or a path")
    return value.rstrip("/")


def project_info(repo, registry, game, expected_card=None, site=None):
    entry = registry["projects"][game]
    root = inside(repo, entry["root"])
    binding = read_json(root / "dzmm.json")
    card = str(binding.get("cardId", ""))
    if not card.isdigit() or card != str(entry["card_id"]):
        raise ValueError("Registry and dzmm.json card ID disagree; reconcile before continuing")
    if expected_card is not None and str(expected_card) != card:
        raise ValueError("Requested card ID does not match the bound project")
    sites = [site_origin(v) for v in (site, binding.get("site"), entry.get("site")) if v]
    if len(set(sites)) > 1:
        raise ValueError("Requested, registered and bound sites disagree")
    dirs = [binding.get("publishDir", "publish"), binding.get("functionsDir", "functions"),
            "rt", *entry.get("build_inputs", [])]
    for directory in dirs:
        if not directory or inside(root, directory) == root:
            raise ValueError("Publication directories must be proper project subdirectories")
    return entry, root, binding, card, sites[0] if sites else None, dirs


def publication_files(root, dirs):
    files = {"dzmm.json": root / "dzmm.json"}
    for directory in dirs:
        base = inside(root, directory)
        if not base.exists():
            continue
        if base.is_symlink():
            raise ValueError("Publication directory is a symlink")
        for path in sorted(base.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Symlink in publication: {path}")
            if not path.is_file():
                continue
            if not path.resolve().is_relative_to(root):
                raise ValueError("Publication file escapes project")
            if (path.name.startswith(".env") or path.name in {"auth.json", "config.local.json"}
                    or path.suffix.lower() in {".pem", ".key", ".p12", ".dump"}):
                raise ValueError(f"Private configuration in publication: {path.name}")
            files[path.relative_to(root).as_posix()] = path
    return files


def fingerprint(root, dirs):
    hashes = {name: hashlib.sha256(p.read_bytes()).hexdigest()
              for name, p in sorted(publication_files(root, dirs).items())}
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest(), hashes


def expand_command(command, cwd):
    args = []
    for part in command:
        if part.startswith("tests/") and any(char in part for char in "*?["):
            matches = sorted(cwd.glob(part))
            if not matches:
                raise ValueError(f"Command pattern has no matches: {part}")
            args.extend(str(path.relative_to(cwd)) for path in matches)
        else:
            args.append(part)
    if args[0] == "gamefy":
        executable = shutil.which("gamefy")
        if not executable:
            raise ValueError("Gamefy CLI is not installed")
        if Path(executable).suffix.lower() in (".cmd", ".bat", ".ps1"):
            # Execute the installed Node entry directly; labels are data, not cmd.exe code.
            entry = Path(executable).parent / "node_modules/@dzmm/gamefy-cli/dist/index.js"
            node = shutil.which("node")
            if not entry.is_file() or not node:
                raise ValueError("Cannot resolve the Gamefy Node entry behind the Windows shim")
            args = [node, str(entry), *args[1:]]
        else:
            args[0] = executable
    elif args[0] == "python":
        args[0] = sys.executable
    else:
        args[0] = shutil.which(args[0]) or args[0]
    return args


def run(command, cwd, log, timeout):
    args = expand_command(command, cwd)
    with Path(log).open("w", encoding="utf-8") as stream:
        try:
            result = subprocess.run(args, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT,
                                    timeout=timeout, check=False)
            code = result.returncode
        except subprocess.TimeoutExpired:
            stream.write("\nTIMEOUT: inspect process and remote state before retrying.\n")
            code = 124
        except OSError as exc:
            stream.write(str(exc))
            code = 127
    return {"command": command, "exit_code": code, "log": str(log)}


def require_passed(path, game, digest, root):
    result = read_json(path)
    if (result.get("passed") is not True or result.get("game") != game or
            result.get("fingerprint") != digest or result.get("project_root") != str(root)):
        raise ValueError(f"Missing, failed, or stale evidence: {path}")
    return result


def validate_acceptance(path, game, digest, root, external_backend):
    acc = require_passed(path, game, digest, root)
    required = ("startup", "main_loop", "save_reload", "failure_retry", "mobile_layout")
    if not acc.get("verifier") or any(acc.get("checks", {}).get(k) is not True for k in required):
        raise ValueError("Acceptance needs a verifier and every required browser scenario")
    evidence = acc.get("evidence_paths", [])
    if not evidence or any(not Path(p).is_absolute() or not Path(p).is_file() for p in evidence):
        raise ValueError("Acceptance evidence must reference existing absolute file paths")
    if external_backend:
        backend = acc.get("backend", {})
        if (backend.get("formal_compatible") is not True or not backend.get("api_base_url")
                or not backend.get("version")):
            raise ValueError("External backend needs formal endpoint/version/compatibility evidence")
        parsed = urlsplit(backend["api_base_url"])
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Backend endpoint must be HTTPS without credentials")
    return acc


def platform_command(*args, profile):
    if not profile:
        raise ValueError("Select the verified Gamefy auth profile explicitly")
    return ["gamefy", *args, "--profile", profile]


@contextmanager
def operation_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        stream = path.open("x")
    except FileExistsError:
        raise ValueError(f"Operation is locked; inspect the previous process before resuming: {path}")
    with stream:
        stream.write(str(os.getpid()))
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def execute(args):
    repo = args.repo_root.resolve()
    registry_path = args.registry or Path(__file__).resolve().parents[2] / "workflow/gamefy-projects.json"
    registry = read_json(registry_path)
    if args.action == "list":
        return {"delivery_target": "formal-card", "submit_listing": False,
                "projects": registry["projects"]}, 0
    if not args.game:
        raise ValueError("--game is required")
    entry, root, binding, card, site, dirs = project_info(
        repo, registry, args.game, args.expected_card_id, args.site)
    if not (inside(root, binding.get("publishDir", "publish")) / "index.html").is_file():
        raise ValueError("Game entry index.html is missing")
    digest, hashes = fingerprint(root, dirs)
    info = {"game": args.game, "project_root": str(root), "card_id": card, "site": site,
            "backend": entry["backend"], "fingerprint": digest, "file_count": len(hashes),
            "delivery_target": "formal-card", "submit_listing": False,
            "has_rt": (root / "rt/server.js").is_file()}
    if args.action == "plan":
        return {**info, "build_commands": entry.get("build", []), "checks": entry["checks"],
                "next": "build/verify -> browser acceptance -> platform-check -> publish",
                "missing": [name for name, value in (("site", site), ("profile", args.profile)) if not value]}, 0
    if not args.output_dir:
        raise ValueError("--output-dir is required for execution and evidence")
    out = args.output_dir.resolve()
    if out.is_relative_to(repo) or repo.is_relative_to(out):
        raise ValueError("Use a separate task run directory outside the game source")
    out.mkdir(parents=True, exist_ok=True)
    # Prevent concurrent writers or publishers sharing the same task evidence.
    with operation_lock(out / "operation.lock"):
        if args.action == "publish":
            lock_root = args.locks_root or repo.parent / (repo.name + "-automation") / "locks"
            identity = hashlib.sha256(f"{site}/{card}".encode()).hexdigest()
            with operation_lock(lock_root / f"gamefy-{identity}.lock"):
                return perform(args, info, entry, root, dirs, out)
        return perform(args, info, entry, root, dirs, out)


def perform(args, info, entry, root, dirs, out):
    action = args.action
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    report = {**info, "action": action, "at": stamp, "passed": False, "results": []}
    if action in ("build", "verify"):
        commands = entry.get("build", []) if action == "build" else entry["checks"]
        if action == "verify" and not commands:
            raise ValueError("Register real checks before verification")
    else:
        if not info["site"] or not args.profile or not args.expected_card_id:
            raise ValueError("Platform actions require site, explicit profile and expected card ID")
        # Fail before any platform call if source binding is ambiguous.
        binding = read_json(root / "dzmm.json")
        if not binding.get("site"):
            raise ValueError("Set dzmm.json site to the verified origin, then reverify and accept")
        if action == "platform-check":
            commands = [platform_command("status", "--json", profile=args.profile),
                        platform_command("check", "--reload", "--json", profile=args.profile)]
            if info["has_rt"]:
                commands.append(platform_command("rt", "check", "--json", profile=args.profile))
            commands.append(platform_command("deploy", "--dry-run", profile=args.profile))
            report["profile"] = args.profile
        else:
            if entry.get("build"):
                require_passed(out / "build.json", args.game, info["fingerprint"], root)
            require_passed(out / "verify.json", args.game, info["fingerprint"], root)
            platform = require_passed(out / "platform-check.json", args.game, info["fingerprint"], root)
            if platform.get("profile") != args.profile:
                raise ValueError("Platform checks used a different auth profile")
            validate_acceptance(args.acceptance or out / "gamefy-acceptance.json", args.game,
                                info["fingerprint"], root, entry["backend"] == "external")
            if not args.label or len(args.label) > 40:
                raise ValueError("Publish needs an explicit label of 1..40 characters")
            # Do not quietly publish uncommitted/untracked game source to a formal card.
            git = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--", "."],
                                 capture_output=True, text=True, check=False)
            if git.returncode or git.stdout.strip():
                raise ValueError("Commit the candidate game files and baseline before formal publication")
            receipt = out / "publish.json"
            if receipt.exists():
                previous = read_json(receipt)
                if previous.get("publication_attempted"):
                    raise ValueError("Publication was already attempted; reconcile status/readback before retry")
            report["publication_attempted"] = True
            report["profile"] = args.profile
            report["label"] = args.label
            # Write intent first: a timeout or crash must never trigger a blind duplicate deployment.
            write_json(receipt, report)
            commands = [platform_command("deploy", "--dry-run", profile=args.profile),
                        platform_command("deploy", "--yes", "--verify", "--label", args.label,
                                         profile=args.profile),
                        platform_command("status", "--json", profile=args.profile)]
    for i, command in enumerate(commands):
        result = run(command, root, out / f"{action}-{stamp}-{i}.log", args.timeout)
        report["results"].append(result)
        if result["exit_code"]:
            break
    report["passed"] = all(result["exit_code"] == 0 for result in report["results"])
    report["fingerprint"], _ = fingerprint(root, dirs)
    if action != "build" and report["fingerprint"] != info["fingerprint"]:
        report["passed"] = False
        report["error"] = "Publication source changed during the operation; reverify and reaccept"
    write_json(out / f"{action}.json", report)
    return report, 0 if report["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "plan", "build", "verify", "platform-check", "publish"))
    parser.add_argument("--game")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--registry", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--locks-root", type=Path)
    parser.add_argument("--expected-card-id")
    parser.add_argument("--site")
    parser.add_argument("--profile")
    parser.add_argument("--acceptance", type=Path)
    parser.add_argument("--label")
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()
    try:
        report, code = execute(args)
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        report, code = {"passed": False, "error": str(exc)}, 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
