"""The workflows run unchanged in the source repository and in a copy of it
(docs/FORKING.md): what differs comes from repository variables."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = {p.name: yaml.safe_load(p.read_text()) for p in (ROOT / ".github/workflows").glob("*.yml")}
UPSTREAM = "maxgfr/crible"

needs_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def _image(*args: str, repository: str = UPSTREAM, **env: str) -> subprocess.CompletedProcess:
    base = {"PATH": os.environ["PATH"], "GITHUB_REPOSITORY": repository}
    return subprocess.run(
        ["bash", str(ROOT / "scripts/docker-image.sh"), *args],
        env={**base, **env},
        capture_output=True,
        text=True,
    )


def _outputs(done: subprocess.CompletedProcess) -> dict[str, str]:
    assert done.returncode == 0, done.stderr
    return dict(line.split("=", 1) for line in done.stdout.splitlines())


LOGIN = {"HAS_USERNAME": "true", "HAS_PASSWORD": "true"}


@needs_bash
def test_without_variables_the_image_is_the_one_of_the_repository() -> None:
    assert _outputs(_image()) == {
        "image": "ghcr.io/maxgfr/crible",
        "registry": "ghcr.io",
        "platforms": "linux/amd64,linux/arm64",
    }
    # GitHub gives an unset variable as an empty one
    empty = _image(CRIBLE_IMAGE="", CRIBLE_IMAGE_PLATFORMS="", HAS_USERNAME="false", HAS_PASSWORD="false")
    assert _outputs(empty) == _outputs(_image())
    assert _outputs(_image(repository="trappiz/crible"))["image"] == "ghcr.io/trappiz/crible"


@needs_bash
def test_capitals_are_lowered() -> None:
    """Docker refuses them, the name of an account may have some."""
    assert _outputs(_image(repository="SomeOne/Crible"))["image"] == "ghcr.io/someone/crible"
    assert _outputs(_image(CRIBLE_IMAGE="ghcr.io/SomeOne/X"))["image"] == "ghcr.io/someone/x"


@needs_bash
@pytest.mark.parametrize(
    ("name", "image", "registry"),
    [
        ("docker.io/user/x", "docker.io/user/x", "docker.io"),
        ("user/x", "docker.io/user/x", "docker.io"),
        (
            "registry.example.com:5000/team/crible",
            "registry.example.com:5000/team/crible",
            "registry.example.com:5000",
        ),
        ("localhost:5000/crible", "localhost:5000/crible", "localhost:5000"),
        ("quay.io/a/b/my_app-1.x", "quay.io/a/b/my_app-1.x", "quay.io"),
    ],
)
def test_another_registry(name, image, registry) -> None:
    got = _outputs(_image(CRIBLE_IMAGE=name, CRIBLE_IMAGE_PLATFORMS="linux/amd64", **LOGIN))
    assert got == {"image": image, "registry": registry, "platforms": "linux/amd64"}


@needs_bash
@pytest.mark.parametrize(
    "name",
    [
        "ghcr.io/a/b:latest",
        "https://ghcr.io/a/b",
        "ghcr.io",
        "crible",
        "ghcr.io/a b",
        "ghcr.io/a/b\nx=y",
        "ghcr.io/a/b@sha256:0",
    ],
)
def test_a_name_docker_would_refuse_stops_the_job(name) -> None:
    done = _image(CRIBLE_IMAGE=name, **LOGIN)
    assert done.returncode == 1 and done.stdout == "" and "::error::" in done.stderr


@needs_bash
def test_the_github_token_goes_to_ghcr_only() -> None:
    alone = _image(CRIBLE_IMAGE="docker.io/user/x", HAS_USERNAME="false", HAS_PASSWORD="false")
    assert alone.returncode == 1 and alone.stdout == "" and "REGISTRY_PASSWORD" in alone.stderr
    # half a login would go with half of GitHub's
    for half in ({"HAS_USERNAME": "true"}, {"HAS_PASSWORD": "true"}):
        assert _image(**half).returncode == 1


@needs_bash
@pytest.mark.parametrize(
    ("branch", "tag"),
    [
        ("feat/oidc", "feat-oidc"),
        ("Fix_1.2", "Fix_1.2"),
        ("--$(id)é", None),
        ("x" * 200, "x" * 128),
        ("versions", "versions"),
        ("shape", "shape"),
    ],
)
def test_an_image_from_a_branch_has_its_name(branch, tag) -> None:
    got = _outputs(_image(branch))["branch"]
    image, _, found = got.partition(":")
    assert image == "ghcr.io/maxgfr/crible" and re.fullmatch(r"[\w][\w.-]{0,127}", found, re.ASCII)
    assert tag is None or found == tag


@needs_bash
@pytest.mark.parametrize("branch", ["main", "latest", "v1.2.3", "sha-0123456", "/main", "é"])
def test_a_branch_never_takes_the_tag_of_something_else(branch) -> None:
    assert _outputs(_image(branch))["branch"] == ""


@needs_bash
@pytest.mark.parametrize(("issues", "opened"), [("true", True), ("false", False)])
def test_a_copy_without_issues_is_warned_in_the_log(tmp_path, issues, opened) -> None:
    """A fork starts with its issues off: the beacon must not fail the run."""
    gh = tmp_path / "gh"
    gh.write_text(f'#!/bin/sh\necho "$1 $2" >> "{tmp_path}/calls"\ncase "$1" in api) echo {issues} ;; esac\n')
    gh.chmod(0o755)
    done = subprocess.run(
        ["bash", str(ROOT / "scripts/notify-workflow-failure.sh"), "refresh-data", "https://run"],
        env={"PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert ("issue create" in (tmp_path / "calls").read_text()) is opened
    assert ("::warning::" in done.stdout) is not opened


# ---- what the files say ------------------------------------------------------


def _strings(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)
    elif isinstance(node, str):
        yield node


def _flat(text: str) -> str:
    return " ".join(text.split())


def _switch(name: str) -> str:
    return f"(vars.{name} == 'true' || (vars.{name} != 'false' && !github.event.repository.fork))"


# publishing jobs, each with its switch; the jobs that need one of them follow it
SWITCHED = {
    ("refresh-data.yml", "refresh"): "CRIBLE_DATA_PIPELINE",
    ("import-prices.yml", "import"): "CRIBLE_DATA_PIPELINE",
    ("crawl-marathon.yml", "guard"): "CRIBLE_DATA_PIPELINE",
    ("pages.yml", "build"): "CRIBLE_PAGES",
    ("release.yml", "version"): "CRIBLE_RELEASE",
}
FOLLOW = {
    ("crawl-marathon.yml", "crawl"): "needs.guard.outputs.busy == '0'",
    ("pages.yml", "deploy"): None,  # skipped with the job it needs
    ("release.yml", "cli"): "needs.version.outputs.released == 'true'",
    ("release.yml", "docker"): "needs.version.outputs.released == 'true'",
    ("release.yml", "chart"): "needs.version.outputs.released == 'true'",
}
# images are published everywhere, or by hand
ALWAYS = {("release.yml", "docker-main"), ("branch-image.yml", "docker")}


def test_every_publishing_job_has_its_switch() -> None:
    publishing = {
        (file, name)
        for file, workflow in WORKFLOWS.items()
        if "write" in (workflow.get("permissions") or {}).values()
        or any("permissions" in job for job in workflow["jobs"].values())
        for name in workflow["jobs"]
    }
    assert publishing == set(SWITCHED) | set(FOLLOW) | ALWAYS
    for (file, name), variable in SWITCHED.items():
        condition = _flat(WORKFLOWS[file]["jobs"][name]["if"])
        assert _switch(variable) in condition, (file, name)
        assert "github.event_name == 'workflow_dispatch'" in condition  # the button always works
    for (file, name), condition in FOLLOW.items():
        job = WORKFLOWS[file]["jobs"][name]
        needs = [job["needs"]] if isinstance(job["needs"], str) else job["needs"]
        assert {n for f, n in SWITCHED if f == file} & set(needs)
        assert condition is None or condition in _flat(job["if"])
        if condition is None:
            assert "if" not in job


def test_a_push_with_the_site_off_does_not_cancel_a_build_by_hand() -> None:
    """The newest run cancels the older ones, even when its own job is skipped."""
    concurrency = WORKFLOWS["pages.yml"]["concurrency"]
    assert concurrency["cancel-in-progress"] is True
    assert _flat(concurrency["group"]) == (
        "${{ github.event_name != 'workflow_dispatch' && vars.CRIBLE_PAGES != 'true' && "
        "(vars.CRIBLE_PAGES == 'false' || github.event.repository.fork) && 'pages-off' || 'pages' }}"
    )


def test_images_of_main_do_not_wait_for_a_release() -> None:
    """With releases off, `version` is skipped: a job that needs it runs only
    when its own condition asks for no success, and `latest` is then its own."""
    job = WORKFLOWS["release.yml"]["jobs"]["docker-main"]
    assert _flat(job["if"]).startswith("!cancelled() &&") and "CRIBLE_RELEASE" not in job["if"]
    moving = next(step for step in job["steps"] if step.get("id") == "moving")
    assert '[ "$RELEASED" != "true" ]' in moving["run"]


def test_the_weekly_check_of_the_dependencies_is_off_in_a_fork() -> None:
    condition = WORKFLOWS["latest-deps.yml"]["jobs"]["wheel"]["if"]
    assert condition == "github.event_name != 'schedule' || !github.event.repository.fork"


def test_no_owner_is_written_in_a_workflow() -> None:
    """Apart from the three choices docs/FORKING.md explains."""
    found = sorted(
        (file, _flat(text))
        for file, workflow in WORKFLOWS.items()
        for text in _strings(workflow)
        if re.search(r"maxgfr|maxgolfier|trappiz|ghcr\.io", text, re.IGNORECASE)
        # charts go to ghcr.io, to the account the repository belongs to
        and '"oci://ghcr.io/$owner/charts"' not in text
    )
    assert found == [
        ("pages.yml", "${{ vars.CRIBLE_SITE_URL || (github.repository != 'maxgfr/crible' && steps.pages.outputs.base_url) || '' }}"),
        ("pages.yml", "github.repository == 'maxgfr/crible'"),
        ("refresh-data.yml", "${{ vars.CRIBLE_SEC_USER_AGENT || (github.repository == 'maxgfr/crible' && 'crible maxgolfier@gmail.com') || 'crible-screener' }}"),
    ]  # fmt: skip


def test_no_text_from_outside_is_written_into_a_script() -> None:
    """A branch name or a variable goes through env, never into the shell."""
    risky = re.compile(r"\$\{\{[^}]*\b(vars|secrets|github\.(ref|head_ref|event)|steps\.image)\b")
    for file, workflow in WORKFLOWS.items():
        for job in workflow["jobs"].values():
            for step in job["steps"]:
                assert not risky.search(step.get("run", "")), (file, step)


def test_every_image_job_asks_the_script() -> None:
    builds = 0
    for file, workflow in WORKFLOWS.items():
        for job in workflow["jobs"].values():
            steps = {step.get("id"): step for step in job["steps"]}
            for step in job["steps"]:
                if step.get("uses", "").startswith("docker/login-action@"):
                    assert step["with"]["registry"] == "${{ steps.image.outputs.registry }}"
                if step.get("uses", "").startswith("docker/build-push-action@"):
                    builds += 1
                    assert "scripts/docker-image.sh" in steps["image"]["run"]
                    assert step["with"]["platforms"] == "${{ steps.image.outputs.platforms }}"
                    assert job["outputs"]["image"] == "${{ steps.image.outputs.image }}"
    assert builds == 3


def test_an_image_from_a_branch_leaves_the_moving_tags_alone() -> None:
    steps = WORKFLOWS["branch-image.yml"]["jobs"]["docker"]["steps"]
    build = next(s for s in steps if s.get("uses", "").startswith("docker/build-push-action@"))
    assert build["with"]["tags"].split("\n")[:-1] == [
        "${{ steps.image.outputs.image }}:sha-${{ steps.sha.outputs.short }}",
        "${{ steps.image.outputs.branch }}",
    ]


def test_compose_takes_the_dataset_from_the_chosen_repository() -> None:
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]
    for service in services.values():
        assert service["environment"]["CRIBLE_DATA_REPO"] == "${CRIBLE_DATA_REPO:-maxgfr/crible}"


def test_every_variable_is_documented() -> None:
    page = (ROOT / "docs/FORKING.md").read_text()
    named = {
        name
        for workflow in WORKFLOWS.values()
        for text in _strings(workflow)
        for name in re.findall(r"\b(?:vars|secrets)\.(\w+)", text)
    }
    assert {n for n in named - {"GITHUB_TOKEN"} if f"`{n}`" not in page} == set()
