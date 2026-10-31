from bot.sources.base import matches_topic


def test_topic_filter():
    assert matches_topic("신입 면접 보고 왔는데")
    assert matches_topic("퇴근하고 싶다")
    assert not matches_topic("오늘 날씨 좋다")
