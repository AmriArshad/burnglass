#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Builds the Plasma 6 test image. Optional settings, all for networks that need them:
#   HTTPS_PROXY            passed to the build, not stored in the image
#   BURNGLASS_CA_FILE      a CA bundle to trust while packages download
#   BURNGLASS_MIRROR       another Ubuntu mirror, for example an https:// one
#   BURNGLASS_ENGINE       docker (default) or podman
#   BURNGLASS_IMAGE        the image tag
set -euo pipefail
cd "$(dirname "$0")/.."

engine=${BURNGLASS_ENGINE:-docker}
image=${BURNGLASS_IMAGE:-burnglass-plasma:26.10}
command -v "$engine" >/dev/null || { echo "container-build: '$engine' is not installed" >&2; exit 1; }

args=(--network host -t "$image" -f container/Containerfile)
[ -n "${HTTPS_PROXY:-}" ] && args+=(--build-arg "HTTPS_PROXY=$HTTPS_PROXY" --build-arg "https_proxy=$HTTPS_PROXY")
[ -n "${BURNGLASS_CA_FILE:-}" ] && args+=(--secret "id=ca,src=$BURNGLASS_CA_FILE")
[ -n "${BURNGLASS_MIRROR:-}" ] && args+=(--build-arg "UBUNTU_MIRROR=$BURNGLASS_MIRROR")

"$engine" build "${args[@]}" container
echo "Built $image"
