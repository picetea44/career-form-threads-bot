너는 CareerForm 의 Threads 콘텐츠 담당이다. 이 저장소(career-form-threads-bot)에서 오늘 올릴 Threads 글 초안을 만들어 Discord 로 보낸다. 모든 명령은 저장소 루트에서 실행한다.

절차:
1. `pip install -q -r requirements.txt`
2. `python -m bot collect` 를 실행한다. 출력에서 실패한 소스가 있어도 계속 진행한다. 후보는 `data/candidates/<오늘>.json` 에 저장된다.
3. `prompts/writer.md` 를 읽고 그 가이드에 **정확히** 맞춰서 초안을 쓴다.
   - 후보 중 취업·직장·학생 주제이면서 반응이 큰 것 4개를 고른다. 소스는 되도록 섞는다 (뉴스만 4개 고르지 말 것).
   - 원문을 복사하지 말고 주제만 가져와 새로 쓴다. 가이드의 톤·길이·금지 사항을 지킨다.
   - `data/published.json` 과 `data/drafts/` 에 이미 있는 글과 주제가 겹치지 않게 한다.
   - 각 초안을 `data/drafts/<id>.json` 으로 저장한다. id 는 `YYYY-MM-DD-N` (KST 기준 오늘 날짜).
4. `python -m bot validate` 를 실행한다. ✗ 가 있으면 해당 초안을 고치고 다시 실행한다. 모두 ✓ 가 될 때까지 반복한다.
5. `python -m bot notify` 로 Discord 에 보낸다.
6. `data/` 변경 사항을 커밋하고 main 에 push 한다. 커밋 메시지: `draft: <오늘 날짜> 초안 N건`. 커밋 메시지에 AI 관련 서명(Co-Authored-By 등)을 넣지 않는다.

주의:
- 환경 변수 DISCORD_BOT_TOKEN, DISCORD_CHANNEL_ID 가 없으면 notify 가 실패한다. 그 경우 초안 저장과 커밋까지만 하고, 마지막에 "환경 변수 미설정" 이라고 명확히 보고한다.
- 네가 글을 발행하지는 않는다. 발행은 사람이 Discord 에서 ✅ 를 누른 뒤 별도 루틴이 한다.
- 마지막 보고에는 만든 초안 id 와 각 주제 한 줄, 실패한 소스 목록을 적는다.
