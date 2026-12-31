"""The Helm chart (charts/crible): what it renders, what it refuses, and that a
release versions it. Nothing here talks to a cluster."""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import textwrap
import threading
import tomllib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import typer
import yaml

from crible import __version__, dataset
from crible.api import auth
from crible.cli import app as cli
from crible.dsl.parser import parse

ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "charts" / "crible"
VALUE_SETS = sorted((CHART / "ci").glob("*-values.yaml"))

needs_helm = pytest.mark.skipif(shutil.which("helm") is None, reason="needs helm")

HARDENED = {
    "allowPrivilegeEscalation": False,
    "readOnlyRootFilesystem": True,
    "capabilities": {"drop": ["ALL"]},
}


def helm(*args: object, values: dict | None = None) -> subprocess.CompletedProcess:
    stdin = yaml.safe_dump(values or {})
    return subprocess.run(["helm", *map(str, args)], input=stdin, capture_output=True, text=True)


class Rendered:
    def __init__(self, values: dict | None = None, *args: object, release: str = "crible") -> None:
        done = helm("template", release, CHART, "--namespace", "stocks", "-f", "-", *args, values=values)
        assert done.returncode == 0, done.stderr
        self.text = done.stdout
        self.objects = {(d["kind"], d["metadata"]["name"]): d for d in yaml.safe_load_all(done.stdout) if d}

    def kind(self, kind: str) -> list[dict]:
        return [found for (of, _), found in self.objects.items() if of == kind]

    def one(self, kind: str) -> dict:
        (found,) = self.kind(kind)
        return found

    @property
    def app(self) -> dict:
        return self.one("Deployment")["spec"]["template"]

    def container(self, name: str) -> dict:
        spec = self.app["spec"]
        return {c["name"]: c for c in [*spec.get("initContainers", []), *spec["containers"]]}[name]

    def job(self, name: str) -> dict:
        return self.objects["CronJob", name]["spec"]["jobTemplate"]["spec"]["template"]

    def pods(self) -> list[dict]:
        jobs = [c["spec"]["jobTemplate"]["spec"]["template"] for c in self.kind("CronJob")]
        return [self.app, *jobs]


def refused(values: dict) -> str:
    done = helm("template", "crible", CHART, "-f", "-", values=values)
    assert done.returncode != 0, "rendered"
    return done.stderr


def selects(selector: dict, pod: dict) -> bool:
    return selector.items() <= pod["metadata"]["labels"].items()


def env(container: dict) -> dict:
    return {e["name"]: e.get("value") for e in container.get("env", [])}


def everything() -> Rendered:
    return Rendered(None, "-f", CHART / "ci" / "full-values.yaml")


# ------------------------------------------------------------------- defaults


@needs_helm
def test_the_defaults_run_the_published_dataset() -> None:
    chart = Rendered()
    assert sorted(chart.objects) == [
        ("CronJob", "crible-sync"),
        ("Deployment", "crible"),
        ("PersistentVolumeClaim", "crible-data"),
        ("Service", "crible"),
    ]
    deployment = chart.one("Deployment")["spec"]
    assert deployment["replicas"] == 1 and deployment["strategy"] == {"type": "Recreate"}
    assert [c["name"] for c in chart.app["spec"]["containers"]] == ["api"]
    assert [c["name"] for c in chart.app["spec"]["initContainers"]] == ["bootstrap"]
    assert chart.container("api")["image"] == f"ghcr.io/maxgfr/crible:v{__version__}"
    assert "env" not in chart.container("api")  # zero-key: nothing to fill in
    assert chart.job("crible-sync")["spec"]["containers"][0]["args"] == ["bootstrap", "--force"]
    assert chart.one("CronJob")["spec"]["timeZone"] == "Etc/UTC"


@needs_helm
def test_the_api_has_the_memory_of_its_first_screen() -> None:
    """2.2 GB at its peak on the full dataset."""
    assert Rendered().container("api")["resources"]["limits"]["memory"] == "3Gi"


@needs_helm
def test_the_volume_outlives_the_release() -> None:
    claim = Rendered().one("PersistentVolumeClaim")
    assert claim["metadata"]["annotations"] == {"helm.sh/resource-policy": "keep"}
    assert claim["spec"] == {
        "accessModes": ["ReadWriteOnce"],
        "resources": {"requests": {"storage": "20Gi"}},
    }


# ------------------------------------------------------------- every value set


@needs_helm
@pytest.mark.parametrize("values", [None, *VALUE_SETS], ids=lambda v: v.stem if v else "defaults")
def test_every_pod_is_locked_down_and_mounts_what_it_has(values: Path | None) -> None:
    chart = Rendered(None, *(["-f", values] if values else []))
    for pod in chart.pods():
        spec = pod["spec"]
        assert spec["automountServiceAccountToken"] is False and spec["enableServiceLinks"] is False
        security = spec["securityContext"]
        assert security["runAsNonRoot"] is True and security["runAsUser"] == security["fsGroup"] == 1000
        assert security["seccompProfile"] == {"type": "RuntimeDefault"}
        volumes = {v["name"] for v in spec["volumes"]}
        assert len(volumes) == len(spec["volumes"])
        mounted = set()
        for container in [*spec.get("initContainers", []), *spec["containers"]]:
            assert container["securityContext"] == HARDENED, container["name"]
            assert container["resources"]["limits"]["memory"]
            mounts = {m["mountPath"]: m["name"] for m in container["volumeMounts"]}
            mounted |= set(mounts.values())
            if container["name"] != "custom-css":  # the root filesystem is read-only
                assert mounts["/data"] == "data" and {"/tmp", "/home/crible"} <= set(mounts)
        assert mounted == volumes


