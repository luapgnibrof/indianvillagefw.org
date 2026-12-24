#!/usr/bin/env bash
# Download only for batches with new, sufficiently detailed stories.
set -euo pipefail
mkdir -p "$NEWS_MODEL_DIR"
cd "$NEWS_MODEL_DIR"

download() {
  local filename=$1 digest=$2 url=$3
  curl --proto '=https' --proto-redir '=https' --fail --silent --show-error --location \
       --retry 2 --max-time 360 "$url" -o "$filename.part"
  echo "$digest  $filename.part" | sha256sum --check -
  mv "$filename.part" "$filename"
}

download runtime.tar.gz 08e18ed1329cfde9c86605ca414719e9de5079872a85f7dcfbd0e56ab769385d \
  https://github.com/ggml-org/llama.cpp/releases/download/b13706/llama-b13706-bin-ubuntu-x64.tar.gz
tar -xzf runtime.tar.gz --strip-components=1
download model.gguf 3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597 \
  https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf
