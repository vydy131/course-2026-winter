import os
import tempfile
import uuid
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-with-at-least-32-characters")
key_directory = Path(tempfile.mkdtemp(prefix="transparent-vote-test-"))
key_path = key_directory / "signing.pem"
key_path.write_bytes(
    Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
)
os.environ["SIGNING_PRIVATE_KEY_PATH"] = str(key_path)
os.environ["SIGNING_KEY_ID"] = f"test-{uuid.uuid4()}"
