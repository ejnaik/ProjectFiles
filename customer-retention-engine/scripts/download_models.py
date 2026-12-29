"""Download the exact text-encoder and optional GGUF used for the experiment.
Model weights remain local and are NOT redistributed with the app.
"""
import argparse,hashlib,tempfile
from pathlib import Path
import requests
FILES=[
 ("e5/model_quantized.onnx","https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/onnx/model_quantized.onnx","f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193"),
 ("e5/tokenizer.json","https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/tokenizer.json","0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"),
 ("qwen.gguf","https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf","74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db")
]
def main(dest):
    for name,url,digest in FILES:
        p=Path(dest)/name;p.parent.mkdir(parents=True,exist_ok=True)
        if not p.exists():
            # A stopped download must not masquerade as an existing model.
            with tempfile.NamedTemporaryFile(dir=p.parent,suffix=".part",delete=False) as f:part=Path(f.name)
            try:
                with requests.get(url,stream=True,timeout=180) as r:
                    r.raise_for_status()
                    with part.open("wb") as f:
                        for block in r.iter_content(1024*1024):f.write(block)
                with part.open("rb") as f:h=hashlib.file_digest(f,"sha256").hexdigest()
                if h!=digest:raise ValueError(f"Downloaded model failed checksum verification: {p}")
                part.replace(p)
            finally:part.unlink(missing_ok=True)
        with p.open("rb") as f:h=hashlib.file_digest(f,"sha256").hexdigest()
        if h!=digest:raise ValueError(f"Checksum mismatch: {p}")
        print(f"Verified {p}")
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--dest",default="models");main(ap.parse_args().dest)
