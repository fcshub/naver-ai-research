"""Copy the Streamlit Cloud 'Secrets' text (TOML) built from .env to the clipboard.

Nothing is printed or written to disk. Run via cloud_secrets_to_clipboard.bat,
then paste (Ctrl+V) into Streamlit Cloud > Advanced settings > Secrets.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

REQUIRED = ["NAVER_API_KEY_ID", "NAVER_API_KEY", "GEMINI_API_KEY", "APP_PASSWORD"]
OPTIONAL = ["GEMINI_MODEL", "GEMINI_FREE_MODELS", "NAVER_API_BASE"]


def main() -> int:
    env_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name(".env")
    env = {k: (v or "").strip() for k, v in dotenv_values(env_path).items()}
    missing = [k for k in REQUIRED if not env.get(k) or env[k].startswith("YOUR_")]
    if missing:
        print("다음 값이 .env에 없습니다: " + ", ".join(missing))
        if "APP_PASSWORD" in missing:
            print("클라우드는 인터넷에 공개되므로 .env에 APP_PASSWORD=비밀번호 를 먼저 추가하세요.")
        return 1
    # JSON string escaping is valid TOML basic-string escaping.
    lines = [f"{k} = {json.dumps(env[k], ensure_ascii=False)}" for k in REQUIRED + OPTIONAL if env.get(k)]
    payload = base64.b64encode("\n".join(lines).encode("utf-8")).decode("ascii")
    subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "$b=[Console]::In.ReadToEnd(); Set-Clipboard -Value ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($b.Trim())))"],
        input=payload, text=True, check=True,
    )
    print(f"Secrets {len(lines)}줄을 클립보드에 복사했습니다. Streamlit Cloud의 Secrets 칸에 Ctrl+V로 붙여넣으세요.")
    print("붙여넣은 뒤에는 다른 텍스트를 한 번 복사해서 클립보드를 비워 두세요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
