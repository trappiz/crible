# crible Helm chart

Runs [crible](https://github.com/maxgfr/crible), the self-hosted stock screener, on Kubernetes.
It needs Kubernetes 1.27 or newer, a volume of 20 GB, and no API key.

> **There is no login unless you turn it on.** Anyone who can open its address can use it. Keep it
> on a private network, or [make people sign in](#sign-in-with-pocket-id-or-another-provider).

## Install

```bash
helm install crible oci://ghcr.io/maxgfr/charts/crible --namespace crible --create-namespace
kubectl -n crible port-forward svc/crible 8000:80     # then open http://localhost:8000
```

The first start downloads the published dataset (2 GB) before the app answers. That can take
several minutes. If you use `--wait`, give it time: `--wait --timeout 30m`.

To see it before you install it, or to read every setting:

```bash
helm template crible oci://ghcr.io/maxgfr/charts/crible
helm show values oci://ghcr.io/maxgfr/charts/crible
```

From a clone of the repository, use `./charts/crible` in place of the `oci://` address.

## What you get

- One pod with the API and the web page. There is always one: it holds the data volume.
- A volume claim of 20 GB. It stays when you uninstall, unless `persistence.keep` is `false`.
- A job every night that downloads the dataset published that night.

The containers run as a normal user (uid 1000) on a read-only file system, without a
service account token.

## Where the data comes from

Pick one. The chart refuses both at once, because the first would erase the work of the second.

| | Follow the published dataset (default) | Crawl it yourself |
|---|---|---|
| Settings | `sync.enabled: true` | `sync.enabled: false`, `ingest.enabled: true` |
| What runs | a job once a night | a second container, all day |
| Coverage | all that crible publishes | grows from there, within your request budget |

To download the dataset now, without waiting for the night:

```bash
kubectl -n crible create job --from=cronjob/crible-sync crible-sync-manual
```

**The light dataset.** `bootstrap.light: true` downloads 170 MB instead of 2 GB. Every screen
works, but there are no price charts and you cannot crawl on top of it.

**When you crawl.** The crawler shares the pod with the API. If it crashes again and again,
Kubernetes stops sending requests to the pod until it runs. The memory it needs was not
measured for this chart: raise `ingest.resources` if it gets killed.

## Memory

The first screen of the full dataset peaks at about 2.2 GB, then memory goes down. The API's
limit is 3 GB for that reason. With a lower limit the container gets killed on that first screen.

## Examples

### Ingress with a certificate from cert-manager

```yaml
ingress:
  enabled: true
  className: nginx
  annotations:
    cert-manager.io/cluster-issuer: letsencrypt
  hosts:
    - host: crible.example.com
  tls:
    - secretName: crible-tls
      hosts:
        - crible.example.com
```

### Sign-in with Pocket-ID, or another provider

crible can ask people to sign in with an OpenID Connect provider, such as Pocket-ID, Authelia,
Authentik or Keycloak. [Single sign-on](https://github.com/maxgfr/crible/blob/main/docs/SSO.md)
explains the settings, and has notes for each provider.

1. In Pocket-ID, add an OIDC client. Its callback URL is your address followed by
   `/auth/callback`, for example `https://crible.example.com/auth/callback`.
2. Put the client secret in a Secret, in the namespace of crible. The session secret signs the
   cookies: any random text of 32 bytes or more.

   ```bash
   kubectl -n crible create secret generic crible-oidc \
     --from-literal=client-secret='the-secret-pocket-id-gave-you' \
     --from-literal=session-secret="$(openssl rand -hex 32)"
   ```

3. Turn it on in the values:

   ```yaml
   ingress:
     enabled: true
     hosts:
       - host: crible.example.com
     tls:
       - secretName: crible-tls
         hosts:
           - crible.example.com
   oidc:
     enabled: true
     issuer: https://id.example.com
     clientId: the-id-pocket-id-gave-you
     allowedEmails:
       - you@example.com
     existingSecret: crible-oidc
   ```

**Then check that it asks.** Open crible in a private window: it must show « Sign in to crible ». An
image older than the sign-in (`v0.22.3` and before) does not know these settings. The chart then keeps
the pod from getting requests: `kubectl -n crible describe pod` says `crible runs with no sign-in`.
Take a newer `image.tag`.

Good to know:

- **The address.** `oidc.publicUrl` is where people open crible. With an ingress that has `tls`, it
  is `https://` and the first host. Set it yourself in any other case, such as a proxy outside the
  cluster. It must be `https`, except for `http://localhost:8000` with a port-forward.
- **Secrets are never in the values.** The chart reads them only from a Secret you made. A key that
  is missing from it keeps the pod from starting: `kubectl -n crible describe pod` names it.
- **A public client** has no client secret. Set `oidc.clientSecretKey: ""`, or leave
  `oidc.existingSecret` empty if you have no session secret either.
- **Without a session secret** (`oidc.sessionSecretKey: ""`), sign-in works, but each restart of
  the pod signs everyone out.
- **No list** means that everyone your provider lets through may come in.
- **To turn it off**, set `oidc.enabled: false` and empty the other `oidc` values. The chart refuses
  a sign-in that is filled in but off, so that crible is not open by mistake.
- After you change the Secret, restart the pod yourself:
  `kubectl -n crible rollout restart deploy/crible`.
- The pod must be able to reach the provider at the address in `oidc.issuer`. If its certificate is
  from your own authority, mount the file with `extraVolumes` and `extraVolumeMounts`, and give its
  path as `SSL_CERT_FILE` in `extraEnv`. It replaces the usual authorities, for the downloads too,
  so put those in the file as well.

### ArgoCD

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: crible
  namespace: argocd
spec:
  project: default
  source:
    repoURL: ghcr.io/maxgfr/charts   # without oci://
    chart: crible
    targetRevision: X.Y.Z            # the version of a crible release
    helm:
      valuesObject:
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

The chart renders the same text every time, so the app does not show as changed by itself.

### Your own colours

`ui.customCss` is loaded after crible's own styles. The names of the colours are in
[`ui/src/tokens.css`](https://github.com/maxgfr/crible/blob/main/ui/src/tokens.css). A change
restarts the pod.

```yaml
ui:
  customCss: |
    :root,
    :root[data-theme="dark"] {
      --color-primary: oklch(0.77 0.12 195);
    }
    :root[data-theme="light"] {
      --color-primary: oklch(0.5 0.085 195);
    }
```

### A crible command on a schedule

`cronJobs` runs any `crible` command on the same data. This one writes a list every weekday,
after the nightly sync:

```yaml
cronJobs:
  strong:
    schedule: "30 9 * * 1-5"
    timeZone: Europe/Paris
    args: [export, --preset, piotroski-strong, --out, /data/strong.csv]
```

These two fetch the insider trades and short positions of Swedish companies, then send a message
when a company enters or leaves a screen:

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

The address, of an ntfy topic for example, comes from a Secret you make:

```bash
kubectl -n crible create secret generic crible-ntfy \
  --from-literal=url='https://ntfy.sh/your-long-topic'
```

More on [alerts](https://github.com/maxgfr/crible/blob/main/docs/run/alerts.md) and on [the Swedish
registers](https://github.com/maxgfr/crible/blob/main/docs/guide/swedish-stocks.md#insiders-and-short-sellers).

Each job takes these settings:

| Setting | Default | |
|---|---|---|
| `schedule` | required | cron schedule |
| `args` | required | what comes after `crible` |
| `enabled` | `true` | `false` keeps the settings but creates no job |
| `timeZone` | `Etc/UTC` | time zone of the schedule |
| `env` | `[]` | environment, on top of `extraEnv` |
| `activeDeadlineSeconds` | `14400` | stopped after this long (4 hours) |
| `resources` | those of the API | requests and limits |

A job that screens, such as `alert` or `export`, needs as much memory as the first screen of the
API, for a moment and in a pod of its own: see [Memory](#memory).

A job that fails is not tried again before its next time. The name of a job has at most
30 lower-case letters, digits and dashes. `sync` is taken.

A command that changes the dataset, such as `ingest`, does not go with the nightly sync: the sync
replaces it all. What `fetch-fi` and `alert` write is kept.

### A dataset published by your fork

```yaml
bootstrap:
  repo: your-name/crible
```

### Several settings from a Secret

```yaml
envFrom:
  - secretRef:
      name: crible-env
```

Restart the pod yourself after you change the Secret. For the sign-in, use the `oidc` values
instead: `envFrom` goes to every container.

A variable the chart sets itself wins over the Secret. That goes for `ingest.budgetPerHour` and
`ingest.computeWorkers`, which always have a value: change those in the values.

## Values

| Value | Default | What it does |
|---|---|---|
| `nameOverride` | `""` | replaces `crible` in names and labels |
| `fullnameOverride` | `""` | replaces the whole name of the objects |
| `image.repository` | `ghcr.io/maxgfr/crible` | image to run. The chart of a fork has the fork's image |
| `image.tag` | `""` | empty = `v` and the version of the chart. A fork that makes no releases has no such image: set `sha-…` or `main` |
| `image.pullPolicy` | `IfNotPresent` | use `Always` with a tag that moves, such as `main` |
| `imagePullSecrets` | `[]` | `- name: my-secret` for a private registry |
| `bootstrap.enabled` | `true` | download the published dataset when the volume has none |
| `bootstrap.repo` | `""` | GitHub repository that publishes it, empty = `maxgfr/crible`. The sync uses it too |
| `bootstrap.light` | `false` | the light dataset. The sync uses it too |
| `bootstrap.resources` | 512Mi, limit 2Gi | requests and limits of that download |
| `sync.enabled` | `true` | replace the dataset every night with the published one |
| `sync.schedule` | `0 6 * * *` | when. The dataset is built from 23:47 UTC, in about 4 hours |
| `sync.timeZone` | `Etc/UTC` | time zone of the schedule |
| `sync.resources` | 512Mi, limit 2Gi | requests and limits of the sync |
| `ingest.enabled` | `false` | crawl the sources yourself |
| `ingest.budgetPerHour` | `330` | requests to Yahoo per hour |
| `ingest.secUserAgent` | `""` | name and contact email sent to the SEC |
| `ingest.edgarBulk` | `false` | all US statements, a download of about 1.4 GB a week |
| `ingest.computeWorkers` | `1` | processes for a full compute, about 1 GB of memory each |
| `ingest.heartbeatMaxAgeSeconds` | `7200` | restart the crawler after this long without a sign of life |
| `ingest.env` | `[]` | environment of the crawler, on top of `extraEnv` |
| `ingest.resources` | 1Gi, limit 4Gi | requests and limits of the crawler |
| `cronJobs` | `{}` | crible commands on a schedule, see above |
| `persistence.enabled` | `true` | `false` = the data goes away with the pod. Needs `sync.enabled: false` |
| `persistence.existingClaim` | `""` | use this claim instead of creating one |
| `persistence.storageClass` | `""` | empty = the cluster's default class, `-` = no class |
| `persistence.size` | `20Gi` | the dataset takes 4.5 GB, and a sync 7 GB more while it runs |
| `persistence.accessModes` | `[ReadWriteOnce]` | with `ReadWriteMany`, jobs may run on any node |
| `persistence.annotations` | `{}` | annotations of the claim |
| `persistence.keep` | `true` | keep the claim on `helm uninstall` |
| `ui.customCss` | `""` | CSS loaded after crible's own |
| `service.type` | `ClusterIP` | or `NodePort`, `LoadBalancer` |
| `service.port` | `80` | port of the Service |
| `service.annotations` | `{}` | annotations of the Service |
| `ingress.enabled` | `false` | create an Ingress |
| `ingress.className` | `""` | empty = the cluster's default class |
| `ingress.annotations` | `{}` | annotations of the Ingress |
| `ingress.hosts` | `[]` | `host`, and `paths` (default `/`) |
| `ingress.tls` | `[]` | `secretName` and `hosts` |
| `oidc.enabled` | `false` | make people sign in, see [Sign-in](#sign-in-with-pocket-id-or-another-provider) |
| `oidc.issuer` | `""` | address of your provider, exactly as it writes it. Required |
| `oidc.clientId` | `""` | client ID your provider gave you. Required |
| `oidc.publicUrl` | `""` | address people open crible at. Empty = `https://` and the first ingress host, if the ingress has `tls` |
| `oidc.scopes` | `""` | empty = `openid profile email`, plus `groups` with `allowedGroups` |
| `oidc.allowedEmails` | `[]` | who may come in, by verified email |
| `oidc.allowedGroups` | `[]` | who may come in, by group. One of the two lists is enough |
| `oidc.sessionHours` | `12` | how long people stay signed in |
| `oidc.existingSecret` | `""` | Secret that holds the two keys below |
| `oidc.clientSecretKey` | `client-secret` | key of the client secret, `""` = a public client |
| `oidc.sessionSecretKey` | `session-secret` | key of the session secret, `""` = a restart signs everyone out |
| `resources` | 512Mi, limit 3Gi | requests and limits of the API, see [Memory](#memory) |
| `extraEnv` | `[]` | environment of every crible container. Not for the sign-in |
| `envFrom` | `[]` | the same, from Secrets or ConfigMaps |
| `extraVolumes` | `[]` | more volumes, on every pod |
| `extraVolumeMounts` | `[]` | where every crible container mounts them |
| `podAnnotations` | `{}` | annotations of the app's pod |
| `podLabels` | `{}` | labels of the app's pod |
| `affinity` | `{}` | affinity of the app's pod. The jobs follow it to its node |
| `nodeSelector` | `{}` | on every pod |
| `tolerations` | `[]` | on every pod |
| `podSecurityContext` | uid and gid 1000 | security settings of every pod |
| `securityContext` | read-only, no privileges | security settings of every container |

A name that is not in this table is refused, so a typo does not go unnoticed.

## Upgrade

```bash
helm upgrade crible oci://ghcr.io/maxgfr/charts/crible --namespace crible --reset-then-reuse-values
```

- The chart has the version of crible: chart `X.Y.Z` runs image `vX.Y.Z`.
- The app is down for a moment, because the old pod has to let go of the volume first.
- The class and the access mode of a volume claim cannot change once it exists. Its size can
  grow if the storage class allows it.
- From the light dataset to the full one: set `bootstrap.light: false`, then run the sync now.
  To crawl, wait for that sync to end before you switch from `sync` to `ingest`.
- From the full dataset to the light one: not possible on the same volume. crible refuses to
  replace the full one. Start with a new volume.
- Coming from your own manifests: give your claim in `persistence.existingClaim`. The files
  must belong to uid 1000.

## Uninstall

```bash
helm uninstall crible --namespace crible
kubectl -n crible delete pvc crible-data     # the data too: this cannot be undone
```
