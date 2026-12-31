#!/usr/bin/env bash
# Publish only validated assets from this run. Keep the checkout and its index intact.
set -euo pipefail

base=${1:?Expected generation commit}
source_dir=${2:?Expected artifact directory}
files=(analytics.svg repositories.svg snake.svg)
[[ $base =~ ^[0-9a-f]{40}$ ]]
git cat-file -e "$base^{commit}"
python3 -I "$(dirname "$0")/svg_assets.py" "$source_dir"

# Build the candidate tree in a private index from the exact tip we fetch.
export GIT_INDEX_FILE="$source_dir/publish.index"
[[ ! -e $GIT_INDEX_FILE && ! -L $GIT_INDEX_FILE ]]
export GIT_AUTHOR_NAME='github-actions[bot]'
export GIT_AUTHOR_EMAIL='41898282+github-actions[bot]@users.noreply.github.com'
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME"
export GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"

previous_tip=
for attempt in 1 2 3; do
    echo "Checking main for publication (attempt $attempt/3)."
    git fetch --no-tags origin refs/heads/main
    tip=$(git rev-parse FETCH_HEAD)
    if [[ $tip == "$previous_tip" ]]; then
        echo "::error::Push failed without a change to main. Check write permissions and branch rules."
        exit 1
    fi
    if ! git merge-base --is-ancestor "$base" "$tip"; then
        echo "::error::Generation commit is no longer on main."
        exit 1
    fi
    changed=$(git diff --name-only "$base" "$tip" -- assets/ scripts/ .github/workflows/profile-analytics.yml .gitattributes)
    if [[ -n $changed ]]; then
        echo "::warning::Profile inputs or assets changed on main. Skipping stale output."
        exit 0
    fi

    git read-tree "$tip"
    for file in "${files[@]}"; do
        path="$source_dir/$file"
        [[ -f $path && ! -L $path && -s $path ]]
        blob=$(git hash-object -w --no-filters -- "$path")
        git update-index --add --cacheinfo "100644,$blob,assets/$file"
    done
    git diff --cached --check "$tip"
    if git diff --cached --quiet "$tip"; then
        echo "No changes detected."
        exit 0
    fi

    tree=$(git write-tree)
    commit=$(git commit-tree "$tree" -p "$tip" -m 'chore(profile): refresh Obsidian assets')
    if git push origin "$commit:refs/heads/main"; then
        exit 0
    fi
    # A non-fast-forward rejection may be a race. Recheck ancestry and paths.
    previous_tip=$tip
done

echo "::error::Could not publish after three attempts."
exit 1
