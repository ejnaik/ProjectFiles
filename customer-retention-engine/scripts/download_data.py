"""Download the official, non-commercial Olist dataset; verify SHA-256 first."""
from pathlib import Path
import argparse,hashlib,tempfile,zipfile
import requests
URL="https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce?datasetVersionNumber=2"
SHA="967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784"
def main(dest):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    z=dest/"olist.zip"
    if not z.exists():
        # Do not leave an incomplete archive at the final path after a network
        # failure. Promote a temporary file only after its checksum passes.
        with tempfile.NamedTemporaryFile(dir=dest,suffix=".part",delete=False) as f:part=Path(f.name)
        try:
            with requests.get(URL,stream=True,timeout=90) as r:
                r.raise_for_status()
                with part.open("wb") as f:
                    for block in r.iter_content(1024*1024):f.write(block)
            with part.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
            if digest!=SHA:raise ValueError("Downloaded Olist archive failed checksum verification.")
            part.replace(z)
        finally:part.unlink(missing_ok=True)
    with z.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
    if digest!=SHA:raise ValueError("Olist archive differs from the pinned version. Obtain version 2 from Kaggle; do not silently use another dataset.")
    with zipfile.ZipFile(z) as a:
        # Extract only flat CSV names, avoiding arbitrary archive paths.
        for name in a.namelist():
            if Path(name).name==name and name.endswith(".csv"):
                (dest/name).write_bytes(a.read(name))
    print("Verified Olist v2 dataset:",dest)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--dest",default="data/raw");main(p.parse_args().dest)