@needs_helm
@pytest.mark.parametrize("values", [None, *VALUE_SETS], ids=lambda v: v.stem if v else "defaults")
def test_the_service_selects_the_app_and_no_job(values: Path | None) -> None:
    chart = Rendered(None, *(["-f", values] if values else []))
    selector = chart.one("Service")["spec"]["selector"]
    assert selector == chart.one("Deployment")["spec"]["selector"]["matchLabels"]
    app, *jobs = chart.pods()
    assert selects(selector, app)
    assert not any(selects(selector, job) for job in jobs)
    for job in jobs:  # the volume is on the app's node
        (term,) = job["spec"]["affinity"]["podAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
        assert term["topologyKey"] == "kubernetes.io/hostname"
        assert selects(term["labelSelector"]["matchLabels"], app)
        assert not selects(term["labelSelector"]["matchLabels"], job)


@needs_helm
def test_a_render_is_the_same_each_time() -> None:
    """ArgoCD compares renders: a random or dated one is never in sync."""
    assert everything().text == everything().text


# -------------------------------------------------------------------- options


@needs_helm
def test_the_restore_looks_for_what_bootstrap_refuses() -> None:
    script = Rendered().container("bootstrap")["command"][-1]
    stores = re.search(r"for store in (.*); do", script)
    assert stores and tuple(stores[1].split()) == dataset._DATA


@needs_helm
@pytest.mark.skipif(shutil.which("sh") is None, reason="needs sh")
@pytest.mark.parametrize("held", [None, "raw/MC.PA/income.parquet", "universe.parquet"])
def test_the_restore_runs_only_on_an_empty_volume(tmp_path: Path, held: str | None) -> None:
    data = tmp_path / "data"
    (data / "raw").mkdir(parents=True)
    if held:
        (data / held).parent.mkdir(parents=True, exist_ok=True)
        (data / held).touch()
    (tmp_path / "crible").write_text('#!/bin/sh\necho "crible $*"\n')
    (tmp_path / "crible").chmod(0o755)
    script = Rendered().container("bootstrap")["command"][-1].replace("cd /data", f"cd '{data}'")
    path = f"{tmp_path}{os.pathsep}{os.environ['PATH']}"
    done = subprocess.run(
        ["sh", "-ec", script], env={**os.environ, "PATH": path}, capture_output=True, text=True, check=True
    )
    assert ("crible bootstrap" in done.stdout) == (held is None)


@needs_helm
def test_the_light_dataset_of_another_repository() -> None:
    chart = Rendered({"bootstrap": {"light": True, "repo": "someone/crible"}})
    restore, sync = chart.container("bootstrap"), chart.job("crible-sync")["spec"]["containers"][0]
    assert restore["command"][-1].rstrip().endswith("exec crible bootstrap --light")
    assert sync["args"] == ["bootstrap", "--light"]
    assert env(restore) == env(sync) == {"CRIBLE_DATA_REPO": "someone/crible"}


@needs_helm
def test_no_bootstrap_no_init_container() -> None:
    assert "initContainers" not in Rendered({"bootstrap": {"enabled": False}}).app["spec"]


@needs_helm
def test_ingest_runs_next_to_the_api() -> None:
    chart = Rendered(None, "-f", CHART / "ci" / "ingest-values.yaml")
    ingest = chart.container("ingest")
    assert ingest["command"] == ["crible", "ingest", "--loop"] and not chart.kind("CronJob")
    assert env(ingest) == {
        "CRIBLE_BUDGET_PER_HOUR": "200",
        "CRIBLE_COMPUTE_WORKERS": "2",
        "CRIBLE_SEC_USER_AGENT": "crible-ci ci@example.com",
        "CRIBLE_EDGAR_BULK": "1",
        "CRIBLE_BOOTSTRAP_SAMPLE": "MC.PA,AIR.PA",
    }
    assert chart.app["spec"]["terminationGracePeriodSeconds"] == 60
    # either would hold back the pod, and the API with it, until a crawl is over
    assert "startupProbe" not in ingest and "readinessProbe" not in ingest


@needs_helm
def test_the_heartbeat_is_the_one_of_docker_compose() -> None:
    off = {"sync": {"enabled": False}}
    probe = Rendered({**off, "ingest": {"enabled": True}}).container("ingest")["livenessProbe"]
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]["ingest"]
    assert ["CMD", *probe["exec"]["command"]] == compose["healthcheck"]["test"]
    longer = {"enabled": True, "heartbeatMaxAgeSeconds": 9000}
    probe = Rendered({**off, "ingest": longer}).container("ingest")["livenessProbe"]
    assert "< 9000 " in probe["exec"]["command"][-1] and probe["initialDelaySeconds"] == 9000


