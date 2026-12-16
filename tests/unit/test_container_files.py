"""Static guards for Dockerfile, compose.yaml, .dockerignore and Makefile.

They run without Docker. The container behaviour itself is checked with
`make test`, `make up` and `make check` (see README).
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
COMPOSE = (ROOT / "compose.yaml").read_text(encoding="utf-8")
IGNORE = (ROOT / ".dockerignore").read_text(encoding="utf-8")
MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")


def _stage(name):
    match = re.search(rf"^FROM \S+ AS {name}\n(.*?)(?=^FROM |\Z)", DOCKERFILE, re.S | re.M)
    assert match, name
    return match[1]


def test_base_image_is_slim_official_python_matching_project_minor_version():
    image = re.search(r"^ARG PYTHON_IMAGE=(\S+)", DOCKERFILE, re.M)[1]
    assert re.fullmatch(r"python:3\.14-slim(-\w+)?", image), image
    assert "--platform" not in DOCKERFILE and "platform:" not in COMPOSE


def test_app_stage_runs_unprivileged_with_loopback_free_container_binding():
    app = _stage("app")
    assert "USER drillx" in app
    assert 'CMD ["python", "server.py", "--host", "0.0.0.0", "--port", "8000"]' in app
    assert "PYTHONUNBUFFERED=1" in DOCKERFILE and "WORKDIR /app" in DOCKERFILE
    assert "chown -R drillx:drillx /app/.drillx" in DOCKERFILE


def test_runtime_image_has_no_test_dependencies():
    base_and_app = _stage("base") + _stage("app")
    assert "requirements-dev" not in base_and_app and "pip install" not in base_and_app
    assert "COPY" not in _stage("app")
    for path in ("tests/", "scripts/", "pytest.ini"):
        assert path not in _stage("base")


def test_test_stage_installs_dev_requirements_and_copies_test_inputs():
    test = _stage("test")
    assert "pip install --no-cache-dir -r requirements-dev.txt" in test
    for path in ("tests/", "scripts/", "pytest.ini", "README.md", "docs/", "Dockerfile", "compose.yaml",
                 ".dockerignore", "Makefile"):
        assert path in test, path
    for path in ("server.py", "drillx/", "static/", "source/"):
        assert f"{path} ./" in _stage("base")


def test_copies_normalise_permissions():
    copies = re.findall(r"^COPY .*$", DOCKERFILE, re.M)
    assert copies and all("--chmod=a+rX,go-w" in line for line in copies)


def test_compose_publishes_on_host_loopback_only_with_configurable_port():
    assert '"127.0.0.1:${DRILLX_PORT:-8000}:8000"' in COMPOSE
    assert not re.search(r'^\s*-\s*"?\$\{DRILLX_PORT', COMPOSE, re.M)
    assert "0.0.0.0:" not in COMPOSE


def _service(name):
    """Lines of one service block (indented under `services:`), without comments."""
    match = re.search(rf"^  {name}:\n((?:    .*\n|\s*\n)+)", COMPOSE, re.M)
    assert match, name
    return "\n".join(line.split("#")[0] for line in match[1].splitlines())


def test_compose_volume_is_app_only_and_test_profile_is_isolated():
    app, test = _service("app"), _service("test")
    assert re.search(r"^volumes:\n  drillx-data:", COMPOSE, re.M)
    assert "drillx-data:/app/.drillx" in app
    assert "drillx-data" not in test and "volumes:" not in test
    assert 'profiles: ["test"]' in test
    assert "target: test" in test and "target: app" in app


def test_healthcheck_uses_standard_library_with_timeout():
    for text in (COMPOSE, DOCKERFILE):
        check = re.search(r"urllib\.request.*?/api/health.*?\]", text, re.S)[0]
        assert "timeout=3" in check and "r.status == 200" in check and "{'status': 'ok'}" in check


@pytest.mark.parametrize("pattern", [".drillx/", ".venv/", ".git/", "**/__pycache__/", ".env", "test-results/",
                                     ".pytest_cache/", "**/*.py[cod]"])
def test_dockerignore_excludes_local_and_transient_files(pattern):
    assert pattern in IGNORE.splitlines()


@pytest.mark.parametrize("needed", ["source/", "tests/", "static/", "drillx/", "scripts/", "pytest.ini",
                                    "requirements-dev.txt", "server.py", "*.zip", "*.csv", "*.tfd"])
def test_dockerignore_keeps_inputs(needed):
    lines = [line.strip() for line in IGNORE.splitlines() if line.strip() and not line.startswith("#")]
    assert needed not in lines and f"/{needed}" not in lines


def test_makefile_targets_are_phony_and_use_tabs():
    phony = set(re.search(r"^\.PHONY: (.*)$", MAKEFILE, re.M)[1].split())
    required = {"help", "up", "down", "restart", "logs", "status", "test", "check"}
    assert required <= phony
    targets = set(re.findall(r"^([a-z][a-z-]*):", MAKEFILE, re.M))
    assert targets <= phony | {"PORT", "PROJECT"}, targets - phony
    for line in MAKEFILE.splitlines():
        assert not line.startswith("    "), f"recipe indented with spaces: {line!r}"
    assert "docker compose" in MAKEFILE and "docker-compose" not in MAKEFILE


def test_makefile_never_runs_destructive_or_global_docker_commands():
    forbidden = ["down -v", "down --volumes", "volume rm", "volume prune", "system prune", "image prune",
                 "container prune", "rmi", "docker push", "docker rm ", "builder prune", "--rmi"]
    for word in forbidden:
        assert word not in MAKEFILE, word


def test_make_test_returns_pytest_exit_code_and_skips_app_data():
    recipe = re.search(r"^test:.*?\n((?:\t.*\n)+)", MAKEFILE, re.M)[1]
    assert "--profile test run --rm --no-deps test" in recipe
    assert "|| true" not in recipe and "-" not in recipe.split("\t@")[1][:1]


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_make_help_lists_commands_without_docker():
    result = subprocess.run(["make", "--no-print-directory", "help"], cwd=ROOT, capture_output=True, text=True,
                            timeout=30)
    assert result.returncode == 0, result.stderr
    for target in ("help", "up", "down", "restart", "logs", "status", "test", "check"):
        assert re.search(rf"^  {target} ", result.stdout, re.M), target
    assert "http://localhost:8000" in result.stdout


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_make_help_shows_custom_port():
    result = subprocess.run(["make", "--no-print-directory", "help", "PORT=8001"], cwd=ROOT, capture_output=True,
                            text=True, timeout=30)
    assert "http://localhost:8001" in result.stdout


# --- frontend assets in the image ---------------------------------------------------------------------------

STATIC = ROOT / "static"


def _static_files():
    return sorted(p.relative_to(STATIC).as_posix() for p in STATIC.rglob("*")
                  if p.is_file() and not p.name.startswith("."))


def test_every_static_file_referenced_by_the_server_exists():
    import server
    missing = sorted({name for name in server.STATIC_FILES.values() if not (STATIC / name).is_file()})
    assert missing == []


def test_every_static_file_except_licence_text_is_reachable_through_the_server():
    import server
    served = set(server.STATIC_FILES.values())
    unreachable = [name for name in _static_files() if not name.endswith(".txt") and name not in served]
    assert unreachable == []


def _dockerignore_patterns():
    return [line.strip() for line in IGNORE.splitlines() if line.strip() and not line.lstrip().startswith("#")]


def _ignored(path, patterns):
    """Simplified .dockerignore matching: later patterns win, `!` re-includes, `**/` matches any depth."""
    import fnmatch
    ignored = False
    for pattern in patterns:
        negate = pattern.startswith("!")
        pattern = pattern.lstrip("!").lstrip("/").rstrip("/")
        candidates = {pattern}
        while pattern.startswith("**/"):
            pattern = pattern[3:]
            candidates.add(pattern)
        parts = path.split("/")
        prefixes = ["/".join(parts[:i + 1]) for i in range(len(parts))]   # the file and each parent folder
        hit = any(fnmatch.fnmatchcase(prefix, c) or (c and "/" not in c and fnmatch.fnmatchcase(parts[i], c))
                  for i, prefix in enumerate(prefixes) for c in candidates)
        if hit:
            ignored = not negate
    return ignored


def test_dockerignore_matcher_behaves_on_known_cases():
    patterns = _dockerignore_patterns()
    assert _ignored(".drillx/data.json", patterns) and _ignored("tests/__pycache__/x.pyc", patterns)
    assert _ignored("static/x.log", patterns)
    assert not _ignored("static/js/app.js", patterns)


def test_no_frontend_asset_is_excluded_from_the_docker_context():
    patterns = _dockerignore_patterns()
    excluded = [name for name in _static_files() if _ignored("static/" + name, patterns)]
    assert excluded == []


@pytest.mark.skipif(shutil.which("git") is None or not (ROOT / ".git").exists(),
                    reason="git or the .git folder is not available (for example in the Docker test image)")
def test_no_frontend_asset_is_git_ignored():
    paths = ["static/" + name for name in _static_files()]
    result = subprocess.run(["git", "check-ignore", "--no-index", "-v", *paths], cwd=ROOT, capture_output=True, text=True,
                            timeout=30)
    assert result.returncode == 1, "git-ignored frontend assets:\n" + result.stdout   # 1 = none ignored
