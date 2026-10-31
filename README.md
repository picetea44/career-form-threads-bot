# career-form-threads-bot

취업·직장·학생 주제를 커뮤니티·뉴스에서 모아 CareerForm 톤으로 Threads 글 초안을 쓰고, Discord 에서 승인된 것만 Threads 에 올리는 자동화.

```
수집(커뮤니티/뉴스) → Claude 가 초안 작성 → Discord 로 전송 → 사람이 ✅ → Threads 발행 (링크 첨부)
```

- 초안 작성: 매일 09:00 KST 클라우드 루틴 (`routines/draft.md`)
- 발행: 매일 12:30, 19:30 KST 클라우드 루틴 (`routines/publish.md`), 한 번에 1건
- 승인: Discord 메시지에 ✅ (승인) / ❌ (폐기)

## 구조

| 경로 | 역할 |
|---|---|
| `bot/sources/` | 디시 실베, 에펨코 포텐, 루리웹 유머, 네이트판 랭킹, 인스티즈, 구글뉴스 RSS 수집기 |
| `bot/collect.py` | 수집 + 취업·직장·학생 키워드 1차 필터 + 중복 제거 → `data/candidates/` |
| `prompts/writer.md` | 톤·길이·금지 규칙. Claude 가 이걸 보고 초안을 씀 |
| `bot/drafts.py` | 초안 형식, 검증(500자·링크·금칙어·중복), Discord 전송 |
| `bot/publish.py` | ✅ 확인 → Threads 발행 → 🚀 표시, `data/published.json` 기록 |
| `bot/threads_api.py`, `bot/discord_api.py` | API 래퍼 |
| `routines/` | 클라우드 루틴에 넣는 프롬프트 원문 |
| `scripts/refresh_token.py` | Threads 토큰 갱신 (60일 만료) |

## 로컬 실행

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # 값 채우기
.venv/bin/python -m bot collect        # 후보 수집
.venv/bin/python -m bot validate       # data/drafts/*.json 검증
.venv/bin/python -m bot notify         # Discord 전송
.venv/bin/python -m bot publish        # 승인된 초안 발행
DRY_RUN=true .venv/bin/python -m bot publish   # 실제 발행 없이 확인
.venv/bin/python -m pytest -q tests
```

## 1회 설정

### 1. Threads API 토큰
1. https://developers.facebook.com/apps → 앱 만들기 → 사용 사례에서 **Threads API** 선택.
2. 앱 대시보드 → 사용 사례 → Threads API → **설정** → 권한에 `threads_basic`, `threads_content_publish` 추가.
3. 같은 화면 아래 **Threads 테스터** 에 글을 올릴 Threads 계정을 추가하고, Threads 앱 → 설정 → 계정 → 웹사이트 권한 → 초대 수락.
4. **사용자 토큰 생성기** 에서 해당 계정의 토큰 생성 → 장기 토큰(60일)이 바로 나온다.
5. 사용자 ID 확인:
   ```bash
   curl "https://graph.threads.com/v1.0/me?fields=id,username&access_token=<토큰>"
   ```
6. 환경 변수: `THREADS_ACCESS_TOKEN`, `THREADS_USER_ID`, `THREADS_TOKEN_ISSUED_AT`(오늘 날짜).

앱이 개발 모드여도 테스터로 등록한 계정에는 발행이 된다. 앱 리뷰 없이 운영 가능.

### 2. Discord 봇
1. https://discord.com/developers/applications → New Application → Bot → **Reset Token** 으로 토큰 복사.
2. OAuth2 → URL Generator → scope `bot`, 권한 `View Channels`, `Send Messages`, `Read Message History`, `Add Reactions` → 생성된 URL 로 내 서버에 초대.
3. Discord 설정 → 고급 → 개발자 모드 켜기 → 초안 받을 채널 우클릭 → **채널 ID 복사**.
4. 환경 변수: `DISCORD_BOT_TOKEN`, `DISCORD_CHANNEL_ID`.

### 3. 클라우드 환경 설정 (환경 변수 + 네트워크)
루틴은 Anthropic 클라우드에서 이 저장소를 클론해 돌아간다. 로컬 `.env` 는 클라우드에 올라가지 않는다.

경로: https://claude.ai/code → 입력창 왼쪽 아래 **cloud** 버튼 → **환경 선택** → **클라우드** → `cloud` 환경 편집 (또는 **새 환경**).

1. **환경 변수**: 위 6개(`THREADS_ACCESS_TOKEN`, `THREADS_USER_ID`, `THREADS_TOKEN_ISSUED_AT`, `DISCORD_BOT_TOKEN`, `DISCORD_CHANNEL_ID`, `DRY_RUN=false`) 추가. 토큰은 **네트워크 시크릿** 항목에 넣어도 된다.
2. **네트워크 액세스**: 기본값이 "제한됨" 이라 외부 사이트에 못 나간다. 아래 도메인을 허용 목록에 추가하거나 제한을 푼다.
   ```
   discord.com
   graph.threads.com
   graph.threads.net
   news.google.com
   gall.dcinside.com
   www.fmkorea.com
   bbs.ruliweb.com
   pann.nate.com
   www.instiz.net
   pypi.org
   files.pythonhosted.org
   ```
3. 환경을 새로 만들었다면 각 루틴의 고급 설정 → 클라우드 환경을 그 환경으로 바꾼다.

### 4. 등록된 루틴 (2026-10-31)
| 이름 | 시간 (KST) | 링크 |
|---|---|---|
| CareerForm Threads 초안 작성 | 매일 08:55 | https://claude.ai/code/routines/trig_01433kjazaXJs23BJjH2rQWW |
| CareerForm Threads 발행 | 매일 12:30 | https://claude.ai/code/routines/trig_0118vpT33tivohj2EbwkxCpe |
| CareerForm Threads 발행 (저녁) | 매일 19:30 | https://claude.ai/code/routines/trig_01Lo288Yaftod9VBUwdrJ9cN |

루틴 폼이 스케줄 트리거를 하나만 받아서 발행은 두 개로 나눴다. 셋 다 활성 상태이며, 환경 변수가 없으면 "환경 변수 미설정" 만 보고하고 끝난다.
설정이 끝나면 초안 루틴 페이지에서 **지금 실행** 으로 한 번 돌려 Discord 에 초안이 오는지 확인한다.

## 운영 규칙
- 글은 사람이 ✅ 누른 것만 나간다. 승인 안 하면 아무것도 올라가지 않는다.
- 하루 2건, 12:30·19:30 KST. 더 늘리려면 루틴 cron 을 바꾼다. 하루 5건을 넘기면 링크 반복으로 스팸 판정 위험이 커진다.
- 링크를 매 글에 넣지 않으려면 환경 변수 `LINK_EVERY_N_POSTS` 대신 초안의 `include_link` 를 false 로 두면 된다.
- Threads 토큰은 60일 만료. 50일째부터 Discord 에 경고가 온다. `scripts/refresh_token.py` 로 갱신 후 환경 변수 교체.
- 커뮤니티 사이트 구조가 바뀌면 해당 수집기가 0건을 반환한다. 구글뉴스 RSS 는 항상 동작하므로 초안 생성은 멈추지 않는다.
