from choir_minutes import score_memo, summarize


def test_section_returns_body_and_empties_none():
    markdown = "## 練習方法\n- なし\n\n## 次回への課題\n- b12 の入り\n"
    assert summarize.section(markdown, "練習方法") == ""
    assert summarize.section(markdown, "次回への課題") == "- b12 の入り"


def test_build_prompt_marks_missing_plan():
    prompt = summarize.build_prompt("[00:00:01] はい", "サンプル合唱団")
    assert "時間帯ごとの曲目:\n予定メモなし" in prompt


def test_compose_appends_mscz_text():
    assert score_memo.compose("## 基本情報", "") == "## 基本情報"
    assert "## 音取りデータ\n\n```\nb1 | S: C5\n```" in score_memo.compose(
        "## 基本情報", "b1 | S: C5\n"
    )
