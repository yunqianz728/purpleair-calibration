"""Download the two model files from release v3.0.0 into models/ and check them."""

import hashlib
import sys
import urllib.request
from pathlib import Path


RELEASE = "https://github.com/yunqianz728/purpleair-calibration/releases/download/v3.0.0/"
MODELS = {
    "model_with_era5.ubj": "e6f64ae0ebf2548b41ee983bcb279180d6695a65f41bc4358aa9f5d82859e483",
    "model_without_era5.ubj": "57efb44fd740696a6eef5096575809e0345f8a57ec347148c633b037bc0d78df",
}
MODEL_DIR = Path(__file__).resolve().parent / "models"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    for name, expected in MODELS.items():
        path = MODEL_DIR / name
        if path.exists() and sha256(path) == expected:
            print(f"{name}: present")
            continue
        print(f"{name}: downloading (about 2 GB)", flush=True)
        urllib.request.urlretrieve(RELEASE + name, path)
        if sha256(path) != expected:
            path.unlink()
            sys.exit(f"{name}: checksum does not match; the file was deleted")
        print(f"{name}: done")


if __name__ == "__main__":
    main()
