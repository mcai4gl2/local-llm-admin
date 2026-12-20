#!/usr/bin/env bash
# One SSH session per action. All trial assets are isolated from the managed OCR tree.
set -euo pipefail
cd "$(dirname "$0")/.."
. ops/deploy-env.sh
require_deploy_env MAC_HOST
root=/Volumes/Models/ocria-trial-20261220
remote=(ssh -o BatchMode=yes -o ConnectTimeout=10 "$MAC_HOST")
action=${1:-preview}
label=${2:-}
case "$action" in
  preview) echo "Isolated Mac trial. Actions: install, stage, check, smoke, cold, paired, load, collect, stop." ;;
  install)
    tar -C experiments/ocr -cf - nano-macos.txt nano-macos.sha256 |
      "${remote[@]}" "set -eu; umask 077; mkdir '$root'; cd '$root'; tar -xf -; export PATH=/opt/homebrew/bin:\$PATH HOME=\$PWD/cache UV_LINK_MODE=copy; mkdir cache; uv venv --python 3.12 .venv; uv pip sync nano-macos.txt; .venv/bin/python -c 'from liteparse import models; models.pull(\"ocria-nano@1.5.2\")'; shasum -a 256 -c nano-macos.sha256"
    ;;
  stage)
    bundle=$(mktemp -d)
    trap 'find "$bundle" -depth -delete' EXIT
    mkdir "$bundle/local_llm_admin"
    cp src/local_llm_admin/{__init__,config,ocr,ocr_benchmark,ocr_trial,ocr_trial_gateway,ocr_qualification}.py "$bundle/local_llm_admin/"
    cp experiments/ocr/{trial.py,monitor.py,references.json,nano-macos.sha256,nano-macos.txt} "$bundle/"
    mkdir "$bundle/corpus" "$bundle/extra"
    cp .private/ocr-corpus/{english,simplified,traditional,numeric,rotated,columns,table,formula,blank}.png .private/ocr-corpus/{manifest.json,scanned-pdf.pdf} "$bundle/corpus/"
    cp .private/nano/extra/{noisy.jpg,bilingual.png,searchable.pdf,manifest.json,references.json} "$bundle/extra/"
    tar -C "$bundle" -cf - . | "${remote[@]}" "set -eu; umask 077; cd '$root'; test ! -e running; tar -xf -; chmod 700 .; shasum -a 256 -c nano-macos.sha256"
    ;;
  check)
    "${remote[@]}" "set -eu; cd '$root'; export HOME=\$PWD/cache XDG_CACHE_HOME=\$PWD/cache; .venv/bin/python -c 'from trial import inputs,dimensions; from monitor import Monitor; import os; refs,docs=inputs(); print(len(refs),[dimensions(*d) for d in docs.values()]); os.environ[\"METAL_LIMIT_BYTES\"]=\"0\"; row=Monitor().sample();print(row[\"pressure\"],len(row[\"processes\"]))'; test -x /usr/bin/sandbox-exec; test ! -e running"
    ;;
  stop) "${remote[@]}" "cd '$root' && touch STOP" ;;
  smoke|paired|cold|load|collect)
    [[ $label =~ ^[a-z][a-z0-9_-]{0,60}$ ]] || { echo 'Supply a new private run label.' >&2; exit 2; }
    if [[ $action == collect ]]; then
      dest=".private/nano/$label"
      mkdir -m 700 "$dest"
      "${remote[@]}" "cd '$root' && test ! -e running && tar -cf - '$label'" | tar -C "$dest" --strip-components=1 -xf -
      exit
    fi
    : "${TRIAL_GATEWAY_CLIENT:?Set TRIAL_GATEWAY_CLIENT to private sidecar client JSON}"
    "${remote[@]}" "set -eu; umask 077; cd '$root'; test ! -e STOP; test ! -e '$label'; mkdir running; trap 'rmdir running' EXIT
      export TRIAL_ENV=\$HOME/.config/local-llm-admin/env
      export METAL_LIMIT_BYTES=\$(/usr/bin/swift -e 'import Metal;print(MTLCreateSystemDefaultDevice()!.recommendedMaxWorkingSetSize)')
      export HOME=\$PWD/cache XDG_CACHE_HOME=\$PWD/cache LITELLM_LOCAL_MODEL_COST_MAP=True LITELLM_TELEMETRY=False OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
      .venv/bin/python trial.py '$action' '$label'" < "$TRIAL_GATEWAY_CLIENT"
    ;;
  *) echo 'Unknown trial action' >&2; exit 2 ;;
esac