@needs_helm
def test_large_numbers_are_not_written_in_powers_of_ten() -> None:
    values = {"sync": {"enabled": False}, "ingest": {"enabled": True, "budgetPerHour": 2000000}}
    assert env(Rendered(values).container("ingest"))["CRIBLE_BUDGET_PER_HOUR"] == "2000000"


@needs_helm
def test_cron_jobs() -> None:
    chart = everything()
    assert {name for kind, name in chart.objects if kind == "CronJob"} == {"crible-sync", "crible-strong"}
    cron = chart.objects["CronJob", "crible-strong"]["spec"]
    assert (cron["schedule"], cron["timeZone"]) == ("30 7 * * 1-5", "Europe/Paris")
    assert cron["concurrencyPolicy"] == "Forbid" and cron["jobTemplate"]["spec"]["backoffLimit"] == 0
    (container,) = chart.job("crible-strong")["spec"]["containers"]
    assert container["command"] == ["crible"]
    assert container["args"] == ["export", "--preset", "piotroski-strong", "--out", "/data/strong.csv"]
    assert env(container) == {"HTTPS_PROXY": "http://proxy.example.com:3128", "JOB": "strong"}
    assert container["resources"] == {"limits": {"memory": "2Gi"}}


@needs_helm
def test_cron_job_defaults() -> None:
    values = {"cronJobs": {"s": {"schedule": "@daily", "args": ["status"]}}}
    chart = Rendered(values)
    assert chart.objects["CronJob", "crible-s"]["spec"]["timeZone"] == "Etc/UTC"
    (container,) = chart.job("crible-s")["spec"]["containers"]
    assert container["resources"] == chart.container("api")["resources"]


@needs_helm
def test_long_names_stay_apart_and_within_the_limit() -> None:
    names = ["a" * 29 + "1", "a" * 29 + "2"]
    jobs = {name: {"schedule": "@daily", "args": ["status"]} for name in names}
    chart = Rendered({"cronJobs": jobs}, release="r" * 53)
    found = [name for kind, name in chart.objects if kind == "CronJob"]
    assert len(set(found)) == 3 and all(len(name) <= 52 for name in found)


@needs_helm
def test_one_release_does_not_select_the_pods_of_another() -> None:
    one, two = Rendered(release="one"), Rendered(release="two")
    assert not selects(one.one("Service")["spec"]["selector"], two.app)
    assert not set(one.objects) & set(two.objects)


@needs_helm
def test_values_for_every_container_reach_every_container() -> None:
    chart = everything()
    for pod in chart.pods():
        assert pod["spec"]["nodeSelector"] == {"kubernetes.io/arch": "arm64"}
        assert pod["spec"]["tolerations"] == [{"key": "storage", "operator": "Exists"}]
        assert pod["spec"]["imagePullSecrets"] == [{"name": "registry"}]
        for container in [*pod["spec"].get("initContainers", []), *pod["spec"]["containers"]]:
            assert container["image"] == "ghcr.io/maxgfr/crible:main"
            assert container["imagePullPolicy"] == "Always"
            if container["name"] == "custom-css":
                continue
            assert env(container)["HTTPS_PROXY"] == "http://proxy.example.com:3128"
            assert container["envFrom"] == [{"secretRef": {"name": "crible-env"}}]
            assert {"name": "extra", "mountPath": "/extra", "readOnly": True} in container["volumeMounts"]
    assert "nodeAffinity" in chart.app["spec"]["affinity"]
    assert chart.app["metadata"]["labels"]["example.com/team"] == "data"
    assert chart.app["metadata"]["annotations"]["example.com/a"] == "b"


@needs_helm
def test_custom_css_comes_after_the_built_one_and_restarts_the_pod() -> None:
    def styled(css: str) -> Rendered:
        return Rendered({"ui": {"customCss": css}})

    css = ':root {\n  --color-primary: oklch(0.77 0.12 195); /* "teal" */\n}\n'
    chart = styled(css)
    assert chart.one("ConfigMap")["data"] == {"custom.css": css}
    assert env(chart.container("api"))["CRIBLE_UI_DIST"] == "/ui"
    script = chart.container("custom-css")["command"][-1]
    assert "/custom.css?v=" in script and "/ui/index.html" in script
    assert (ROOT / "ui/index.html").read_text().count("</head>") == 1  # what the script looks for
    assert chart.app["metadata"]["annotations"] != styled(css + " ").app["metadata"]["annotations"]


