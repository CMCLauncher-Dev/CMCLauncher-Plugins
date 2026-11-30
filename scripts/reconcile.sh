#!/usr/bin/env bash
set -euo pipefail

case "$REGISTRY_MODE" in auto|direct|pr) ;; *) echo "Invalid REGISTRY_MODE"; exit 1 ;; esac
git check-ref-format "refs/tags/$TAG"
git check-ref-format "refs/heads/$DEFAULT_BRANCH"
if [[ "$REGISTRY_MODE" == auto ]]; then
    encoded=$(python -c 'from urllib.parse import quote; import sys; print(quote(sys.argv[1], safe=""))' "$DEFAULT_BRANCH")
    protected=$(gh api "repos/$GITHUB_REPOSITORY/branches/$encoded" --jq .protected) || protected=true
    [[ "$protected" != false ]] && REGISTRY_MODE=pr
fi
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'

work=$(mktemp -d)
active_worktree=
cleanup() {
    if [[ -n "$active_worktree" ]]; then
        git worktree remove --force "$active_worktree"
    fi
    rmdir "$work"
}
trap cleanup EXIT

apply_tag() {
    local tag=$1 repair=$2
    git check-ref-format "refs/tags/$tag"
    git fetch --no-tags origin "refs/tags/$tag"
    git worktree add --detach "$work/tag" FETCH_HEAD
    active_worktree="$work/tag"
    local options=()
    [[ "$repair" == true ]] && options+=(--repair)
    python scripts/release.py reconcile --tag "$tag" --source "$active_worktree" "${options[@]}"
    git worktree remove --force "$active_worktree"
    active_worktree=
}

fetch_base() {
    git fetch --no-tags origin "refs/heads/$DEFAULT_BRANCH"
    base=$(git rev-parse FETCH_HEAD)
}

stage_tag() {
    local tag=$1 repair=$2
    apply_tag "$tag" "$repair"
    git add -- registry
    if ! git diff --cached --quiet; then
        git commit -m "Registry: record $tag" -m "Plugin-Release: $tag $repair"
    fi
}

repair=false
[[ "${REPAIR:-false}" == true ]] && repair=true
branch=registry/pending
for attempt in 1 2 3 4; do
    fetch_base
    git switch --detach "$base"

    # A non-fast-forward rejection means the contender must be replayed on
    # the new default branch. Protection falls back to a cumulative PR.
    if [[ "$REGISTRY_MODE" != pr ]]; then
        stage_tag "$TAG" "$repair"
        if [[ $(git rev-parse HEAD) == "$base" ]]; then
            python scripts/release.py audit --tag "$TAG"
            exit 0
        fi
        if git push origin "HEAD:refs/heads/$DEFAULT_BRANCH"; then
            fetch_base
            git switch --detach "$base"
            python scripts/release.py audit --tag "$TAG"
            exit 0
        fi
        previous_base=$base
        fetch_base
        if [[ "$base" != "$previous_base" || "$REGISTRY_MODE" == direct ]]; then
            sleep "$attempt"
            continue
        fi
        git switch --detach "$base"
    fi

    expected=$(git ls-remote origin "refs/heads/$branch" | cut -f1)
    if [[ -n "$expected" ]]; then
        git fetch --no-tags origin "refs/heads/$branch"
        [[ $(git rev-parse FETCH_HEAD) == "$expected" ]] || continue
        pending=$(git log --reverse --format='%(trailers:key=Plugin-Release,valueonly)' "$expected" --not "$base")
        while read -r pending_tag pending_repair; do
            [[ -n "$pending_tag" && "$pending_tag" != "$TAG" ]] || continue
            stage_tag "$pending_tag" "$pending_repair"
        done <<< "$pending"
    fi
    stage_tag "$TAG" "$repair"
    if [[ $(git rev-parse HEAD) == "$base" ]]; then
        echo "Registry already includes $TAG"
        exit 0
    fi

    previous_base=$base
    fetch_base
    if [[ "$base" != "$previous_base" ]]; then
        sleep "$attempt"
        continue
    fi
    if git push --force-with-lease="refs/heads/$branch:$expected" origin "HEAD:refs/heads/$branch"; then
        pr=$(gh pr list --base "$DEFAULT_BRANCH" --head "$branch" --json url --jq '.[0].url // ""')
        if [[ -z "$pr" ]]; then
            if ! pr=$(gh pr create --base "$DEFAULT_BRANCH" --head "$branch" \
                --title "Registry: index verified plugin releases" \
                --body "All proposed assets were downloaded and checked against their published releases."); then
                # Another reconciler can open the shared PR between list and create.
                pr=$(gh pr list --base "$DEFAULT_BRANCH" --head "$branch" --json url --jq '.[0].url // ""')
                [[ -n "$pr" ]] || exit 1
            fi
        fi
        gh pr merge --auto --squash "$pr" || echo "::notice::Registry PR awaits merge requirements: $pr"
        echo "Registry PR: $pr"
        exit 0
    fi
    sleep "$attempt"
done
echo "Could not update Registry after four attempts. Re-run reconciliation for $TAG." >&2
exit 1
