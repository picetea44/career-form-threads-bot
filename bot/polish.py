"""Threads 본문의 문장 규칙 검사.

우테코 테크니컬 라이팅 2026 「문서 다듬기」 기준과 writing-polish 스킬의 detect.py 패턴(A~L)을
이 봇에 맞게 줄인 것이다. 형태만 보므로 오탐이 있을 수 있지만, 브랜드 계정 글은 패턴이 하나라도
보이면 다시 쓰는 쪽이 안전하므로 validate 에서는 전부 실패로 처리한다.
"""
from __future__ import annotations

import re

MAX_SENTENCE = 50  # 한 문장 길이 상한 (가이드: 25자 안팎, 50자 넘기지 않기)

RULES: list[tuple[str, str, re.Pattern]] = [
    ("가운뎃점", "가운뎃점 대신 쉼표", re.compile(r"[·•ㆍ]")),
    ("이모지", "이모지는 첫 줄 📍 하나만", re.compile("[\U0001F300-\U0001FAFF☀-➿⭐✅❌①-⑳]")),
    ("줄표", "줄표(—)와 콜론으로 문장 끊지 않기", re.compile(r"—|：")),
    ("A 추상", "추상 표현과 비유", re.compile(
        r"여정|마주하|마주한|나아가|나아갈|입구에|손에 쥐|첫걸음|한 걸음|발걸음|발판|"
        r"본질|진정한|새로운 지평|문을 열|꽃을 피|씨앗|나침반|등대|퍼즐|열쇠|원동력")),
    ("D 대조", "대조 프레임 (단순히 X가 아니라 Y)", re.compile(
        r"(단순히|그저|단지).{0,25}아니(라|다)|뿐만 아니라|[을를] 넘어")),
    ("E 강조", "근거 없는 강조", re.compile(
        r"중요(합니다|하다|한 것|했습니다|했다)|핵심(입니다|이다|적인)|필수적|매우|굉장히|무엇보다|결정적|큰 의미")),
    ("G 상투", "상투적인 도입과 마무리", re.compile(
        r"알아보(겠|도록|자)|살펴보(겠|도록|자)|이처럼|이렇듯|결론적으로|요약하(자면|면)|정리하(자면|면)|"
        r"깨달(았|을 수|은)|의 중요성|성장할 수 있었|한 단계 성장")),
    ("H 번역투", "번역투와 AI 단골 어휘", re.compile(
        r"[을를] 통해|에 있어(서)?|에 대(한|해)|에 의해|로부터|[을를] 가지고 있|하는 것이 가능|"
        r"다양한|효율적|효과적|원활(한|하게|히)|극대화|최적화|활용(하|해|한|할)|"
        r"(을|를) 진행(하|했|해|한)|시너지|인사이트|직면|하였")),
    ("J 일반화", "근거 없는 일반화", re.compile(
        r"많은 (취준생|직장인|사람|분|청년)들?(이|은|이라면)|누구나|대부분의 (취준생|직장인|사람|분)|한 번쯤|모두가|다들")),
    ("K 얼버무림", "얼버무림", re.compile(r"라고 할 수 있(다|습니다|을)|것 같(다|습니다|아요)|어느 정도|다소")),
    ("쉬운말", "어려운 한자어", re.compile(r"작일|익월|차주|상이(하|한|합)|용이(하|한|합)|제고(하|한|합|를)|금일|명일|금번")),
    ("피동", "이중 피동", re.compile(r"되어지|되어졌|되어진|보여지|보여졌|쓰여지|쓰여졌|만들어지|만들어졌|이루어지|이루어졌|여겨지")),
    ("1인칭", "이 계정이 겪지 않은 1인칭 경험담", re.compile(r"(^|\s)(나는|나도|내가|난 |나만|제가|저는|저도|우리 회사)")),
    ("설교", "힘내라식 설교", re.compile(r"힘내|포기하지 마|할 수 있어요|응원")),
    ("광고", "광고 문구", re.compile(r"꿀팁|대방출|!!|\?\?")),
    ("해요", "해요체 어미", re.compile(r"(해요|예요|에요|거든요|더라고요|세요|죠)[.!?]?(\s|$)")),
]


def sentences(text: str) -> list[str]:
    out = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        for s in re.split(r"(?<=[.!?])\s+", line):
            s = s.strip()
            if s:
                out.append(s)
    return out


def _ending(s: str) -> str | None:
    body = re.sub(r"[.!?\"')\]]+$", "", s)
    if body.endswith("니다") or body.endswith("니까"):
        return "합니다체"
    if body.endswith(("요", "죠", "세요")):
        return "해요체"
    if body.endswith(("음", "임", "됨", "함", "뜸", "줌", "냄")):
        return "음슴체"
    if body.endswith("다"):
        return "반말"
    return None


def check_text(text: str) -> list[str]:
    """규칙 위반 목록. 비어 있으면 통과."""
    problems: list[str] = []
    # 첫 줄 맨 앞의 📍 하나는 허용한다 (Threads 정보 글 관례)
    body = text
    if body.lstrip().startswith("📍"):
        body = body.lstrip()[1:]
    for rid, desc, rx in RULES:
        target = body if rid == "이모지" else text
        found = list(dict.fromkeys(m.group(0).strip() for m in rx.finditer(target)))
        found = [f for f in found if f]
        if found:
            problems.append(f"{rid}: {desc} ({', '.join(found[:4])})")

    sents = sentences(text)
    long = [s for s in sents if len(s) > MAX_SENTENCE]
    if long:
        problems.append(f"긴 문장: {MAX_SENTENCE}자 초과 {len(long)}개 (예: {long[0][:30]}...)")

    styles = {}
    for s in sents:
        e = _ending(s)
        if e:
            styles[e] = styles.get(e, 0) + 1
    if "합니다체" in styles or "해요체" in styles:
        problems.append("문체: 음슴체 반말로 통일, 해요체와 합니다체 금지 (" + ", ".join(f"{k} {v}" for k, v in styles.items()) + ")")

    slang = re.findall(r"국룰|핵인정|현타|영끌|ㄷㄷ|ㅋㅋ", text)
    if len(slang) > 2:
        problems.append(f"속어 과다: 글당 1~2개까지 ({', '.join(slang)})")

    # 같은 어미 3회 연속
    prev, run = None, 0
    for s in sents:
        end = re.sub(r"[.!?]+$", "", s)[-3:]
        run = run + 1 if end == prev else 1
        prev = end
        if run >= 3:
            problems.append(f"어미 반복: '{end}' 3회 연속")
            break
    return problems


def report(text: str) -> str:
    p = check_text(text)
    if not p:
        return "문장 규칙 통과"
    return "\n".join(f"✗ {x}" for x in p)