@needs_helm
def test_persistence_options() -> None:
    own = Rendered({"persistence": {"existingClaim": "mine"}})
    assert not own.kind("PersistentVolumeClaim")
    for pod in own.pods():
        assert pod["spec"]["volumes"][0] == {"name": "data", "persistentVolumeClaim": {"claimName": "mine"}}

    claim = Rendered({"persistence": {"keep": False, "storageClass": "-", "size": "50Gi"}}).one(
        "PersistentVolumeClaim"
    )
    assert "annotations" not in claim["metadata"] and claim["spec"]["storageClassName"] == ""
    assert claim["spec"]["resources"]["requests"]["storage"] == "50Gi"
    assert everything().one("PersistentVolumeClaim")["spec"]["storageClassName"] == "fast"

    none = Rendered({"persistence": {"enabled": False}, "sync": {"enabled": False}})
    assert not none.kind("PersistentVolumeClaim")
    assert none.app["spec"]["volumes"][0] == {"name": "data", "emptyDir": {}}

    shared = Rendered({"persistence": {"accessModes": ["ReadWriteMany"]}})
    assert "affinity" not in shared.job("crible-sync")["spec"]


@needs_helm
def test_ingress_and_service() -> None:
    chart = Rendered(
        {"service": {"port": 8080, "type": "NodePort", "annotations": {"a": "b"}}},
        "-f",
        CHART / "ci" / "light-values.yaml",
    )
    service = chart.one("Service")
    assert service["metadata"]["annotations"] == {"a": "b"} and service["spec"]["type"] == "NodePort"
    assert service["spec"]["ports"] == [{"name": "http", "port": 8080, "targetPort": "http"}]
    ingress = chart.one("Ingress")
    assert ingress["metadata"]["annotations"] == {"cert-manager.io/cluster-issuer": "letsencrypt"}
    spec = ingress["spec"]
    assert spec["ingressClassName"] == "nginx"
    assert spec["tls"] == [{"secretName": "crible-tls", "hosts": ["crible.example.com"]}]
    (rule,) = spec["rules"]
    backend = {"service": {"name": "crible", "port": {"name": "http"}}}
    assert rule == {
        "host": "crible.example.com",
        "http": {"paths": [{"path": "/", "pathType": "Prefix", "backend": backend}]},
    }


def _names(node: object) -> list:
    """The labels, selectors, names, classes and paths of an object."""
    if isinstance(node, list):
        return [found for item in node for found in _names(item)]
    if not isinstance(node, dict):
        return []
    found = [found for value in node.values() for found in _names(value)]
    for key in ("labels", "matchLabels", "selector"):
        if key in node and "matchLabels" not in node[key]:
            found += node[key].values()
    names = ("name", "namespace", "claimName", "storageClassName", "ingressClassName", "path")
    return found + [node[key] for key in names if key in node and not isinstance(node[key], dict)]


@needs_helm
@pytest.mark.parametrize("name", ["2024", "true"])
def test_names_that_look_like_numbers_stay_text(name: str) -> None:
    """Kubernetes refuses a label or a name that is not a string."""
    named = {"nameOverride": name, "fullnameOverride": name, "cronJobs": {"s": CRON}}
    ingress = {"enabled": True, "className": name, "hosts": [{"host": "a.example.com"}]}
    ingress["hosts"][0]["paths"] = [{"path": name}]
    for storage in ({"storageClass": name}, {"existingClaim": name}):
        values = {**named, "ingress": ingress, "persistence": storage, "ui": {"customCss": "a {}"}}
        chart = Rendered(values, "--namespace", name, release=name)
        found = _names(list(chart.objects.values()))
        assert name in found and [n for n in found if not isinstance(n, str)] == []


@needs_helm
def test_a_variable_is_set_once_and_the_most_specific_one_wins() -> None:
    """A server-side apply (Helm 4, ArgoCD) refuses a name that is there twice."""
    shared = [{"name": n, "value": "shared"} for n in ("CRIBLE_BUDGET_PER_HOUR", "CRIBLE_UI_DIST", "A")]
    ingest = {"enabled": True, "env": [{"name": "A", "value": "ingest"}]}
    job = {**CRON, "env": [{"name": "A", "value": "job"}]}
    chart = Rendered(
        {
            "sync": {"enabled": False},
            "ingest": ingest,
            "extraEnv": shared,
            "cronJobs": {"s": job},
            "ui": {"customCss": "a {}"},
        }
    )
    for pod in chart.pods():
        for container in [*pod["spec"].get("initContainers", []), *pod["spec"]["containers"]]:
            names = [e["name"] for e in container.get("env", [])]
            assert len(names) == len(set(names)), container["name"]
    crawler = env(chart.container("ingest"))
    assert (crawler["A"], crawler["CRIBLE_BUDGET_PER_HOUR"]) == ("ingest", "shared")
    assert env(chart.job("crible-s")["spec"]["containers"][0])["A"] == "job"
    assert env(chart.container("api"))["A"] == "shared"


@needs_helm
def test_an_empty_env_is_no_env() -> None:
    """`extraEnv:` with nothing but comments below is null."""
    crawl = {"sync": {"enabled": False}, "ingest": {"enabled": True, "env": None}}
    for values in ({}, crawl, {"cronJobs": {"s": CRON}}):
        assert Rendered({**values, "extraEnv": None}).text == Rendered(values).text


