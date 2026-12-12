#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
HF_HUB_DISABLE_IMPLICIT_TOKEN=1 .venv/bin/hf download mlx-community/Qwen3-4B-Instruct-2507-4bit --revision 50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b --local-dir .model
echo '2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f  .model/model.safetensors' | shasum -a 256 -c -
./setup-embeddings.sh
if [ -x /usr/local/bin/node ]; then export PATH="/usr/local/bin:$PATH"; fi
(cd web && npm ci && npm run build)
