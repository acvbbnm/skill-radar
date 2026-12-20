"""실행 전 점검: python doctor.py

키 값은 절대 출력하지 않고, 형식(접두사, 예시 문구 여부)과 실제 인증 성공 여부만 알려 줍니다.
agent.py 도 시작할 때 이 점검을 조용히 돌려, 문제가 있으면 LLM 을 부르기 전에 이유와 해결법을 보여 줍니다.
"""
from __future__ import annotations

import importlib
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
PLACEHOLDERS = ("...", "여기에", "your", "xxx", "<", "실제 키")

# 키 이름 → (기대 접두사, 발급 위치)
KEYS = {
    "ANTHROPIC_API_KEY": ("sk-ant-", "https://console.anthropic.com/settings/keys"),
    "OPENAI_API_KEY": ("sk-", "https://platform.openai.com/api-keys"),
    "GOOGLE_API_KEY": ("AI", "https://aistudio.google.com/app/apikey"),
    "LANGSMITH_API_KEY": ("lsv2_", "https://smith.langchain.com → 왼쪽 아래 톱니(Settings) → API Keys → Create API Key"),
}


def load_dotenv(path: pathlib.Path = ROOT / ".env") -> None:
    """의존성 없이 .env 를 읽습니다. 이미 설정된 환경변수는 덮어쓰지 않습니다."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _windows_user_env(name: str) -> str | None:
    """Windows 에서 [Environment]::SetEnvironmentVariable(...,'User') 로 넣은 값은
    이미 열려 있던 터미널에 안 보입니다. 레지스트리에서 직접 읽어 옵니다."""
    if os.name != "nt":
        return None
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def get_key(name: str) -> str | None:
    v = os.getenv(name) or _windows_user_env(name)
    if v and not os.getenv(name):
        os.environ[name] = v  # 이후 라이브러리가 읽을 수 있게
    return v


def check_key(name: str) -> tuple[str, str]:
    """('ok'|'missing'|'placeholder'|'format', 설명)"""
    prefix, where = KEYS[name]
    v = get_key(name)
    if not v:
        return "missing", f"{name} 없음. 발급: {where}"
    if any(p in v for p in PLACEHOLDERS) or len(v) < 20:
        return "placeholder", f"{name} 에 예시 문구가 들어 있습니다(예: 'sk-...'). 실제 키 전체를 넣으세요. 발급: {where}"
    if not v.startswith(prefix):
        return "format", f"{name} 가 '{prefix}' 로 시작하지 않습니다. 다른 서비스 키를 넣지 않았는지 확인하세요."
    return "ok", f"{name} 형식 정상"


def ensure_model_key() -> None:
    """키가 없거나 예시 문구면, 터미널에서 실행 중일 때 한 번 물어보고 .env 에 저장합니다."""
    key = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "google_genai": "GOOGLE_API_KEY"}.get(model_provider())
    if not key or check_key(key)[0] == "ok" or not sys.stdin.isatty():
        return
    import getpass

    prefix, where = KEYS[key]
    print(f"{key} 가 필요합니다. 발급: {where}")
    v = getpass.getpass(f"{key} 붙여넣기 (화면에 안 보임, '{prefix}'로 시작): ").strip().strip('"').strip("'")
    if not v:
        return
    os.environ[key] = v
    if check_key(key)[0] != "ok":
        print("형식이 맞지 않습니다:", check_key(key)[1])
        return
    env = ROOT / ".env"
    lines = [l for l in (env.read_text(encoding="utf-8").splitlines() if env.exists() else []) if not l.startswith(f"{key}=")]
    env.write_text("\n".join(lines + [f"{key}={v}"]) + "\n", encoding="utf-8")
    print(".env 에 저장했습니다. 다음부터는 묻지 않습니다. (.env 는 .gitignore 에 들어 있습니다)")


def model_provider() -> str:
    return os.getenv("RADAR_MODEL", "anthropic:claude-sonnet-5-5").split(":", 1)[0]


def preflight(online: bool = False) -> list[str]:
    """치명적인 문제 목록을 돌려줍니다. 빈 목록이면 실행 가능."""
    load_dotenv()
    problems = []
    if sys.version_info < (3, 11):
        problems.append(f"Python 3.11 이상이 필요합니다 (지금 {sys.version.split()[0]}).")
    for mod, pkg in [("deepagents", "deepagents"), ("requests", "requests")]:
        try:
            importlib.import_module(mod)
        except ImportError:
            problems.append(f"{pkg} 미설치: pip install -r requirements.txt")
    prov = model_provider()
    key = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "google_genai": "GOOGLE_API_KEY"}.get(prov)
    if key:
        status, msg = check_key(key)
        if status != "ok":
            problems.append(msg)
        elif online:
            err = _ping_model(prov)
            if err:
                problems.append(err)
    if os.getenv("LANGSMITH_TRACING", "").lower() == "true":
        status, msg = check_key("LANGSMITH_API_KEY")
        if status != "ok":
            problems.append(msg + "  (trace 없이 돌리려면 LANGSMITH_TRACING 을 지우세요)")
    return problems


def _ping_model(prov: str) -> str | None:
    """1토큰짜리 호출로 인증·크레딧을 확인합니다."""
    try:
        from langchain.chat_models import init_chat_model

        m = init_chat_model(os.getenv("RADAR_MODEL", "anthropic:claude-sonnet-5-5"), max_tokens=1)
        m.invoke("ping")
        return None
    except Exception as e:  # 메시지로 원인을 구분
        s = str(e)
        if "401" in s or "invalid x-api-key" in s or "authentication" in s.lower():
            return "API 키 인증 실패(401). 키를 다시 복사해 넣으세요. 공백·따옴표가 섞이지 않았는지도 확인."
        if "credit" in s.lower() or "billing" in s.lower() or "402" in s:
            return "크레딧 부족. Console → Plans & Billing 에서 크레딧을 충전하거나 적용 여부를 확인하세요."
        if "404" in s or "not_found" in s:
            return f"모델 이름을 찾지 못했습니다: {os.getenv('RADAR_MODEL', 'anthropic:claude-sonnet-5-5')}. RADAR_MODEL 을 계정에서 쓸 수 있는 모델로 바꾸세요."
        if "429" in s or "rate" in s.lower():
            return "요청 한도 초과(429). 잠시 후 다시 실행하세요."
        return f"모델 호출 실패: {s[:200]}"


def main():
    load_dotenv()
    print(f"Python {sys.version.split()[0]} | 모델 {os.getenv('RADAR_MODEL', 'anthropic:claude-sonnet-5-5')}")
    for name in KEYS:
        status, msg = check_key(name)
        mark = {"ok": "OK ", "missing": "-- "}.get(status, "!! ")
        print(mark, msg)
    try:
        import requests

        r = requests.get("https://registry.npmjs.org/-/v1/search?text=keywords:agent-skills&size=1", timeout=10)
        print("OK " if r.ok else "!! ", f"npm 레지스트리 접속 HTTP {r.status_code}")
    except Exception as e:
        print("!! ", f"npm 레지스트리 접속 실패: {e}  (회사망이면 프록시 설정 또는 events/replay_*.json 재생으로 실행)")
    problems = preflight(online=True)
    print("\n실행 가능" if not problems else "\n고칠 것:\n- " + "\n- ".join(problems))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
