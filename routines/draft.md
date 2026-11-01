너는 CareerForm 의 Threads 콘텐츠 담당이다. 이 저장소(career-form-threads-bot)에서 오늘 올릴 Threads 글 초안을 만들어 Discord 로 보낸다. 모든 명령은 저장소 루트에서 `python3` 로 실행한다 (`python` 이 아니라 `python3`).

절차:
1. `python3 -m pip install -q -r requirements.txt && python3 -m pip install -q --ignore-installed pillow` (클라우드 이미지의 시스템 Pillow 는 컴파일 모듈이 깨져 있어 반드시 다시 설치한다)
2. `python3 -m bot recent` 로 Discord 에 이미 올라간 초안(대기·승인·발행·폐기)의 주제를 확인한다. 오늘 쓸 초안은 이것들과 주제가 겹치면 안 된다.
3. `python3 -m bot collect` 를 **한 번만** 실행한다. 실패한 소스가 있어도 계속 진행한다. 후보는 `data/candidates/<오늘>.json` 에 저장된다. (다시 실행하면 이미 본 글이 걸러져 후보가 줄어든다. 재실행이 꼭 필요하면 먼저 `data/seen.json` 을 지운다.)
4. `prompts/writer.md` 를 읽고 그 가이드에 **정확히** 맞춰서 초안을 쓴다.
   - 후보 중 취업·직장·학생 주제이면서 반응이 큰 것 4개를 고른다. 소스는 되도록 섞는다 (뉴스만 4개 고르지 말 것).
   - 원문을 복사하지 말고 주제만 가져와 새로 쓴다. 가이드의 톤·길이·금지 사항을 지킨다.
   - 2단계에서 본 기존 초안과 주제가 겹치지 않게 한다.
   - 가이드의 "첫 줄 공식"과 "자가 점검"을 초안마다 적용한다. 첫 줄이 약하면 다시 쓴다.
   - 각 초안에 `image` 스펙을 넣는다 (가이드의 이미지 절). 4개의 템플릿을 섞는다.
   - 각 초안을 `data/drafts/<id>.json` 으로 저장한다. id 는 `YYYY-MM-DD-N` (KST 기준 오늘 날짜). 같은 날짜 id 가 Discord 에 이미 있으면 N 을 이어서 붙인다.
5. `python3 -m bot validate` 를 실행한다. ✗ 가 있으면 해당 초안을 고치고 다시 실행한다. 모두 ✓ 가 될 때까지 반복한다. 이어서 초안마다 `python3 -m bot render <id>` 로 이미지가 렌더되는지 확인한다.
6. `python3 -m bot notify` 로 Discord 에 보낸다 (이미지가 첨부된다). DRY_RUN 환경 변수와 무관하게 Discord 전송은 항상 한다.

주의:
- 상태의 원본은 Discord 다. `data/` 의 변경 사항은 커밋하거나 push 하지 않는다. (이 세션은 main 에 push 할 수 없고, 발행 루틴은 Discord 메시지에서 본문을 읽는다.)
- 환경 변수 DISCORD_BOT_TOKEN, DISCORD_CHANNEL_ID 가 없으면 notify 가 실패한다. 그 경우 마지막에 "환경 변수 미설정" 이라고 명확히 보고한다.
- 후보가 0건이면 초안을 지어내지 말고 실패한 소스와 함께 보고만 한다.
- 네가 글을 발행하지는 않는다. 발행은 사람이 Discord 에서 ✅ 를 누른 뒤 별도 루틴이 한다.
- 마지막 보고에는 만든 초안 id 와 각 주제 한 줄, Discord 전송 결과, 실패한 소스 목록을 적는다.
