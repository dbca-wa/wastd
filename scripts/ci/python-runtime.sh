#!/usr/bin/env bash
# Keep the two Python stages and the tested interpreter in agreement.
set -euo pipefail
dockerfile="${1:-Dockerfile}"
if ! image="$(awk '
  toupper($1) == "FROM" && $2 ~ /^python:/ { count++; if (count == 1) first = $2; else if ($2 != first) mismatch = 1 }
  END { if (count != 2 || mismatch) exit 1; print first }
' "$dockerfile")"; then
  echo "Expected matching Python builder and runtime image tags" >&2
  exit 1
fi
if [[ ! "$image" =~ ^python:(3\.[0-9]+(\.[0-9]+)?)-slim(-[a-z0-9]+)?$ ]]; then
  echo "Unsupported Python image tag: $image" >&2
  exit 1
fi
version="${BASH_REMATCH[1]}"
# Python feature releases must be approved explicitly after compatibility review.
if [[ "$version" != 3.13 && "$version" != 3.13.* ]]; then
  echo "Unapproved Python series: $version; review Django and native dependencies before changing this guard" >&2
  exit 1
fi
printf '%s\n' "$version"