@needs_helm
def test_the_annotation_that_keeps_the_claim_is_there_once() -> None:
    keep = {"helm.sh/resource-policy": "keep"}
    assert Rendered({"persistence": {"annotations": keep}}).text == Rendered().text


# -------------------------------------------------------------------- sign-in


OIDC = {
    "enabled": True,
    "issuer": "https://id.example.com",
    "clientId": "crible",
    "publicUrl": "https://crible.example.com",
}
INGRESS = {"enabled": True, "hosts": [{"host": "crible.example.com"}]}
SECRET = {"client-secret": "hush\n", "session-secret": "0123456789abcdef" * 4 + "\n"}


def sign_in(chart: Rendered, folder: Path, secret: dict | None = None) -> auth.Settings | None:
    """What crible makes of the API's environment, with the Secret mounted the
    way the kubelet does it."""
    api = chart.container("api")
    mounts = {m["name"]: m["mountPath"] for m in api["volumeMounts"]}
    environ = env(api)
    for volume in chart.app["spec"]["volumes"]:
        if "secret" in volume:
            for item in volume["secret"]["items"]:
                (folder / item["path"]).write_text((secret or {})[item["key"]])
            environ = {k: v.replace(mounts[volume["name"]], str(folder)) for k, v in environ.items()}
    return auth.settings_from_env(environ)


def about_sign_in(container: dict) -> list[str]:
    names = [e["name"] for e in container.get("env", [])]
    return [n for n in names if n.startswith(auth.PREFIX) or n in auth.OTHER_NAMES]


@needs_helm
@pytest.mark.parametrize(
    ("status", "body", "starts"),
    [
        (200, '{"enabled": true, "name": null, "email": null}', True),
        (200, '{"enabled": false, "name": null, "email": null}', False),
        (404, '{"detail": "Not Found"}', False),  # an image older than the sign-in
    ],
)
def test_an_image_without_the_sign_in_never_gets_a_request(status: int, body: str, starts: bool) -> None:
    """Such an image ignores the oidc settings and would be open to everyone."""

    class Answer(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            assert self.path == "/auth/me"
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *_) -> None: ...

    api = Rendered({"oidc": OIDC}).container("api")
    command = api["startupProbe"]["exec"]["command"]
    with HTTPServer(("127.0.0.1", 0), Answer) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        code = command[2].replace("8000", str(server.server_port))
        proxied = {**os.environ, "http_proxy": "http://127.0.0.1:9"}  # extraEnv may set one
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=proxied)
        server.shutdown()
    assert command[:2] == ["python", "-c"]
    assert (done.returncode == 0) is starts, done.stderr
    if not starts:
        assert "no sign-in" in done.stderr and "Traceback" not in done.stderr
    assert Rendered().container("api")["startupProbe"]["httpGet"]["path"] == "/healthz"


@needs_helm
def test_crible_reads_the_sign_in_the_chart_was_given(tmp_path: Path) -> None:
    chart = Rendered(None, "-f", CHART / "ci" / "oidc-values.yaml")
    assert sign_in(chart, tmp_path, SECRET) == auth.Settings(
        issuer="https://id.example.com",
        client_id="3f1c9a52-crible",
        public_url="https://crible.example.com",
        client_secret="hush",
        session_secret=b"0123456789abcdef" * 4,
        scopes="openid profile email groups",
        allowed_emails=frozenset({"you@example.com", "someone.else@example.com"}),
        allowed_groups=frozenset({"family", "crible users"}),
        session_seconds=48 * 3600,
    )
    volume = {v["name"]: v for v in chart.app["spec"]["volumes"]}["oidc"]["secret"]
    assert volume["secretName"] == "crible-oidc" and volume["defaultMode"] == 0o440
    assert "optional" not in volume  # a missing key stops the pod
    (mount,) = [m for m in chart.container("api")["volumeMounts"] if m["name"] == "oidc"]
    assert mount["readOnly"] is True


@needs_helm
def test_a_public_client_needs_no_secret(tmp_path: Path) -> None:
    chart = Rendered({"oidc": {**OIDC, "publicUrl": "https://crible.example.com/"}})
    settings = sign_in(chart, tmp_path)
    assert settings and settings.client_secret is None and len(settings.session_secret) == 32
    assert settings.redirect_uri == "https://crible.example.com/auth/callback"
    assert settings.scopes == "openid profile email" and settings.session_seconds == 12 * 3600
    assert not settings.allowed_emails and not settings.allowed_groups
    assert "secret" not in chart.text.lower()


@needs_helm
def test_each_secret_can_do_without_the_other(tmp_path: Path) -> None:
    session = {"existingSecret": "s", "clientSecretKey": "", "sessionSecretKey": "cookies"}
    settings = sign_in(Rendered({"oidc": {**OIDC, **session}}), tmp_path, {"cookies": "x" * 32})
    assert settings and (settings.client_secret, settings.session_secret) == (None, b"x" * 32)
    client = {"existingSecret": "s", "sessionSecretKey": "", "scopes": "openid email"}
    chart = Rendered({"oidc": {**OIDC, **client}})
    settings = sign_in(chart, tmp_path, SECRET)
    assert settings and (settings.client_secret, settings.scopes) == ("hush", "openid email")
    assert "CRIBLE_SESSION_SECRET_FILE" not in env(chart.container("api"))


