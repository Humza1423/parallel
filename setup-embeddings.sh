#!/bin/sh
# Optional, separate from inference. Downloads only the pinned MIT checkpoint files.
set -eu
cd "$(dirname "$0")"
rev=614241f622f53c4eeff9890bdc4f31cfecc418b3
base="https://huggingface.co/intfloat/multilingual-e5-small/resolve/$rev"
mkdir -p .model-e5
tmp=$(mktemp -d .model-e5/fetch.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
fetch_file() {
  source_path=$1
  name=$2
  digest=$3
  if [ -f ".model-e5/$name" ] && printf '%s  %s\n' "$digest" ".model-e5/$name" | shasum -a 256 -c -; then return; fi
  curl -q --fail --location --silent --show-error --proto '=https' --proto-redir '=https' \
    --connect-timeout 15 --max-time 360 --retry 2 "$base/$source_path" -o "$tmp/$name"
  printf '%s  %s\n' "$digest" "$tmp/$name" | shasum -a 256 -c -
  mv "$tmp/$name" ".model-e5/$name"
}
fetch_file tokenizer.json tokenizer.json 0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39
fetch_file onnx/model_qint8_avx512_vnni.onnx model.onnx dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88
