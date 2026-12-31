{{- define "crible.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "crible.fullname" -}}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}

{{/* A CronJob's name has 52 characters at most: the end of it, which tells the
jobs apart, stays whole. */}}
{{- define "crible.cronJobName" -}}
{{- $room := int (sub 51 (len .name)) }}
{{- printf "%s-%s" (include "crible.fullname" .root | trunc $room | trimSuffix "-") .name }}
{{- end }}

{{/* Quoted: a release may be called 2024, and a label is never a number. */}}
{{- define "crible.instanceLabels" -}}
app.kubernetes.io/name: {{ include "crible.name" . | quote }}
app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end }}

{{/* What the Service, the Deployment and the jobs' affinity look for. The pods
of the jobs have another component, or the Service would send them requests. */}}
{{- define "crible.selectorLabels" -}}
{{ include "crible.instanceLabels" . }}
app.kubernetes.io/component: app
{{- end }}

{{/* Not on the pods: they would restart with every version of the chart. */}}
{{- define "crible.chartLabels" -}}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- define "crible.labels" -}}
{{ include "crible.instanceLabels" . }}
{{ include "crible.chartLabels" . }}
{{- end }}

{{- define "crible.image" -}}
{{ .Values.image.repository }}:{{ .Values.image.tag | default (printf "v%s" .Chart.AppVersion) }}
{{- end }}

{{/* Same for every pod. */}}
{{- define "crible.podSpec" -}}
automountServiceAccountToken: false
enableServiceLinks: false
{{- with .Values.imagePullSecrets }}
imagePullSecrets:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with .Values.podSecurityContext }}
securityContext:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with .Values.nodeSelector }}
nodeSelector:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with .Values.tolerations }}
tolerations:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end }}

{{/* Same for every container. */}}
{{- define "crible.container" -}}
image: {{ include "crible.image" . | quote }}
imagePullPolicy: {{ .Values.image.pullPolicy }}
{{- with .Values.securityContext }}
securityContext:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end }}

{{- define "crible.envFrom" -}}
{{- with .Values.envFrom -}}
envFrom:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end }}

{{- define "crible.volumeMounts" -}}
- name: data
  mountPath: /data
# DuckDB's extensions and yfinance's cache
- name: home
  mountPath: /home/crible
- name: tmp
  mountPath: /tmp
{{- with .Values.extraVolumeMounts }}
{{ toYaml . }}
{{- end }}
{{- end }}

{{- define "crible.volumes" -}}
- name: data
  {{- if .Values.persistence.enabled }}
  persistentVolumeClaim:
    claimName: {{ .Values.persistence.existingClaim | default (printf "%s-data" (include "crible.fullname" .)) | quote }}
  {{- else }}
  emptyDir: {}
  {{- end }}
- name: home
  emptyDir: {}
- name: tmp
  emptyDir: {}
{{- with .Values.extraVolumes }}
{{ toYaml . }}
{{- end }}
{{- end }}

{{/* Lists of environment variables put together. Of two with the same name only
the last is kept: a server-side apply, the default of Helm 4, refuses both. */}}
{{- define "crible.env" -}}
{{- $last := dict }}
{{- $all := list }}
{{- range . }}
{{- range . }}
{{- $_ := set $last .name (len $all) }}
{{- $all = append $all . }}
{{- end }}
{{- end }}
{{- $env := list }}
{{- range $i, $var := $all }}
{{- if eq $i (get $last $var.name) }}
{{- $env = append $env $var }}
{{- end }}
{{- end }}
{{- toJson $env }}
{{- end }}

{{/* The environment of a command that downloads the published dataset. */}}
{{- define "crible.datasetEnv" -}}
{{- $env := list }}
{{- with .Values.bootstrap.repo }}
{{- $env = append $env (dict "name" "CRIBLE_DATA_REPO" "value" .) }}
{{- end }}
{{- include "crible.env" (list $env .Values.extraEnv) }}
{{- end }}

{{/* The address people open crible at, without a slash at the end. Empty when
the values do not tell: a host with a * is no address. */}}
{{- define "crible.publicUrl" -}}
{{- if .Values.oidc.publicUrl }}
{{- .Values.oidc.publicUrl | trimAll "/" }}
{{- else if and .Values.ingress.enabled .Values.ingress.tls .Values.ingress.hosts }}
{{- $host := (first .Values.ingress.hosts).host }}
{{- if not (contains "*" $host) }}
{{- printf "https://%s" $host }}
{{- end }}
{{- end }}
{{- end }}

