#!/usr/bin/env bash
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
fetch() {
  curl -fsSL --retry 3 "https://github.com/$1" -o "$work/download"
  echo "$2  $work/download" | sha256sum --check
}
case $1 in
  secrets)
    fetch gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz 551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
    tar -C "$work" -xzf "$work/download" gitleaks
    if [[ ${BASE:-} =~ ^[0-9a-f]{40}$ && $BASE != 0000000000000000000000000000000000000000 ]]; then
      "$work/gitleaks" git --redact --log-opts="$BASE..HEAD"
    else
      "$work/gitleaks" dir --redact .
    fi ;;
  workflows)
    fetch rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz 8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8
    tar -C "$work" -xzf "$work/download" actionlint
    "$work/actionlint" ;;
  docker)
    fetch hadolint/hadolint/releases/download/v2.17.0/hadolint-linux-x86_64 f6b18723466c74b16396a3d9a7018a7822592978a7246ddb6f4e2de1357706b3
    chmod +x "$work/download"
    "$work/download" Dockerfile ;;
  *) exit 2 ;;
esac
