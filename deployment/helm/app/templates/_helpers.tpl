{{- define "lsk-app.name" -}}
{{- .Values.application.name -}}
{{- end -}}

{{- define "lsk-app.fullname" -}}
{{- printf "%s" .Values.application.name -}}
{{- end -}}

{{- define "lsk-app.labels" -}}
app.kubernetes.io/name: {{ include "lsk-app.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version }}
{{- with .Values.podLabels }}
{{ toYaml . }}
{{- end }}
{{- end -}}

{{- define "lsk-app.selectorLabels" -}}
app.kubernetes.io/name: {{ include "lsk-app.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "lsk-app.serviceAccountName" -}}
{{- default .Values.application.name .Values.serviceAccount.name -}}
{{- end -}}

{{- define "lsk-app.secretName" -}}
{{- default (printf "%s-runtime" .Values.application.name) .Values.secrets.name -}}
{{- end -}}

{{- define "lsk-app.image" -}}
{{- if .Values.image.digest -}}
{{ .Values.image.repository }}@{{ .Values.image.digest }}
{{- else -}}
{{ .Values.image.repository }}:{{ .Values.image.tag }}
{{- end -}}
{{- end -}}
