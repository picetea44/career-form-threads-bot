# career-form-threads-bot

취업 정보(공채 마감, 정책, 채용 시장 소식)를 매일 모아 정리하고, 커뮤니티와 뉴스에서 화제가 된 취업 이야기를 각색해 Threads 글 초안을 쓰고, Discord 에서 승인된 것만 Threads 에 올리는 자동화.

```
수집(커뮤니티/뉴스) → Claude 가 초안 작성 → Discord 로 전송 → 사람이 ✅ → Threads 발행 (링크 첨부)
```

- 초안 작성: 매일 07:30 KST 클라우드 루틴 (`routines/draft.md`). 정보형 3건(새로 뜬 공고, 마감 임박, 제도나 행사) + 각색형 1건
- 갱신 + 발행: 매일 08:30, 12:30, 18:30, 22:30 KST 클라우드 루틴 (`routines/publish.md`). 발행 전에 공고와 급한 뉴스를 짧게 다시 모아 급한 것이 있으면 초안 1건을 더 보내고, 승인된 초안 1건을 올린다. 하루 최대 4건
- 승인: Discord 메시지에 ✅ (승인) / ❌ (폐기). 사람이 하는 일은 이것뿐이다
- 자동 폐기: 발행 루틴이 `deadline` 이 지난 초안과 작성 후 3일 지난 정보형 초안을 🗑️ 로 폐기한다 (대기 중이든 승인됐든). 승인된 초안의 출처가 404 면 같이 폐기
- 링크: 발행한 **모든 글**에 발행 직후 "<한 줄 문구> 👉 <랜딩 페이지>" 답글을 단다. 문구는 `bot/config.py` 의 `REPLY_TEXTS` 5개를 발행 순서대로 돌려 쓰고(기준: Discord 의 최근 "발행 완료" 답글 수), 환경 변수 `THREADS_REPLY_TEXT`(`|||` 구분) 로 덮어쓸 수 있다 (`THREADS_REPLY_LINK`, 기본 켜짐, 앱 권한 `threads_manage_replies` 필요). 본문 링크는 하루 1건(`BODY_LINK_PER_DAY`)만, `include_link: true` 인 초안 중 그날 첫 발행분에 들어간다
- 이미지: 초안의 `image` 스펙을 렌더해 Discord 메시지에 첨부한다. 발행 때는 그 첨부 URL 을 Threads `image_url` 로 넘긴다 (Discord CDN 의 서명 URL 은 조회 시점 기준 약 24시간 유효, 발행 루틴은 매번 새로 조회하므로 문제없음). 이미지 글에는 `link_attachment` 를 못 붙이므로 링크는 본문 하단 줄로 노출된다.
- 상태의 원본은 **Discord** 다. 클라우드 루틴은 main 에 push 할 수 없으므로 `data/` 는 실행 중 임시 저장소이고, 발행 루틴은 Discord 메시지 본문을 파싱해 올린다. 리액션 뜻: ✅ 승인, ❌ 폐기, 🚀 발행됨, 🗑️ 폐기 처리됨, ⚠️ 발행 오류.

## 구조

| 경로 | 역할 |
|---|---|
| `bot/sources/` | 링커리어 신입·인턴 공고(최신순 2페이지씩, 마감 시각·지역·스크랩 수, `신규`/`마감임박`/`공채` 태그, 신규 공채는 점수 가산), 고용노동부 보도자료, 구글뉴스 RSS(공채, 제도, 설문 + 갱신용 급한 소식), 디시 실베, 에펨코 포텐, 루리웹 유머, 네이트판 랭킹, 인스티즈 |
| `bot/collect.py` | 수집 + 취업·직장·학생 키워드 1차 필터 + 중복 제거 → `data/candidates/`. `--mode update` 는 공고·보도자료·급한 뉴스만 |
| `prompts/audience.md` | 독자 분석. 취준생이 궁금해하는 것, 가려운 곳(조사 수치), 남들이 안 다루는 허점, 후보 선별 기준 5축 |
| `prompts/threads_style.md` | 실제 Threads 취업 글 분석. 공고 카드형 7~9줄 형식, 음슴체 어미, 숫자 쓰는 법, 각색형 전언체 |
| `prompts/writer.md` | 정보형/각색형 글 규칙, 음슴체 말투, 문장 규칙(가운뎃점 금지, 번역투와 AI 어휘 금지 등), 이미지 스펙 |
| `bot/polish.py` | 문장 규칙 검사. 우테코 테크니컬 라이팅 「문서 다듬기」 기준의 AI 문체 패턴을 봇용으로 줄인 것. validate 에서 실패로 처리 |
| `bot/drafts.py` | 초안 형식(`kind`, `deadline`), 검증(500자·링크·금칙어·중복·상대 날짜 금지·이미지 스펙), Discord 전송, Discord 메시지 → 초안 복원 |
| `bot/images.py` | 초안 이미지 렌더 (quote/list/chat/screenshot 템플릿, 1080×1350 JPEG). 폰트는 `assets/fonts/` Pretendard(OFL), 제품 스크린샷은 `assets/screenshots/` |
| `bot/publish.py` | 오래된 초안 자동 폐기 → Discord 에서 ✅ 받은 초안을 읽어 Threads 발행 → 🚀 표시 + permalink 답글. 본문 링크 하루 1건 정책 |
| `bot/threads_api.py`, `bot/discord_api.py` | API 래퍼 |
| `routines/` | 클라우드 루틴에 넣는 프롬프트 원문 |
| `scripts/refresh_token.py` | Threads 토큰 갱신 (60일 만료) |

