"""The model behind similarity search over threat intelligence.

IBM Granite Embedding Small English R2: Apache-2.0, 47 million parameters, 384
dimensions. The image carries it, so nothing is fetched when the service runs
and an air-gapped deployment has the same search as any other.

The files come from a community conversion to ONNX, pinned here by commit and
digest. On 2026-12-25 every one of the 47,662,464 weights in that conversion was
compared with ``model.safetensors`` in IBM's own repository (revision
``2ab6fa8e``) and is identical, and both tokenizers gave the same ids for 1,870
texts. Changing a digest below means doing that again.

Run as a module to fetch the files, which is what the Dockerfile does:

    python -m app.storage.embedding /opt/models/granite-embedding-small-english-r2
"""

from __future__ import annotations

import hashlib
import os
import sys
import threading
import urllib.request
from pathlib import Path
from typing import Any, Final

MODEL: Final = "ibm-granite/granite-embedding-small-english-r2"

#: Where the image puts it. Set the variable to use a copy elsewhere.
DEFAULT_PATH: Final = "/opt/models/granite-embedding-small-english-r2"
PATH_VARIABLE: Final = "PRAHARI_EMBEDDING_MODEL_PATH"

#: Texts per inference. The library's default of 256 took 3 GB for the CISA list;
#: this takes about 430 MB and no longer.
BATCH_SIZE: Final = 16

_REPOSITORY: Final = "onnx-community/granite-embedding-small-english-r2-ONNX"
_REVISION: Final = "1dc7835ba0cb9c76a3618d0bf0c427c97671b3c8"
FILES: Final[dict[str, str]] = {
    "config.json": "1a1710c20911da8c96179716bf44058e54cca6fa7952cce77be83ef05edae3ee",
    "onnx/model.onnx": "cddb145cd1147ec24a3908b2ca2602b98b20a3d198365cff270b7cb26c98179e",
    "onnx/model.onnx_data": "86a3a705d4598615894d89540ea71a3d9bbdb17a315e79edcd5dfc737222834b",
    "special_tokens_map.json": "ea97ecdbcc73713039d8d64dbb05e3689495c96657fbd9a18f5bed381be81049",
    "tokenizer.json": "feeb83348dcb033bc6b9d2e1f7906ca9eb2d122845000c9416d894d7c2927149",
    "tokenizer_config.json": "ce06781b38bb393db68c9e0709bddd31ef5d88f2c6fbb3fd9f369778fb85e451",
}

_model: Any = None
_lock = threading.Lock()


class ModelUnavailable(RuntimeError):
    """The model is not on disk. Said plainly, never papered over with zeros."""


def model_path() -> Path:
    return Path(os.environ.get(PATH_VARIABLE) or DEFAULT_PATH)


def load() -> Any:
    """The model, read from disk once. Blocking: call it in a thread."""
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                path = model_path()
                missing = [name for name in FILES if not (path / name).is_file()]
                if missing:
                    raise ModelUnavailable(
                        f"{MODEL} is not at {path} (missing {', '.join(missing)}). The image carries it; "
                        f"outside the image run `python -m app.storage.embedding <directory>` and set {PATH_VARIABLE}."
                    )
                from fastembed import TextEmbedding  # noqa: PLC0415 - heavy, and only needed here

                # With a path given, fastembed reads it and contacts nobody.
                _model = TextEmbedding(model_name=MODEL, specific_model_path=str(path))
    return _model


def fetch(destination: Path) -> None:
    """Download the pinned files, refusing any whose digest does not match."""
    for name, expected in FILES.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{_REPOSITORY}/resolve/{_REVISION}/{name}"
        digest = hashlib.sha256()
        partial = target.with_suffix(target.suffix + ".part")
        with urllib.request.urlopen(url, timeout=120) as response, partial.open("wb") as out:  # noqa: S310 - constant https URL
            while chunk := response.read(1 << 20):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != expected:
            partial.unlink()
            raise SystemExit(f"{name}: expected sha256 {expected}, got {digest.hexdigest()}")
        partial.rename(target)
        print(f"ok {name}")


if __name__ == "__main__":
    fetch(Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PATH))
