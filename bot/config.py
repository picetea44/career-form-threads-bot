"""환경 변수와 고정 설정. 비밀값은 환경 변수로만 받는다."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DRAFTS_DIR = DATA_DIR / "drafts"
CANDIDATES_DIR = DATA_DIR / "candidates"
SEEN_FILE = DATA_DIR / "seen.json"
PUBLISHED_FILE = DATA_DIR / "published.json"
PROMPTS_DIR = ROOT / "prompts"

# 홍보 대상 제품
PRODUCT_NAME = "CareerForm"
# 랜딩 페이지 (2026-11-02 부터). 크롬 웹스토어 링크는 랜딩 페이지 안에 있다.
PRODUCT_URL = "https://careerform-drab.vercel.app/?utm_source=threads"
PRODUCT_ONE_LINER = "한 번 저장한 이력서로 반복되는 입사지원 양식을 자동 입력하는 크롬 확장"

# 글 규칙
THREADS_MAX_CHARS = 500
DRAFTS_PER_RUN = int(os.getenv("DRAFTS_PER_RUN", "4"))
# 본문에 제품 링크를 넣는 글은 하루 이 수까지. 나머지는 링크 없이 나간다 (외부 링크 반복은 노출·스팸 판정에 불리).
BODY_LINK_PER_DAY = int(os.getenv("BODY_LINK_PER_DAY", "1"))
# 정보형 초안은 작성 후 이 일수가 지나면 발행하지 않고 폐기한다 (마감일이 없는 정보도 오래되면 틀린다)
STALE_DAYS = int(os.getenv("STALE_DAYS", "3"))

# 승인 이모지
EMOJI_APPROVE = "✅"
EMOJI_REJECT = "❌"
EMOJI_PUBLISHED = "🚀"
EMOJI_REJECTED_ACK = "🗑️"
EMOJI_ERROR = "⚠️"

TOKEN_WARN_AFTER_DAYS = 50  # Threads 장기 토큰은 60일 만료


def env(name: str, default: str | None = None, required: bool = False) -> str:
    value = os.getenv(name, default)
    if required and not value:
        raise SystemExit(f"환경 변수 {name} 가 비어 있습니다. .env.example 을 참고해 설정하세요.")
    return value or ""


def reply_link() -> bool:
    """발행한 모든 글에 제품 링크 답글을 달지 (기본 켜짐). 앱에 threads_manage_replies 권한이 있어야 한다."""
    return os.getenv("THREADS_REPLY_LINK", "true").lower() in {"1", "true", "yes"}


def dry_run() -> bool:
    return os.getenv("DRY_RUN", "false").lower() in {"1", "true", "yes"}


def load_dotenv(path: Path | None = None) -> None:
    """로컬 실행용 .env 로더. 이미 설정된 환경 변수는 덮어쓰지 않는다."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