글 하단 링크는 `bot/config.py` 의 `PRODUCT_URL` 이다. 2026-11-02 부터 랜딩 페이지 https://careerform-drab.vercel.app/ (utm_source=threads) 를 쓴다. 바꾸면 이후 발행분부터 적용되고, 이미 Discord 에 올라간 초안도 발행 시점의 링크로 나간다.

## 로컬 실행

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # 값 채우기
.venv/bin/python -m bot collect        # 후보 수집 (아침 전체)
.venv/bin/python -m bot collect --mode update   # 발행 전 갱신: 공고·보도자료·급한 뉴스만
.venv/bin/python -m bot validate       # data/drafts/*.json 검증
.venv/bin/python -m bot notify         # Discord 전송 (DRY_RUN 과 무관하게 항상 보냄)
.venv/bin/python -m bot render <id>    # 초안 이미지 렌더 → data/images/<id>.jpg
.venv/bin/python -m bot recent         # Discord 에 올라간 초안과 상태
.venv/bin/python -m bot publish        # 승인된 초안 발행
DRY_RUN=true .venv/bin/python -m bot publish   # Threads 발행만 생략하고 확인
.venv/bin/python -m pytest -q tests
```

## 1회 설정

### 1. Threads API 토큰
1. https://developers.facebook.com/apps → 앱 만들기 → 사용 사례에서 **Threads API** 선택.
2. 앱 대시보드 → 사용 사례 → Threads API → **설정** → 권한에 `threads_basic`, `threads_content_publish`, `threads_manage_replies`(링크 답글용) 추가.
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

### 4. 등록된 루틴 (2026-11-04 기준)
| 이름 | 시간 (KST) | 링크 |
|---|---|---|
| CareerForm Threads 초안 작성 | 매일 07:30 | https://claude.ai/code/routines/trig_01433kjazaXJs23BJjH2rQWW |
| CareerForm Threads 발행 | 매일 08:30, 12:30, 18:30, 22:30 | https://claude.ai/code/routines/trig_0118vpT33tivohj2EbwkxCpe |
| CareerForm Threads 발행 (저녁) | 비활성 (발행 루틴 하나로 합침) | https://claude.ai/code/routines/trig_01Lo288Yaftod9VBUwdrJ9cN |

지침 원문은 `routines/*.md` 이고, 바꾸면 루틴 페이지의 **지침 편집** 에 다시 붙여넣어야 한다.
설정이 끝나면 초안 루틴 페이지에서 **지금 실행** 으로 한 번 돌려 Discord 에 초안이 오는지 확인한다. 첫 테스트는 `DRY_RUN=true` 로 두면 Discord 승인 흐름까지만 돌고 Threads 에는 올라가지 않는다. 확인 후 `false` 로 바꾼다.

클라우드 환경의 시스템 Pillow 는 깨져 있어서 초안 루틴은 `pip install --ignore-installed pillow` 를 먼저 한다.
클라우드 세션은 자기 브랜치(`claude/...`)에만 push 할 수 있어서 루틴은 git 에 아무것도 남기지 않는다. 그래서 `data/seen.json` 도 실행마다 비어 있고, 주제 중복은 초안 루틴이 `python3 -m bot recent` 로 Discord 이력을 보고 피한다.

## 운영 규칙
- 글은 사람이 ✅ 누른 것만 나간다. 승인 안 하면 아무것도 올라가지 않는다.
- 하루 최대 4건, 08:30·12:30·18:30·22:30 KST, 실행당 1건. 더 늘리려면 루틴 cron 에 시각을 추가한다. 5건을 넘기면 같은 계정의 반복 글로 스팸 판정 위험이 커진다.
- 링크 답글은 모든 글에 단다. 본문 링크는 하루 1건(`BODY_LINK_PER_DAY`), 초안의 `include_link` 가 true 인 글만 후보.
- 초안은 `deadline` 이 지나거나 작성 후 3일(`STALE_DAYS`)이 지나면 발행 루틴이 자동 폐기한다. 각색형(story)은 날짜 제한이 없다.
- Threads 토큰은 60일 만료. 50일째부터 Discord 에 경고가 온다. `scripts/refresh_token.py` 로 갱신 후 환경 변수 교체.
- 커뮤니티 사이트 구조가 바뀌면 해당 수집기가 0건을 반환한다. 구글뉴스 RSS 는 항상 동작하므로 초안 생성은 멈추지 않는다.