{{/* The files to mount from oidc.existingSecret. */}}
{{- define "crible.oidcFiles" -}}
{{- $files := list }}
{{- with .Values.oidc }}
{{- if and .enabled .existingSecret }}
{{- with .clientSecretKey }}
{{- $files = append $files (dict "key" . "path" "client-secret") }}
{{- end }}
{{- with .sessionSecretKey }}
{{- $files = append $files (dict "key" . "path" "session-secret") }}
{{- end }}
{{- end }}
{{- end }}
{{- toJson $files }}
{{- end }}

{{/* The sign-in, for the API only. With oidc.enabled=false not one of these may
be there: crible takes a single one for a sign-in that is half set up, and does
not start. The secrets are files, because crible refuses an empty file but takes
an empty variable for one that is not set. */}}
{{- define "crible.oidcEnv" -}}
{{- $env := list }}
{{- if .Values.oidc.enabled }}
{{- $env = append $env (dict "name" "CRIBLE_PUBLIC_URL" "value" (include "crible.publicUrl" .)) }}
{{- with .Values.oidc }}
{{- $env = append $env (dict "name" "CRIBLE_OIDC_ISSUER" "value" .issuer) }}
{{- $env = append $env (dict "name" "CRIBLE_OIDC_CLIENT_ID" "value" .clientId) }}
{{- with .scopes }}
{{- $env = append $env (dict "name" "CRIBLE_OIDC_SCOPES" "value" .) }}
{{- end }}
{{- with .allowedEmails }}
{{- $env = append $env (dict "name" "CRIBLE_OIDC_ALLOWED_EMAILS" "value" (join "," .)) }}
{{- end }}
{{- with .allowedGroups }}
{{- $env = append $env (dict "name" "CRIBLE_OIDC_ALLOWED_GROUPS" "value" (join "," .)) }}
{{- end }}
{{- with .sessionHours }}
{{- $env = append $env (dict "name" "CRIBLE_SESSION_HOURS" "value" (int64 . | toString)) }}
{{- end }}
{{- end }}
{{- $names := dict "client-secret" "CRIBLE_OIDC_CLIENT_SECRET_FILE" "session-secret" "CRIBLE_SESSION_SECRET_FILE" }}
{{- range include "crible.oidcFiles" . | fromJsonArray }}
{{- $env = append $env (dict "name" (get $names .path) "value" (printf "/etc/crible-oidc/%s" .path)) }}
{{- end }}
{{- end }}
{{- toJson $env }}
{{- end }}

{{/* A CronJob on the app's volume: root, name, schedule, timeZone, args, env,
resources, backoffLimit, activeDeadlineSeconds. */}}
{{- define "crible.cronJob" -}}
{{- $root := .root -}}
apiVersion: batch/v1
kind: CronJob
metadata:
  name: {{ include "crible.cronJobName" . }}
  namespace: {{ $root.Release.Namespace | quote }}
  labels:
    {{- include "crible.labels" $root | nindent 4 }}
    app.kubernetes.io/component: job-{{ .name }}
spec:
  schedule: {{ .schedule | quote }}
  timeZone: {{ .timeZone | quote }}
  concurrencyPolicy: Forbid
  startingDeadlineSeconds: 3600
  successfulJobsHistoryLimit: 1
  failedJobsHistoryLimit: 3
  jobTemplate:
    spec:
      backoffLimit: {{ .backoffLimit }}
      activeDeadlineSeconds: {{ int64 .activeDeadlineSeconds }}
      template:
        metadata:
          labels:
            {{- include "crible.instanceLabels" $root | nindent 12 }}
            app.kubernetes.io/component: job-{{ .name }}
        spec:
          restartPolicy: Never
          {{- include "crible.podSpec" $root | nindent 10 }}
          {{- if not (has "ReadWriteMany" $root.Values.persistence.accessModes) }}
          # one node at a time can mount the volume: run where the app runs
          affinity:
            podAffinity:
              requiredDuringSchedulingIgnoredDuringExecution:
                - labelSelector:
                    matchLabels:
                      {{- include "crible.selectorLabels" $root | nindent 22 }}
                  topologyKey: kubernetes.io/hostname
          {{- end }}
          containers:
            - name: crible
              {{- include "crible.container" $root | nindent 14 }}
              command: ["crible"]
              args:
                {{- toYaml .args | nindent 16 }}
              {{- with .env }}
              env:
                {{- toYaml . | nindent 16 }}
              {{- end }}
              {{- with include "crible.envFrom" $root }}
              {{- . | nindent 14 }}
              {{- end }}
              resources:
                {{- toYaml .resources | nindent 16 }}
              volumeMounts:
                {{- include "crible.volumeMounts" $root | nindent 16 }}
          volumes:
            {{- include "crible.volumes" $root | nindent 12 }}
{{- end }}