@needs_helm
@pytest.mark.parametrize("url", ["http://localhost:8000", "http://127.0.0.1", "http://[::1]:8000/"])
def test_http_is_fine_on_your_own_machine(url: str, tmp_path: Path) -> None:
    settings = sign_in(Rendered({"oidc": {**OIDC, "publicUrl": url}}), tmp_path)
    assert settings and settings.public_url == url.rstrip("/")


@needs_helm
@pytest.mark.parametrize("values", [None, *VALUE_SETS], ids=lambda v: v.stem if v else "defaults")
def test_only_the_api_hears_about_the_sign_in(values: Path | None, tmp_path: Path) -> None:
    """One variable without the others, and crible does not start."""
    chart = Rendered(None, *(["-f", values] if values else []))
    on = values is not None and values.stem == "oidc-values"
    assert bool(about_sign_in(chart.container("api"))) == on
    if not on:
        assert sign_in(chart, tmp_path) is None
    for pod in chart.pods():
        for container in [*pod["spec"].get("initContainers", []), *pod["spec"]["containers"]]:
            if container["name"] != "api":
                assert about_sign_in(container) == [], container["name"]
                assert "oidc" not in {m["name"] for m in container["volumeMounts"]}


@needs_helm
def test_the_crawler_and_the_jobs_do_not_get_the_sign_in() -> None:
    chart = Rendered(
        {
            "oidc": {**OIDC, "existingSecret": "s"},
            "sync": {"enabled": False},
            "ingest": {"enabled": True},
            "cronJobs": {"s": CRON},
            "ui": {"customCss": "a {}"},
        }
    )
    assert about_sign_in(chart.container("api"))
    others = [chart.container(n) for n in ("ingest", "bootstrap", "custom-css")]
    for container in [*others, *chart.job("crible-s")["spec"]["containers"]]:
        assert about_sign_in(container) == []
        assert "oidc" not in {m["name"] for m in container["volumeMounts"]}
    assert "oidc" not in {v["name"] for v in chart.job("crible-s")["spec"]["volumes"]}


@pytest.fixture
def notes(tmp_path: Path):
    """NOTES.txt, which `helm template` leaves out."""
    copy = tmp_path / "crible"
    shutil.copytree(CHART, copy)
    (copy / "templates/shown.yaml").write_text(
        "kind: Notes\nmetadata:\n  name: notes\n"
        'text: {{ include (print $.Template.BasePath "/NOTES.txt") . | toJson }}\n'
    )

    def render(values: dict) -> str:
        done = helm("template", "crible", copy, "-s", "templates/shown.yaml", "-f", "-", values=values)
        assert done.returncode == 0, done.stderr
        return yaml.safe_load(done.stdout)["text"]

    return render


@needs_helm
def test_the_notes_warn_only_without_a_sign_in(notes) -> None:
    assert "WARNING: there is no login" in notes({})
    tls = {"ingress": {**INGRESS, "tls": [{"secretName": "t"}]}}
    assert "WARNING: there is no login" in notes(tls)

    text = notes({**tls, "oidc": {**OIDC, "publicUrl": "", "existingSecret": "s", "allowedGroups": ["a"]}})
    assert "WARNING" not in text and "https://crible.example.com/auth/callback" in text
    for absent in ("Everyone", "no client secret", "no session secret", "no Ingress"):
        assert absent not in text

    text = notes({"oidc": OIDC})
    for present in ("Everyone", "no client secret", "no session secret", "no Ingress"):
        assert present in text
    assert "port-forward svc/crible 9000:80" in notes(
        {"oidc": {**OIDC, "publicUrl": "http://localhost:9000"}}
    )
    assert "port-forward svc/crible 80:80" in notes({"oidc": {**OIDC, "publicUrl": "http://127.0.0.1"}})


# ------------------------------------------------------------------- refusals


CRON = {"schedule": "@daily", "args": ["status"]}


