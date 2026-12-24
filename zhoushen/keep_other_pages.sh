#!/usr/bin/env bash
# GitHub Pages 每次发布都会替换整个网站。这里保存 nyc-show-deals 最近一次发布的
# 网页原件（不重新生成，也不改动），好让周深看板发布时原样带上它们。
set -euo pipefail
cd "$(dirname "$0")"
REPO="${GITHUB_REPOSITORY:-c4chaos-X/adhd-playground}"
DIR=other-pages

latest=$(gh api "repos/$REPO/actions/workflows/nyc-show-deals.yml/runs?status=success&branch=main&per_page=1" \
  --jq '.workflow_runs[0] | "\(.id) \(.run_attempt)"')
[[ "$latest" =~ ^[0-9]+\ [0-9]+$ ]] || { echo "没有查到 nyc-show-deals 的发布记录"; exit 1; }
if [ "$latest" = "$(cat $DIR/run.txt 2>/dev/null)" ]; then
  echo "其他网页没有变化"; exit 0
fi

tmp=$(mktemp -d)
mkdir "$tmp/site"
if gh run download "${latest% *}" -R "$REPO" -n github-pages -D "$tmp/dl"; then
  tar -xf "$tmp/dl/artifact.tar" -C "$tmp/site"
else
  # 发布包只保留 1 天；过期了就从正在运行的网站上取同样的文件
  echo "发布包已过期，改从网站读取"
  base="https://${REPO%%/*}.github.io/${REPO#*/}"
  (cd "$DIR/site" && find . -type f) | while read -r f; do
    mkdir -p "$tmp/site/$(dirname "$f")"
    curl -fsS --retry 3 "$base/${f#./}" -o "$tmp/site/$f"
  done
fi
test -s "$tmp/site/index.html"
test -s "$tmp/site/nyc-show-deals/index.html"
mkdir -p "$DIR"
if [ -d "$DIR/site" ]; then mv "$DIR/site" "$tmp/old"; fi
cp -R "$tmp/site" "$DIR/site"
echo "$latest" > "$DIR/run.txt"
echo "已更新其他网页：$latest"
