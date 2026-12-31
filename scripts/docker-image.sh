#!/usr/bin/env bash
# Where the Docker image of this repository goes. Prints `image=`, `registry=`
# and `platforms=`, for $GITHUB_OUTPUT.
#
#   docker-image.sh           the name of the image, without a tag
#   docker-image.sh BRANCH    and `branch=`, the name with the tag of a branch;
#                             empty when that tag belongs to something else
#
# CRIBLE_IMAGE            full name, without a tag (ghcr.io/<repository>)
# CRIBLE_IMAGE_PLATFORMS  what it is built for (linux/amd64,linux/arm64)
# HAS_USERNAME, HAS_PASSWORD  "true" when the repository has its own login: the
#                         token of GitHub is for ghcr.io, no other registry may
#                         see it
set -euo pipefail
export LC_ALL=C # a-z are 26 letters

refuse() {
  echo "::error::$1 (docs/FORKING.md)" >&2
  exit 1
}

# Docker refuses capitals, the name of a repository may have some
image="$(printf %s "${CRIBLE_IMAGE:-ghcr.io/$GITHUB_REPOSITORY}" | tr '[:upper:]' '[:lower:]')"

# the rule of Docker: user/x is on docker.io, a.b/x and a:5000/x name a registry
first="${image%%/*}"
case "$first" in
  *.* | *:* | localhost) ;;
  *) image="docker.io/$image" ;;
esac
registry="${image%%/*}"

part='[a-z0-9]+((\.|_|__|-+)[a-z0-9]+)*'
[[ "$image" =~ ^[a-z0-9.-]+(:[0-9]+)?(/$part)+$ ]] ||
  refuse "CRIBLE_IMAGE must be a full image name without a tag, like ghcr.io/owner/crible, not '${image//$'\n'/ }'"
[[ "$image" =~ ^docker\.io/[^/]+$ ]] && refuse "CRIBLE_IMAGE needs an account on docker.io, like docker.io/user/crible"

platforms="${CRIBLE_IMAGE_PLATFORMS:-linux/amd64,linux/arm64}"
[[ "$platforms" =~ ^[a-z0-9/,\ ]+$ ]] ||
  refuse "CRIBLE_IMAGE_PLATFORMS must be a list like linux/amd64,linux/arm64"

if [ "${HAS_USERNAME:-false}" != "${HAS_PASSWORD:-false}" ]; then
  refuse "REGISTRY_USERNAME and REGISTRY_PASSWORD go together: only one is set"
elif [ "$registry" != ghcr.io ] && [ "${HAS_PASSWORD:-false}" != true ]; then
  refuse "$registry needs a login: set REGISTRY_USERNAME and REGISTRY_PASSWORD"
fi

echo "image=$image"
echo "registry=$registry"
echo "platforms=$platforms"

if [ $# -gt 0 ]; then
  # feat/x gives feat-x; a tag starts with a letter, a digit or _
  tag="$(printf %s "$1" | tr -c 'A-Za-z0-9_.-' '-' | sed 's/^[.-]*//' | cut -c1-128)"
  case "$tag" in
    '' | main | latest | sha-* | v[0-9]*)
      echo "::notice::the tag '$tag' is not for a branch: only sha-… is pushed" >&2
      echo "branch="
      ;;
    *) echo "branch=$image:$tag" ;;
  esac
fi
