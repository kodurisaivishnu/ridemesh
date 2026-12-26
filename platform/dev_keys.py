"""Generate local secrets once, preserving existing .env settings."""

import base64
import secrets
from pathlib import Path

from cryptography.hazmat.primitives import serialization as pem
from cryptography.hazmat.primitives.asymmetric import rsa

env = Path(".env")
names = {line.partition("=")[0] for line in env.read_text().splitlines()}
keys = {"JWT_PRIVATE", "JWT_PUBLIC"}
values: dict[str, str] = {}
if names & keys and not keys <= names:
    raise SystemExit("Incomplete JWT key pair in .env")
if not keys & names:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(pem.Encoding.PEM, pem.PrivateFormat.PKCS8, pem.NoEncryption())
    public = key.public_key().public_bytes(pem.Encoding.PEM, pem.PublicFormat.SubjectPublicKeyInfo)
    values.update(
        JWT_PRIVATE=base64.b64encode(private).decode(), JWT_PUBLIC=base64.b64encode(public).decode()
    )
for name in ("IDENTITY_SECRET", "TRIPS_SECRET"):
    if name not in names:
        values[name] = secrets.token_urlsafe(48)
if values:
    env.chmod(0o600)
    with env.open("a") as output:
        output.write("\n")
        for name, value in values.items():
            print(f"{name}={value}", file=output)
