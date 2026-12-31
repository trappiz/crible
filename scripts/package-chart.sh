#!/usr/bin/env bash
# Package the Helm chart for a release:
#
#   package-chart.sh VERSION OWNER/REPO OUT_DIR   writes OUT_DIR/crible-VERSION.tgz
#
# The packaged chart runs the image of OWNER/REPO, so that a fork's chart does
# not install the image of the repository it was forked from. The files of the
# checkout are left as they are.
#
# CRIBLE_IMAGE  the full name of that image, without a tag, when it is not
#               ghcr.io/OWNER/REPO (scripts/docker-image.sh works it out)
set -euo pipefail

version="${1:?version}"
repository="$(echo "${2:?owner/repo}" | tr '[:upper:]' '[:lower:]')" # as a registry wants it
out="${3:?output directory}"

chart="$(cd "$(dirname "$0")/../charts/crible" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cp -R "$chart" "$work/crible"

image="${CRIBLE_IMAGE:-ghcr.io/$repository}"
sed "s#^  repository: .*#  repository: $image#" "$chart/values.yaml" > "$work/crible/values.yaml"
# ghcr.io links the package to the repository named here
sed "s#^  - https://github.com/.*#  - https://github.com/$repository#" "$chart/Chart.yaml" > "$work/crible/Chart.yaml"

if ! helm template crible "$work/crible" --set image.tag=check | grep -qF "image: \"$image:check\""; then
  echo "::error::the packaged chart does not run $image" >&2
  exit 1
fi
helm package "$work/crible" --version "$version" --app-version "$version" --destination "$out"
