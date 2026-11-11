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
# 발행한 글마다 다는 링크 답글. 발행 순서대로 돌려 쓴다. {url} 자리에 PRODUCT_URL 이 들어간다.
# THREADS_REPLY_TEXT 로 바꿀 수 있다 (문구 사이는 |||, 줄바꿈은 \n).
REPLY_TEXTS = [
    "매번 반복되는 이력서 기입 한방에 해결하고 싶다면?!\n👉 {url}",
    "지원할 때마다 같은 내용 또 쓰고 있다면?!\n👉 {url}",
    "이력서 한 번 저장해두면 지원서 빈칸은 자동으로 채워짐\n👉 {url}",
    "학력 경력 자격증 복붙 그만하고 싶은 사람?!\n👉 {url}",
    "지원서 작성 시간 줄이고 공고 하나 더 보자\n👉 {url}",
]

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

# ---------- 채용 공고 등록 (bot/postings.py) ----------
POSTINGS_DIR = DATA_DIR / "postings"
# 공채가 아닌 공고는 하루 이 수까지만 후보로 올린다. 공채는 상한이 없다.
POSTINGS_NONOPEN_PER_DAY = int(os.getenv("POSTINGS_NONOPEN_PER_DAY", "5"))
# 오전 실행이 하루치를 다 쓰지 않게, 13시 전 실행은 이 수까지만.
POSTINGS_NONOPEN_MORNING = int(os.getenv("POSTINGS_NONOPEN_MORNING", "3"))
# 승인도 폐기도 안 된 후보는 올린 뒤 이 일수가 지나면 폐기한다.
POSTINGS_STALE_DAYS = int(os.getenv("POSTINGS_STALE_DAYS", "3"))
# 공채는 이 일수 안에 올라온 것 중 아직 카드가 없는 것을 모두 후보로 본다 (주말분, 실행이 빠진 날 보충).
POSTINGS_OPEN_LOOKBACK_DAYS = int(os.getenv("POSTINGS_OPEN_LOOKBACK_DAYS", "3"))
# 후보를 올리는 시각(KST 시). 직전 실행 이후 새로 올라온 공고만 본다.
POSTINGS_CANDIDATE_HOURS = (10, 16)
# 등록(=푸시 발송)을 허용하는 시간대: 평일 이 시(KST)부터 이 시까지. 등록하면 1분 안에 푸시가 나가므로 밤과 주말은 막는다.
POSTINGS_REGISTER_FROM_HOUR = int(os.getenv("POSTINGS_REGISTER_FROM_HOUR", "9"))
POSTINGS_REGISTER_TO_HOUR = int(os.getenv("POSTINGS_REGISTER_TO_HOUR", "21"))
# 카드에 적는 등록 실행 시각. 등록 루틴의 cron(routines/postings_register.md)을 바꾸면 같이 고친다.
# 한 번의 등록 실행에서 새로 등록하는 공고 수. 넘는 승인 카드는 그대로 두고 다음 실행(1시간 뒤)이 이어서 등록한다.
# 등록 직후 푸시가 나가므로 구독자에게 알림이 한꺼번에 몰리지 않게 한다
POSTINGS_REGISTER_PER_RUN = int(os.getenv("POSTINGS_REGISTER_PER_RUN", "2"))
POSTINGS_REGISTER_SLOT = "평일 09~21시 매시 7분쯤"
# 접수 시작이 아직 안 된 공고는 서버가 접수 시작 시각에 푸시를 보낸다. 그 시각이 이 범위(KST 시) 밖이면 아침으로 옮긴다.
POSTINGS_PUSH_FROM_HOUR = 9
POSTINGS_PUSH_TO_HOUR = 21


def env(name: str, default: str | None = None, required: bool = False) -> str:
    value = os.getenv(name, default)
    if required and not value:
        raise SystemExit(f"환경 변수 {name} 가 비어 있습니다. .env.example 을 참고해 설정하세요.")
    return value or ""


def reply_link() -> bool:
    """발행한 모든 글에 제품 링크 답글을 달지 (기본 켜짐). 앱에 threads_manage_replies 권한이 있어야 한다."""
    return os.getenv("THREADS_REPLY_LINK", "true").lower() in {"1", "true", "yes"}


def reply_texts() -> list[str]:
    """링크 답글 문구 목록. 환경 변수 THREADS_REPLY_TEXT 가 있으면 ||| 로 나눠 쓴다 ({url} 치환, 문자 그대로의 \\n 은 줄바꿈)."""
    raw = os.getenv("THREADS_REPLY_TEXT") or "|||".join(REPLY_TEXTS)
    texts = [t.replace("\\n", "\n").replace("{url}", PRODUCT_URL).strip() for t in raw.split("|||")]
    return [t for t in texts if t]


def reply_text(index: int = 0) -> str:
    """index 번째(순환) 링크 답글 본문."""
    texts = reply_texts()
    return texts[index % len(texts)]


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
