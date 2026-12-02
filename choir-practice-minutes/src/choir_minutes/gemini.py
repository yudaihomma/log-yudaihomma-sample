"""Gemini の呼び出し。

接続先は google-genai の環境変数で決まる。GEMINI_API_KEY があれば Gemini API、
GOOGLE_GENAI_USE_VERTEXAI=true と GOOGLE_CLOUD_PROJECT / GOOGLE_CLOUD_LOCATION があれば Vertex AI を使う。
"""

import os

from google import genai
from google.genai import types

DEFAULT_MODEL = "gemini-3.8-flash"


def generate(
    contents,
    system_instruction: str,
    temperature: float,
    thinking: types.ThinkingLevel,
) -> str:
    # クライアントを変数で持っておく。持たないと応答を待つ間に破棄されて接続が閉じる
    client = genai.Client()
    response = client.models.generate_content(
        model=os.environ.get("GEMINI_MODEL", DEFAULT_MODEL),
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            thinking_config=types.ThinkingConfig(thinking_level=thinking),
        ),
    )
    return (response.text or "").strip()
