#!/bin/sh
set -eu
cd "$(dirname "$0")"
url="http://127.0.0.1:7388/"
if curl -fsS "${url}api/state" 2>/dev/null | grep -q '"conversations"'; then
  open "$url"
  exit
fi
if [ ! -f web/dist/index.html ] || [ ! -x .venv/bin/python ] || [ ! -f .model/model.safetensors ]; then
  ./setup.sh
fi
( for i in $(seq 1 30); do
    if curl -fsS "${url}api/state" 2>/dev/null | grep -q '"conversations"'; then open "$url"; exit; fi
    sleep 1
  done ) &
exec .venv/bin/python server.py
