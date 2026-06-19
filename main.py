"""
LANE TTS Service — edge-tts 기반 경량 한국어 TTS 서버
RVC_SERVICE_URL 로 Vercel/api/tts 와 연결됩니다.
"""
import asyncio
import io
import os
from typing import Any

import edge_tts
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, JSONResponse
from pydantic import BaseModel

app = FastAPI(title="LANE TTS Service", version="1.0.0")

# 캐릭터별 목소리 매핑 (edge-tts 한국어 음성)
CHAR_VOICE_MAP: dict[str, str] = {
    "yumiri":       "ko-KR-SunHiNeural",
    "hiksfield":    "ko-KR-InJoonNeural",
    "minjun":       "ko-KR-InJoonNeural",
    "mina":         "ko-KR-SunHiNeural",
    "night-harin":  "ko-KR-SunHiNeural",
    "seoa":         "ko-KR-SunHiNeural",
    "yujin":        "ko-KR-SunHiNeural",
    "jisoo":        "ko-KR-SunHiNeural",
    "default_female": "ko-KR-SunHiNeural",
    "default_male":   "ko-KR-InJoonNeural",
}

EMOTION_RATE_MAP: dict[str, str] = {
    "sweet":    "-5%",
    "lonely":   "-8%",
    "midnight": "-10%",
    "shaken":   "-3%",
    "stern":    "+5%",
    "honest":   "-2%",
    "default":  "+0%",
}

EMOTION_PITCH_MAP: dict[str, str] = {
    "sweet":    "+8Hz",
    "lonely":   "+2Hz",
    "midnight": "-4Hz",
    "shaken":   "+3Hz",
    "stern":    "-6Hz",
    "honest":   "+1Hz",
    "default":  "+0Hz",
}


class SynthesizeRequest(BaseModel):
    text: str
    char_id: str = "default"
    emotion_key: str = "default"
    gender: str = "female"
    rate: float | None = None
    pitch: float | None = None


@app.get("/health")
async def health():
    return {"status": "ok", "engine": "edge-tts", "version": "1.0.0"}


@app.get("/models")
async def models():
    voices = await edge_tts.list_voices()
    ko_voices = [v for v in voices if v["Locale"].startswith("ko-KR")]
    return {"models": [v["ShortName"] for v in ko_voices]}


@app.get("/voices")
async def voices():
    return {"voices": list(CHAR_VOICE_MAP.values())}


@app.get("/config")
async def config(char_id: str = "default"):
    voice = CHAR_VOICE_MAP.get(char_id, CHAR_VOICE_MAP["default_female"])
    return {"char_id": char_id, "voice": voice, "engine": "edge-tts"}


@app.post("/synthesize")
async def synthesize(req: SynthesizeRequest):
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="text is required")
    if len(text) > 300:
        text = text[:300]

    # 목소리 선택
    if req.gender == "male":
        voice = CHAR_VOICE_MAP.get(req.char_id, CHAR_VOICE_MAP["default_male"])
        if "SunHi" in voice:
            voice = CHAR_VOICE_MAP["default_male"]
    else:
        voice = CHAR_VOICE_MAP.get(req.char_id, CHAR_VOICE_MAP["default_female"])

    rate = EMOTION_RATE_MAP.get(req.emotion_key, "+0%")
    pitch = EMOTION_PITCH_MAP.get(req.emotion_key, "+0Hz")

    try:
        communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
        audio_buf = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_buf.write(chunk["data"])
        audio_buf.seek(0)
        audio_bytes = audio_buf.read()

        if not audio_bytes:
            raise HTTPException(status_code=500, detail="edge_tts_empty_output")

        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={
                "X-Voice-Engine": "edge-tts",
                "X-Voice-Name": voice,
                "X-Char-Id": req.char_id,
                "X-Emotion-Key": req.emotion_key,
                "Cache-Control": "no-store",
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
