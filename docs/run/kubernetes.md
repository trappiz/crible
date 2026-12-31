[Docs home](../README.md) › Running crible

# Run on Kubernetes

Install crible with its Helm chart, by hand or with ArgoCD.

This page is the short way. Every setting, with examples, is in the [README of the
chart](../../charts/crible/README.md).

## What you get

- **One pod**, with the web page and the API.
- **One volume** of 20 GB. It stays when you uninstall, unless you decide otherwise.
- **A job every night** that takes the newly published dataset. crible can also [crawl by
  itself](../../charts/crible/README.md#where-the-data-comes-from) instead, never both.

You need Kubernetes 1.27 or newer and up to 3 GB of free memory for the pod: the first screen of the complete dataset
needs about 2.2 GB for a moment.

## Install

```sh
helm install crible oci://ghcr.io/maxgfr/charts/crible --namespace crible --create-namespace
kubectl -n crible port-forward svc/crible 8000:80     # then open http://localhost:8000
```

The first start downloads 2 GB before the page answers. That takes several minutes and is not an error.
`bootstrap.light: true` makes it 170 MB, without price charts and without `avg_turnover_eur`.

The chart is published with each release. If there is none yet at that address, or if you run your own version, take
it from git:

```sh
git clone https://github.com/maxgfr/crible && cd crible
helm install crible ./charts/crible --namespace crible --create-namespace
```

## ArgoCD, from a git repository

ArgoCD can read the chart straight from a repository, so nothing has to be published. `path` replaces `chart`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: crible
  namespace: argocd
spec:
  project: default
  source:
    repoURL: https://github.com/your-name/crible   # your fork, or maxgfr/crible
    targetRevision: main                           # a branch, a tag or a commit
    path: charts/crible
    helm:
      valuesObject:
        image:
          repository: ghcr.io/your-name/crible     # the image of your fork
          tag: sha-1a2b3c4
        ingress:
          enabled: true
          hosts:
            - host: crible.example.com
  destination:
    server: https://kubernetes.default.svc
    namespace: crible
  syncPolicy:
    automated: {}
    syncOptions:
      - CreateNamespace=true
```

For a private repository, give ArgoCD access to it first.

**From a published chart** it is `chart: crible` and `repoURL: ghcr.io/maxgfr/charts` instead: [the
example](../../charts/crible/README.md#argocd).

## The image of your fork

**A chart read from git runs the image of `maxgfr/crible`**, with the version written in the chart, even when it is read
from your fork. What you changed is then not in it, and neither is what is not released yet: `v0.22.3` has no sign-in, no
alerts and no `fetch-fi`. So name your image, as above.

1. Build it on GitHub: [Run the workflows in your own copy](../FORKING.md#only-the-images). A push to `main` makes
   `latest`, `main` and `sha-…`. The button of `branch-image` makes one of any branch.
2. Prefer the `sha-…` tag. It never changes, so you know what runs, and a new one makes ArgoCD start the new version.
3. With a tag that moves, such as `main`, set `image.pullPolicy: Always`. Kubernetes only looks for a newer image when
   the pod starts, so restart it yourself.
4. If the package is private, make a pull secret and name it in `imagePullSecrets`.

If your fork makes [releases](../FORKING.md#everything), it publishes its own chart at
`oci://ghcr.io/your-name/charts/crible`, and that one has your image in it already.

## Ask for a sign-in

Without it, everybody who can open the address can use crible. The chart has settings for it, under `oidc`. With
Pocket-ID, or another provider:

1. Add crible there as a client. The callback address is the one of crible, followed by `/auth/callback`. [Single
   sign-on](../SSO.md#pocket-id-step-by-step) shows how, in its steps 1 to 4. The rest is here.
2. Put the client secret in a Secret, with a session secret that you make up:

   ```sh
   kubectl -n crible create secret generic crible-oidc \
     --from-literal=client-secret='the-secret-of-your-provider' \
     --from-literal=session-secret="$(openssl rand -hex 32)"
   ```

3. Turn it on in the values:

   ```yaml
   oidc:
     enabled: true
     issuer: https://id.example.com
     clientId: the-id-of-your-provider
     publicUrl: https://crible.example.com
     allowedEmails:
       - you@example.com
     existingSecret: crible-oidc
   ```

4. **Check that it asks.** Open crible in a private window: it must show « Sign in to crible ». An image older than the
   sign-in does not know these settings. The chart then keeps the pod from getting requests, and
   `kubectl -n crible describe pod` says `crible runs with no sign-in`: [use a newer image](#the-image-of-your-fork).

- `publicUrl` is where people open crible. It must be https. Leave it out if `ingress.tls` is filled in: the chart then
  takes the first host of the ingress.
- **The secrets are never in the values.** The chart refuses `CRIBLE_OIDC_…` in `extraEnv`. Use the settings above.
- Without the session secret (`sessionSecretKey: ""`), everyone has to sign in again after each restart of the pod.
- After you change the Secret, restart the pod: `kubectl -n crible rollout restart deploy/crible`.
- To turn it off, empty the other `oidc` values too. Otherwise the chart refuses, so that crible is not open by mistake.

A public client, groups and your own certificate authority: [README of the
chart](../../charts/crible/README.md#sign-in-with-pocket-id-or-another-provider).

## An alert every morning

`cronJobs` runs any `crible` command on the same data. This one reads the Swedish registers, then looks for news, after
the nightly job at 6:00 UTC:

```yaml
cronJobs:
  fetch-fi:
    schedule: "0 9 * * *"
    timeZone: Europe/Stockholm
    args: [fetch-fi]
  swedish-value:
    schedule: "30 9 * * 1-5"
    timeZone: Europe/Stockholm
    args:
      - alert
      - swedish-value
      - "piotroski_f >= 7 AND country = 'SE'"
    env:
      - name: CRIBLE_ALERT_URL
        valueFrom:
          secretKeyRef:
            name: crible-ntfy
            key: url
```

The address of your ntfy topic is in a Secret, because whoever knows it can read the messages:

```sh
kubectl -n crible create secret generic crible-ntfy --from-literal=url='https://ntfy.sh/your-long-topic'
```

The nightly job replaces the dataset. It keeps what these two write: the Swedish registers and the memory of the alerts.
An alert reads the whole dataset in a pod of its own, so the node needs about 2.2 GB more for a moment.

More on [alerts](alerts.md) and on [the registers](../guide/swedish-stocks.md#insiders-and-short-sellers).

## When something is wrong

```sh
kubectl -n crible get pods
kubectl -n crible logs deploy/crible -c bootstrap     # the first download
kubectl -n crible logs deploy/crible -c api           # the web page and the API
```

- **The pod stays at `Init`**: the first download runs. Its log says how it goes.
- **`OOMKilled`**: the memory limit is too low: [Memory](../../charts/crible/README.md#memory).
- **The pod does not start after you set up the sign-in**: `kubectl -n crible describe pod` names the Secret or the key
  that is missing.
- **It starts again and again**: the last line of the `api` log names the variable that is wrong.

Other messages: [Troubleshooting](troubleshooting.md).

## Next

- [README of the chart](../../charts/crible/README.md) — every value, upgrade, uninstall
- [Single sign-on](../SSO.md) — who may come in
- [Keep the data fresh](keeping-data-fresh.md) — the published dataset or your own crawl