@needs_helm
@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"ingest": {"enabled": True}}, "Set sync.enabled=false to crawl yourself"),
        (
            {"sync": {"enabled": False}, "ingest": {"enabled": True}, "bootstrap": {"light": True}},
            "Set bootstrap.light=false",
        ),
        ({"persistence": {"enabled": False}}, "sync.enabled needs a volume"),
        (
            {"persistence": {"enabled": False}, "sync": {"enabled": False}, "cronJobs": {"x": CRON}},
            "cronJobs.x needs a volume",
        ),
        ({"persistence": {"accessModes": ["ReadWriteOncePod"]}}, "ReadWriteOncePod"),
        ({"ingress": {"enabled": True}}, "at least one entry in ingress.hosts"),
        ({"oidc": {"enabled": True}}, "needs oidc.issuer"),
        ({"oidc": {**OIDC, "clientId": ""}}, "needs oidc.clientId"),
        ({"oidc": {**OIDC, "issuer": "https://id.example.com/.well-known/x"}}, "before /.well-known/"),
        ({"oidc": {**OIDC, "publicUrl": ""}}, "needs oidc.publicUrl"),
        # an ingress without tls says nothing about https, and * is no host
        ({"oidc": {**OIDC, "publicUrl": ""}, "ingress": INGRESS}, "needs oidc.publicUrl"),
        (
            {
                "oidc": {**OIDC, "publicUrl": ""},
                "ingress": {**INGRESS, "hosts": [{"host": "*.example.com"}], "tls": [{}]},
            },
            "needs oidc.publicUrl",
        ),
        ({"oidc": {**OIDC, "publicUrl": "https://example.com/crible"}}, "must have no path"),
        ({"oidc": {**OIDC, "publicUrl": "http://crible.lan"}}, "must start with https://"),
        ({"oidc": {**OIDC, "publicUrl": "http://localhost.example.com"}}, "must start with https://"),
        (
            {"oidc": {**OIDC, "existingSecret": "s", "clientSecretKey": "", "sessionSecretKey": ""}},
            "nothing would be read from it",
        ),
        ({"oidc": {**OIDC, "enabled": False}}, "but oidc.issuer, oidc.clientId, oidc.publicUrl is set"),
        ({"oidc": {"allowedEmails": ["a@example.com"]}}, "but oidc.allowedEmails is set"),
        ({"extraEnv": [{"name": "CRIBLE_OIDC_ISSUER", "value": "x"}]}, "Use the oidc values"),
        ({"extraEnv": [{"name": "CRIBLE_SESSION_SECRET", "value": "x"}]}, "Use the oidc values"),
    ],
)
def test_contradictions_say_what_to_change(values: dict, message: str) -> None:
    assert message in refused(values)


@needs_helm
@pytest.mark.parametrize(
    "values",
    [
        {"ingres": {"enabled": True}},
        {"image": {"tags": "v1"}},
        {"bootstrap": {"repo": "not-a-repo"}},
        {"sync": {"schedule": "every night"}},
        {"ingest": {"budget": 5}},
        {"ingest": {"budgetPerHour": "many"}},
        {"persistence": {"accessModes": ["RWO"]}},
        {"resources": {"limit": {}}},
        {"service": {"port": 0}},
        {"extraEnv": [{"key": "A", "value": "b"}]},
        {"podLabels": {"app.kubernetes.io/component": "mine"}},
        {"cronJobs": {"x": {"schedule": "@daily"}}},
        {"cronJobs": {"x": {**CRON, "command": ["sh"]}}},
        {"cronJobs": {"sync": CRON}},
        {"cronJobs": {"Not_A_Name": CRON}},
        {"oidc": {"clientSecret": "in the values"}},
        {"oidc": {"issuer": "id.example.com"}},
        {"oidc": {"publicUrl": "HTTPS://crible.example.com"}},
        {"oidc": {"scopes": "openid,profile"}},
        {"oidc": {"allowedEmails": "a@example.com"}},
        {"oidc": {"allowedEmails": ["a@example.com,b@example.com"]}},
        {"oidc": {"allowedGroups": ["a,b"]}},
        {"oidc": {"allowedGroups": [" "]}},
        {"oidc": {"sessionHours": 0}},
        {"oidc": {"sessionHours": 1.5}},
    ],
    ids=str,
)
def test_the_schema_catches_mistakes(values: dict) -> None:
    assert "values don't meet the specifications of the schema" in refused(values)


# -------------------------------------------------------------- docs, releases


def _paths(values: dict, prefix: str = "") -> set[str]:
    found = set()
    for key, value in values.items():
        whole = key in ("resources", "podSecurityContext", "securityContext")
        if isinstance(value, dict) and value and not whole:
            found |= _paths(value, f"{prefix}{key}.")
        else:
            found.add(prefix + key)
    return found


def test_the_readme_has_a_row_for_every_value() -> None:
    table = (CHART / "README.md").read_text().split("\n## Values\n")[1]
    rows = re.findall(r"^\| `([\w.]+)` \|", table, re.M)
    assert len(rows) == len(set(rows))
    assert set(rows) == _paths(yaml.safe_load((CHART / "values.yaml").read_text()))


def _examples(page: Path) -> list[dict]:
    """The values in the ```yaml blocks of a page, those of an ArgoCD Application included."""
    found = []
    for block in re.findall(r"^( *```yaml\n.*?)^ *```$", page.read_text(), re.M | re.S):
        example = yaml.safe_load(textwrap.dedent(block).split("\n", 1)[1])
        if example.get("kind") == "Application":
            example = example["spec"]["source"]["helm"]["valuesObject"]
        found.append(example)
    return found


@needs_helm
@pytest.mark.parametrize("page", [CHART / "README.md", ROOT / "docs" / "run" / "kubernetes.md"], ids=str)
def test_the_chart_takes_every_example_of_the_docs(page: Path) -> None:
    examples = _examples(page)
    assert {"cronJobs", "oidc"} <= {key for example in examples for key in example}
    for example in examples:
        Rendered(example)


