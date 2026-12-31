"""Hear Aria's voice, then check what her ears make of it.

Run it from the backend folder with: .venv/bin/python speak.py
Say something else: .venv/bin/python speak.py "Welcome to Goa"
Try another voice:  .venv/bin/python speak.py "Welcome to Goa" aura-2-pandora-en
"""

import asyncio
import shutil
import sys
import time
import wave

from app.config import PROJECT_ROOT, settings
from app.deepgram import DeepgramError, Final, SpeechToText, Spoken, TextToSpeech

HELLO = "Hello, I'm Aria, from Halvora Hotels. Would you like a room in Goa, Udaipur, Munnar or Mumbai?"
SAMPLE_RATE = 16000
SOUND_FILE = PROJECT_ROOT / "backend" / "storage" / "aria.wav"


async def say(text: str, voice_name: str) -> bytes:
    sound, first = b"", 0.0
    async with TextToSpeech(SAMPLE_RATE, voice_name) as voice:
        start = time.perf_counter()
        await voice.speak(text)
        async for event in voice.events():
            if isinstance(event, Spoken):
                break
            first = first or time.perf_counter() - start
            sound += event
    print(f"First sound after {first * 1000:.0f} ms, {len(sound) / 2 / SAMPLE_RATE:.1f} s in total")
    return sound


async def listen(sound: bytes) -> str:
    async with SpeechToText(pause_ms=500) as ears:
        for start in range(0, len(sound), 3200):
            await ears.send(sound[start : start + 3200])
        await ears.finish()
        return " ".join([event.text async for event in ears.events() if isinstance(event, Final)])


async def main() -> None:
    text = sys.argv[1] if len(sys.argv) > 1 else HELLO
    voice_name = sys.argv[2] if len(sys.argv) > 2 else settings.deepgram_tts_voice
    try:
        print(f"Voice: {voice_name}")
        sound = await say(text, voice_name)
        heard = await listen(sound)
    except DeepgramError as error:
        print(f"Deepgram did not answer: {error}")
        return

    SOUND_FILE.parent.mkdir(exist_ok=True)
    with wave.open(str(SOUND_FILE), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        file.writeframes(sound)
    print(f"She said:  {text}")
    print(f"She heard: {heard}")

    if player := shutil.which("afplay"):  # comes with macOS
        process = await asyncio.create_subprocess_exec(player, str(SOUND_FILE))
        await process.wait()
    else:
        print(f"Open this file to listen: {SOUND_FILE}")


if __name__ == "__main__":
    asyncio.run(main())
