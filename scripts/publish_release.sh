#!/usr/bin/env bash
# Publish a tagged version from your own GitHub account.
# Run it after the tag's image and installer workflows have passed:
#   scripts/publish_release.sh 0.4.0
set -euo pipefail

version="${1:?Usage: scripts/publish_release.sh VERSION}"
version="${version#v}"
tag="v$version"
repo="DeepDaddyTTV/weebarr"
owner="${repo%%/*}"
image="ghcr.io/deepdaddyttv/weebarr"

fail() {
  echo "$1" >&2
  exit 1
}

login="$(gh api user --jq .login)"
[ "$login" = "$owner" ] || fail "Signed in as $login. Switch to $owner first."

sha="$(gh api "repos/$repo/commits/$tag" --jq .sha)"

if gh release view "$tag" --repo "$repo" >/dev/null 2>&1; then
  fail "A release for $tag already exists."
fi

passed_run() {
  gh run list --repo "$repo" --workflow "$1" --branch "$tag" --commit "$sha" \
    --status success --limit 1 --json databaseId --jq '.[0].databaseId // empty'
}

[ -n "$(passed_run cd.yml)" ] || fail "The images for $tag have not been published."
run_id="$(passed_run native-release.yml)"
[ -n "$run_id" ] || fail "The installers for $tag have not been built."

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

gh api "repos/$repo/contents/CHANGELOG.md?ref=$tag" \
  -H "Accept: application/vnd.github.raw" >"$work/CHANGELOG.md"
awk -v heading="## [$version]" '
  index($0, heading) == 1 { found = 1; next }
  /^## \[/ { found = 0 }
  found
' "$work/CHANGELOG.md" >"$work/notes.md"
grep -q '[^[:space:]]' "$work/notes.md" || fail "CHANGELOG.md has no $version section."
cat >>"$work/notes.md" <<NOTES
## Docker images

- \`$image:$version\`
- \`deepdaddyttv/weebarr:$version\`
NOTES

gh run download "$run_id" --repo "$repo" --pattern "native-*" --dir "$work/artifacts"
mkdir "$work/files"
find "$work/artifacts" -type f -exec mv {} "$work/files/" \;
for suffix in Windows-x64-Setup.exe macOS.dmg Linux-amd64.deb Linux-x86_64.rpm \
  Linux-amd64.tar.gz; do
  [ -s "$work/files/Weebarr-$version-$suffix" ] ||
    fail "Missing installer: Weebarr-$version-$suffix"
done

# Upload to a draft first, so nobody sees a release without its installers.
gh release create "$tag" "$work"/files/* --repo "$repo" --verify-tag --draft \
  --title "Release $version" --notes-file "$work/notes.md"
gh release edit "$tag" --repo "$repo" --draft=false --latest

gh release view "$tag" --repo "$repo" --json url,author,assets \
  --jq '.url, "Author: " + .author.login, (.assets[] | .name)'
