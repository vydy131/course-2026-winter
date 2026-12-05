import argparse
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path, nargs="?", default=Path("keys/ed25519-private.pem"))
    args = parser.parse_args()
    if args.path.exists():
        raise SystemExit(f"Refusing to overwrite {args.path}")
    args.path.parent.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    args.path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    args.path.chmod(0o600)
    print(args.path)


if __name__ == "__main__":
    main()
