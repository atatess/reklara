"""Content-addressed score arrays, committed atomically after scoring succeeds."""
import hashlib
import json
import os
from pathlib import Path
import tempfile

import numpy as np


def file_digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def cached_scores(directory, name, examples, settings, render, compute):
    digest = hashlib.sha256()

    def add(value):
        digest.update(json.dumps(value, sort_keys=True, ensure_ascii=False).encode())
        digest.update(b"\n")

    add(settings)
    image_digests = {}
    for row in examples:
        image = row.get("image")
        if image and image not in image_digests:
            image_digests[image] = file_digest(image)
        add([row["id"], render(row), image_digests.get(image)])
    path = Path(directory) / f"{name}-{digest.hexdigest()}.npz"
    if path.exists():
        with np.load(path, allow_pickle=False) as arrays:
            return arrays["margin"], {int(k[1:]): arrays[k] for k in arrays.files if k.startswith("L")}
    margin, features = compute()
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        with temp.open("wb") as stream:
            np.savez(stream, margin=margin, **{f"L{k}": v for k, v in features.items()})
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return margin, features
