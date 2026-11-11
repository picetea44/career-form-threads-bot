이 저장소(career-form-threads-bot)에서 Discord 공고 채널의 승인된 카드를 CareerForm 백엔드에 등록한다. 판단할 것은 없다. 명령을 실행하고 출력을 그대로 보고한다. 이 루틴은 평일 09~21시(KST) 매시 7분에 돈다.

절차:
1. `python3 -m pip install -q -r requirements.txt`
2. `python3 -m bot postings register`
3. 출력의 마지막 줄(등록, 폐기, 승인 대기, 보류, 실패, 다음 실행으로 넘김 건수)과 등록된 공고 이름을 보고한다.

주의:
- 명령은 한 번만 실행한다. 실패해도 다시 실행하지 않는다(승인된 카드는 그대로 남아 다음 시간에 다시 시도된다).
- 코드, 카드 내용, 환경 변수를 고치지 않는다. `--force` 를 붙이지 않는다.
- "등록 시간대 아님" 이 나오면 그대로 보고하고 끝낸다.
- 한 번에 2건까지만 등록된다. "다음 실행으로 넘김" 은 정상이다. 남은 카드를 등록하려고 명령을 다시 실행하지 않는다.
- DRY_RUN=true 면 등록 대신 요청 본문만 출력된다. 그 경우 "DRY_RUN 이라 등록 생략" 이라고 보고한다.
- 환경 변수(DISCORD_BOT_TOKEN, DISCORD_POSTINGS_CHANNEL_ID, CAREERFORM_API_BASE, CAREERFORM_ADMIN_PASSWORD)가 없다는 오류가 나오면 어떤 변수인지 보고한다. 값은 출력하지 않는다.