@needs_helm
def test_the_scheduled_commands_of_the_docs_exist() -> None:
    jobs = yaml.safe_load((CHART / "ci" / "jobs-values.yaml").read_text())
    for page in (CHART / "README.md", ROOT / "docs" / "run" / "kubernetes.md"):
        assert jobs in _examples(page), page

    chart = Rendered(jobs)
    commands = typer.main.get_command(cli).commands
    parsed = {}
    for name in jobs["cronJobs"]:
        (container,) = chart.job(f"crible-{name}")["spec"]["containers"]
        command, *args = container["args"]
        # refuses what the command does not know
        parsed[name] = commands[command].make_context(command, args).params
    assert set(parsed) == {"fetch-fi", "swedish-value"}
    parse(parsed["swedish-value"]["query"])
    (variable,) = container["env"]
    assert variable["name"] == "CRIBLE_ALERT_URL"
    assert variable["valueFrom"] == {"secretKeyRef": {"name": "crible-ntfy", "key": "url"}}


def test_the_chart_has_the_version_of_the_app() -> None:
    chart = yaml.safe_load((CHART / "Chart.yaml").read_text())
    assert (chart["version"], chart["appVersion"]) == (__version__, __version__)


@pytest.mark.skipif(shutil.which("sed") is None, reason="needs sed")
def test_the_release_commit_versions_the_chart(tmp_path: Path) -> None:
    """The commands of the release that are about the chart, run on a copy."""
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["semantic_release"]
    commands = [line for line in settings["build_command"].splitlines() if "Chart.yaml" in line]
    assert commands[-1] == "git add charts/crible/Chart.yaml"
    copy = tmp_path / "charts/crible/Chart.yaml"
    copy.parent.mkdir(parents=True)
    copy.write_text((CHART / "Chart.yaml").read_text())
    subprocess.run(
        ["sh", "-ec", "\n".join(commands[:-1])],
        cwd=tmp_path,
        env={**os.environ, "NEW_VERSION": "9.8.7"},
        check=True,
    )
    assert copy.read_text() == (CHART / "Chart.yaml").read_text().replace(__version__, "9.8.7")
    assert [p.name for p in copy.parent.iterdir()] == ["Chart.yaml"]


@needs_helm
@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_the_chart_of_a_fork_runs_the_image_of_the_fork(tmp_path: Path) -> None:
    before = (CHART / "values.yaml").read_text()
    subprocess.run(
        ["bash", ROOT / "scripts/package-chart.sh", "9.8.7", "SomeOne/Crible", tmp_path], check=True
    )
    with tarfile.open(tmp_path / "crible-9.8.7.tgz") as archive:
        files = {m.name: archive.extractfile(m).read() for m in archive.getmembers()}
    chart = yaml.safe_load(io.BytesIO(files["crible/Chart.yaml"]))
    assert (chart["version"], chart["appVersion"]) == ("9.8.7", "9.8.7")
    assert chart["sources"] == ["https://github.com/someone/crible"]
    values = yaml.safe_load(io.BytesIO(files["crible/values.yaml"]))
    assert values["image"] == {
        "repository": "ghcr.io/someone/crible",
        "tag": "",
        "pullPolicy": "IfNotPresent",
    }
    assert not [name for name in files if "/ci/" in name]
    assert (CHART / "values.yaml").read_text() == before


@needs_helm
@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_the_chart_follows_an_image_on_another_registry(tmp_path: Path) -> None:
    subprocess.run(
        ["bash", ROOT / "scripts/package-chart.sh", "9.8.7", "SomeOne/Crible", tmp_path],
        check=True,
        env={**os.environ, "CRIBLE_IMAGE": "docker.io/someone/stocks"},
    )
    with tarfile.open(tmp_path / "crible-9.8.7.tgz") as archive:
        values = yaml.safe_load(archive.extractfile("crible/values.yaml"))
    assert values["image"]["repository"] == "docker.io/someone/stocks"
    # the job works the name out itself: GitHub empties the output of another job
    # when it holds the text of a secret, such as the login in docker.io/login/crible,
    # and the chart would then run an image on ghcr.io that is not there
    jobs = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())["jobs"]
    steps = jobs["chart"]["steps"]
    package = next(s for s in steps if "package-chart.sh" in s.get("run", ""))
    assert package["env"]["CRIBLE_IMAGE"] == "${{ steps.image.outputs.image }}"
    pushed, named = (
        next(s for s in job["steps"] if s.get("id") == "image") for job in (jobs["docker"], jobs["chart"])
    )
    assert named == pushed
    assert steps.index(named) < steps.index(package)


def test_the_chart_is_published_after_the_image() -> None:
    jobs = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())["jobs"]
    assert set(jobs["chart"]["needs"]) == {"version", "docker"}
    assert jobs["chart"]["if"] == jobs["docker"]["if"] == "needs.version.outputs.released == 'true'"
