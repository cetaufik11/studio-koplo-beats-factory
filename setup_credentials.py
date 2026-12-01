"""Restores YouTube OAuth credentials securely from GitHub Secrets on CI runners."""
import base64
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _restore_b64(env_name: str, out_name: str):
    val = os.environ.get(env_name, "").strip()
    if not val:
        return False
    raw = base64.b64decode(val)
    (ROOT / out_name).write_bytes(raw)
    print(f"  🔐 Restored {out_name} from secret {env_name} ({len(raw)} bytes)", flush=True)
    return True


def main():
    t_ok = _restore_b64("TOKEN_BASE64", "token.json")
    c_ok = _restore_b64("CLIENT_SECRET_BASE64", "client_secret.json")
    print(f"Credentials setup: token={t_ok}, client_secret={c_ok}", flush=True)


if __name__ == "__main__":
    main()
