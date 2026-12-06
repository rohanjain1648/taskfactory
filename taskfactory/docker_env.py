"""Docker layer: build the task environment image and run Harbor-equivalent trials.

The image is built from the *same* environment/Dockerfile that ships inside every
task package, so the factory validates in exactly the environment Harbor builds
(and BuildKit's layer cache makes Harbor's own build nearly free).
"""

from __future__ import annotations

import hashlib
import shutil
import time
import tempfile
import uuid
from pathlib import Path

from .config import Profile
from .util import CommandError, log, read_json, render, run, write_text


def render_dockerfile(profile: Profile, commit: str | None = None) -> str:
    return render(
        "Dockerfile.tmpl",
        repo_name=f"{profile.org}/{profile.name}",
        base_image=profile.base_image,
        workdir=profile.workdir,
        repo_url=profile.url,
        base_commit=commit or profile.base_commit,
        install_cmd=profile.install_cmd,
        system_packages=" ".join(profile.system_packages),
    )


def write_environment_dir(profile: Profile, dest: Path, commit: str | None = None) -> Path:
    write_text(dest / "Dockerfile", render_dockerfile(profile, commit))
    return dest


def image_exists(tag: str) -> bool:
    return run(["docker", "image", "inspect", tag], check=False).returncode == 0


def ensure_image(profile: Profile, work_dir: Path, commit: str | None = None, force: bool = False) -> str:
    commit = commit or profile.base_commit
    # Tag = commit + hash of the rendered Dockerfile, so any environment change forces a rebuild.
    digest = hashlib.sha256(render_dockerfile(profile, commit).encode()).hexdigest()[:8]
    tag = f"taskfactory/{profile.name}:{commit[:12]}-{digest}"
    if image_exists(tag) and not force:
        return tag
    env_dir = write_environment_dir(profile, work_dir / f"env-{commit[:12]}", commit)
    log.info("building environment image %s (commit %s)", tag, commit)
    for attempt in range(1, 4):  # registry / GitHub fetches inside the build can time out transiently
        try:
            run(["docker", "build", "-t", tag, str(env_dir)], timeout=1800)
            break
        except CommandError as exc:
            if attempt == 3:
                raise
            log.warning("docker build failed (attempt %d/3), retrying: %s", attempt, exc.output.strip()[-300:])
            time.sleep(10 * attempt)
    return tag


def docker_run(
    image: str,
    script: str,
    mounts: dict[Path, str] | None = None,
    network: bool = False,
    timeout: float = 900,
) -> tuple[int, str]:
    """Run ``bash -c script`` in a throwaway container. Mount values: '/path' or '/path:ro'."""
    name = f"tf-{uuid.uuid4().hex[:10]}"
    cmd = ["docker", "run", "--rm", "--name", name]
    if not network:
        cmd += ["--network", "none"]
    for host, target in (mounts or {}).items():
        cmd += ["-v", f"{Path(host).resolve()}:{target}"]
    cmd += [image, "bash", "-c", script]
    try:
        proc = run(cmd, check=False, timeout=timeout)
    except Exception:
        run(["docker", "rm", "-f", name], check=False)
        raise
    return proc.returncode, proc.stdout


def simulate_trial(image: str, task_dir: Path, mode: str, out_dir: Path) -> dict:
    """Replicate `harbor run -a nop|oracle` semantics locally.

    nop    : untouched repo, then /tests/test.sh
    oracle : /solution/solve.sh, then /tests/test.sh
    Tests are only mounted for the verifier phase semantics we need (the agent
    phase here is either nothing or the reference patch).
    """
    assert mode in ("nop", "oracle")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    steps = ["mkdir -p /logs/verifier /logs/agent"]
    if mode == "oracle":
        steps.append("bash /solution/solve.sh > /logs/agent/oracle.txt 2>&1 || { cat /logs/agent/oracle.txt; exit 3; }")
    steps.append("bash /tests/test.sh > /logs/verifier/test-stdout.txt 2>&1")
    script = " && ".join(steps)
    rc, output = docker_run(
        image,
        script,
        mounts={
            task_dir / "tests": "/tests:ro",
            task_dir / "solution": "/solution:ro",
            out_dir: "/logs/verifier",
        },
    )
    reward_txt = out_dir / "reward.txt"
    reward = None
    if reward_txt.exists():
        try:
            reward = float(reward_txt.read_text().strip())
        except ValueError:
            reward = None
    return {
        "mode": mode,
        "rc": rc,
        "reward": reward,
        "results": (read_json(out_dir / "test_results.json") or {}).get("tests", {}),
        "report": read_json(out_dir / "grading_report.json") or {},
        "container_output": output[-4000:],
    }


def run_feature_tests(image: str, profile: Profile, feature_dir: Path, nodeids: list[str], out_dir: Path) -> dict:
    """Run only the given test node ids (feature tests copied in) on an arbitrary image.

    Used by the upstream-novelty gate, where the base-commit restore in test.sh does
    not apply (the upstream image holds a different single commit).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    harness = Path(__file__).parent / "templates"
    ids_file = write_text(out_dir / "nodeids.txt", "\n".join(nodeids) + "\n")
    script = (
        f"cd {profile.workdir} && cp -r /feature/. {profile.test_dir}/ && "
        "TF_REPORT=/out/results.json PYTHONPATH=/harness "
        "python -m pytest -p tf_report -p no:cacheprovider --continue-on-collection-errors -q --tb=line --color=no "
        "$(cat /out/nodeids.txt | tr '\\n' ' ') > /out/pytest_output.txt 2>&1; echo rc=$?"
    )
    rc, output = docker_run(
        image,
        script,
        mounts={feature_dir: "/feature:ro", harness: "/harness:ro", out_dir: "/out"},
    )
    del ids_file
    return (read_json(out_dir / "results.json") or {}).get("tests", {})


def docker_available() -> bool:
    try:
        return run(["docker", "info", "--format", "{{.ServerVersion}}"], check=False, timeout=60).returncode == 0
    except Exception:
        return False


def temp_dir(parent: Path, prefix: str) -> Path:
    parent.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir=parent))


__all__ = [
    "CommandError", "docker_available", "docker_run", "ensure_image", "image_exists",
    "render_dockerfile", "run_feature_tests", "simulate_trial", "temp_dir", "write_environment_dir",
]
