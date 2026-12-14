#!/usr/bin/env python3
"""Hands a secret to the tablet without writing it in clear anywhere on the way.

The tablet makes a one-time key and shows its public half. The sender seals the secret with it.
Only the tablet can open the result, so the sealed message can travel through a chat, a log or a
terminal. The key is deleted as soon as it has been used.

  tablet   sudo python3 handoff.py key                               prints the public key
  sender   python3 handoff.py seal PUBLIC_KEY_FILE ENV_VAR [TEXT]    prints the sealed message
  tablet   sudo python3 handoff.py open DESTINATION < message        writes DESTINATION (0600)

TEXT is what gets written, with {} standing for the secret (default: the secret alone). For the
Cloudflare token certbot reads:  seal key.pub CLOUDFLARE_API_TOKEN 'dns_cloudflare_api_token = {}'

Needs python3-cryptography (already a dependency of the server).
"""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

KEY = Path(os.environ.get("SAVEPOINTS_HANDOFF_KEY", "/etc/savepoints/handoff.key"))
OAEP = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def write_private(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(data)


def cmd_key() -> int:
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    write_private(KEY, key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    sys.stdout.write(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode())
    return 0


def cmd_seal(public_key_file: str, env_var: str, text: str = "{}") -> int:
    secret = os.environ.get(env_var)
    if not secret:
        print(f"{env_var} is empty", file=sys.stderr)
        return 1
    public = serialization.load_pem_public_key(Path(public_key_file).read_bytes())
    sealed = public.encrypt((text.replace("{}", secret) + "\n").encode(), OAEP)
    print(base64.b64encode(sealed).decode())
    return 0


def cmd_open(destination: str) -> int:
    if not KEY.exists():
        print(f"no key: run 'key' first ({KEY})", file=sys.stderr)
        return 1
    private = serialization.load_pem_private_key(KEY.read_bytes(), password=None)
    clear = private.decrypt(base64.b64decode("".join(sys.stdin.read().split())), OAEP)
    write_private(Path(destination), clear)
    KEY.unlink()
    print(f"{destination}: written ({len(clear)} bytes), key deleted")
    return 0


def main(argv: list[str]) -> int:
    commands = {"key": (cmd_key, 0, 0), "seal": (cmd_seal, 2, 3), "open": (cmd_open, 1, 1)}
    if not argv or argv[0] not in commands or not commands[argv[0]][1] <= len(argv) - 1 <= commands[argv[0]][2]:
        print(__doc__, file=sys.stderr)
        return 2
    return commands[argv[0]][0](*argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
