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
{{- end }}