{{/* Settings that contradict each other: refused here, with what to change. */}}
{{- define "crible.validate" -}}
{{- $jobs := list }}
{{- if .Values.sync.enabled }}
{{- $jobs = append $jobs "sync.enabled" }}
{{- end }}
{{- range $name, $job := .Values.cronJobs }}
{{- if dig "enabled" true $job }}
{{- $jobs = append $jobs (printf "cronJobs.%s" $name) }}
{{- end }}
{{- end }}
{{- if and .Values.sync.enabled .Values.ingest.enabled }}
{{- fail "sync and ingest are both on, and the sync would replace what ingest crawled. Set sync.enabled=false to crawl yourself, or ingest.enabled=false to follow the published dataset." }}
{{- end }}
{{- if and .Values.ingest.enabled .Values.bootstrap.enabled .Values.bootstrap.light }}
{{- fail "ingest cannot crawl on top of the light dataset. Set bootstrap.light=false." }}
{{- end }}
{{- if and $jobs (not .Values.persistence.enabled) }}
{{- fail (printf "%s needs a volume shared with the app. Set persistence.enabled=true, or turn it off." (join ", " $jobs)) }}
{{- end }}
{{- if and $jobs (has "ReadWriteOncePod" .Values.persistence.accessModes) }}
{{- fail (printf "%s cannot mount a ReadWriteOncePod volume that the app holds. Use ReadWriteOnce, or turn it off." (join ", " $jobs)) }}
{{- end }}
{{- if and .Values.ingress.enabled (not .Values.ingress.hosts) }}
{{- fail "ingress.enabled needs at least one entry in ingress.hosts." }}
{{- end }}
{{- range .Values.extraEnv }}
{{- if regexMatch "^CRIBLE_(OIDC_|SESSION_|PUBLIC_URL)" .name }}
{{- fail (printf "extraEnv holds %s, which would go to every container. Use the oidc values for the sign-in." .name) }}
{{- end }}
{{- end }}
{{- include "crible.validateOidc" . }}
{{- end }}

{{- define "crible.validateOidc" -}}
{{- $oidc := .Values.oidc }}
{{- if $oidc.enabled }}
{{- if not $oidc.issuer }}
{{- fail "oidc.enabled needs oidc.issuer, the address of your provider, such as https://id.example.com." }}
{{- end }}
{{- if contains "/.well-known/" $oidc.issuer }}
{{- fail "oidc.issuer is the address before /.well-known/." }}
{{- end }}
{{- if not $oidc.clientId }}
{{- fail "oidc.enabled needs oidc.clientId, which your provider gave you." }}
{{- end }}
{{- $url := include "crible.publicUrl" . }}
{{- if not $url }}
{{- fail "oidc.enabled needs oidc.publicUrl, the address people open crible at, such as https://crible.example.com. The chart finds it by itself only when the ingress has tls and its first host has no *." }}
{{- end }}
{{- if not (regexMatch "^https?://[^/]+$" $url) }}
{{- fail (printf "oidc.publicUrl must have no path, not %s: crible is served at the root of a host." $url) }}
{{- end }}
{{- if and (hasPrefix "http://" $url) (not (regexMatch "^http://(localhost|127\\.0\\.0\\.1|\\[::1\\])(:[0-9]+)?$" $url)) }}
{{- fail (printf "oidc.publicUrl must start with https://, not %s: anyone on the same network could take over a session. http:// is for localhost only." $url) }}
{{- end }}
{{- if and $oidc.existingSecret (not $oidc.clientSecretKey) (not $oidc.sessionSecretKey) }}
{{- fail "oidc.existingSecret is set, but nothing would be read from it. Set oidc.clientSecretKey or oidc.sessionSecretKey, or leave oidc.existingSecret empty." }}
{{- end }}
{{- else }}
{{- $set := list }}
{{- range list "issuer" "clientId" "publicUrl" "scopes" "allowedEmails" "allowedGroups" "existingSecret" }}
{{- if get $oidc . }}
{{- $set = append $set (printf "oidc.%s" .) }}
{{- end }}
{{- end }}
{{- if $set }}
{{- fail (printf "oidc.enabled is false, so crible would be open to anyone, but %s is set. Set oidc.enabled=true, or empty the other oidc values to run without a sign-in." (join ", " $set)) }}
{{- end }}
{{- end }}
{{- end }}
