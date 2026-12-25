#!/bin/sh
# Download the pinned python-chess wheel to $1 and check it.
set -eu
curl -fsSL -o "$1" https://files.pythonhosted.org/packages/bf/9f/21f94e62f427b3861cff277841239756a067fe6e6877abf7b3a17b9a1146/chess-2.0.0-py3-none-any.whl
echo "9380ec671a1a3234cbbded1605381f5e7ff3a975fdf276b28bff1faa73c65033  $1" | sha256sum -c >/dev/null
