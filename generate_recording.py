#!/usr/bin/env python3
"""
Generate a two-speaker call recording from a transcript markdown file.
Uses ElevenLabs TTS API with two distinct voices and ffmpeg for stitching.

Transcript format:
  <speaker_a>...</speaker_a> and <speaker_b>...</speaker_b> tags
  inside a ## Transcript section.

Supports any tag names — configure SPEAKER_A_TAGS and SPEAKER_B_TAGS
in your .env to match your transcript format.
"""

import os
import re
import sys
import time
import subprocess
import tempfile
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("ELEVENLABS_API_KEY")
BASE_URL = "https://api.elevenlabs.io/v1"

VOICE_A_ID = os.getenv("VOICE_A_ID")
VOICE_B_ID = os.getenv("VOICE_B_ID")

MODEL_ID = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2")
PAUSE_BETWEEN_TURNS_MS = int(os.getenv("PAUSE_MS", "350"))
SPEECH_SPEED = float(os.getenv("SPEECH_SPEED", "1.2"))

SPEAKER_A_TAGS = set(os.getenv("SPEAKER_A_TAGS", "agent,doctor,speaker_a").split(","))
SPEAKER_B_TAGS = set(os.getenv("SPEAKER_B_TAGS", "customer,patient,speaker_b").split(","))


def parse_transcript(filepath: str) -> list[dict]:
    content = Path(filepath).read_text()

    transcript_match = re.search(r"## Transcript\s*\n(.*?)(?=\n## |\Z)", content, re.DOTALL)
    if not transcript_match:
        print("Error: Could not find '## Transcript' section in the file.")
        sys.exit(1)

    transcript_text = transcript_match.group(1)

    all_tags = "|".join(SPEAKER_A_TAGS | SPEAKER_B_TAGS)
    pattern = rf"<({all_tags})>\s*(.*?)\s*</\1>"

    turns = []
    for match in re.finditer(pattern, transcript_text, re.DOTALL):
        speaker_tag = match.group(1)
        text = match.group(2).strip()
        text = re.sub(r"\s+", " ", text)
        role = "A" if speaker_tag in SPEAKER_A_TAGS else "B"
        turns.append({"role": role, "tag": speaker_tag, "text": text})

    if not turns:
        print("Error: No dialogue turns found.")
        print(f"       Looking for tags: {', '.join(sorted(SPEAKER_A_TAGS | SPEAKER_B_TAGS))}")
        print("       Make sure your transcript has a '## Transcript' section with XML tags.")
        sys.exit(1)

    return turns


def generate_speech(text: str, voice_id: str, turn_num: int, total: int, output_path: str):
    url = f"{BASE_URL}/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": API_KEY,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {
        "text": text,
        "model_id": MODEL_ID,
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75,
            "style": 0.3,
            "use_speaker_boost": True,
            "speed": SPEECH_SPEED,
        },
    }

    preview = text[:60] + ("..." if len(text) > 60 else "")
    print(f"  [{turn_num}/{total}] {preview}")

    for attempt in range(3):
        response = requests.post(url, json=payload, headers=headers)
        if response.status_code == 200:
            Path(output_path).write_bytes(response.content)
            return
        if response.status_code == 429:
            wait = 2 ** attempt
            print(f"    Rate limited. Waiting {wait}s...")
            time.sleep(wait)
            continue
        print(f"  ERROR [{turn_num}]: {response.status_code} - {response.text[:200]}")
        sys.exit(1)

    print(f"  ERROR [{turn_num}]: Failed after 3 retries")
    sys.exit(1)


def generate_silence(duration_ms: int, output_path: str):
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i",
            "anullsrc=r=44100:cl=mono",
            "-t", str(duration_ms / 1000),
            "-c:a", "libmp3lame", "-b:a", "192k",
            output_path,
        ],
        capture_output=True,
    )


def concatenate_with_ffmpeg(file_list_path: str, output_path: str):
    result = subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", file_list_path,
            "-c:a", "libmp3lame", "-b:a", "192k",
            output_path,
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"ffmpeg error: {result.stderr[:500]}")
        sys.exit(1)


def get_duration(filepath: str) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", filepath],
        capture_output=True, text=True,
    )
    try:
        return float(result.stdout.strip())
    except ValueError:
        return 0.0


def main():
    if not API_KEY:
        print("Error: ELEVENLABS_API_KEY not set.")
        print("       Copy .env.example to .env and add your key.")
        sys.exit(1)

    if not VOICE_A_ID or not VOICE_B_ID:
        print("Error: VOICE_A_ID and VOICE_B_ID must be set in .env")
        print("       Get voice IDs from https://elevenlabs.io/voice-library")
        sys.exit(1)

    if len(sys.argv) < 2:
        print("Usage: python generate_recording.py <transcript.md> [output.mp3]")
        print()
        print("Example:")
        print("  python generate_recording.py example/transcript.md")
        print("  python generate_recording.py my_call.md output/my_call.mp3")
        sys.exit(1)

    transcript_path = sys.argv[1]
    if not Path(transcript_path).exists():
        print(f"Error: File not found: {transcript_path}")
        sys.exit(1)

    output_path = sys.argv[2] if len(sys.argv) > 2 else transcript_path.replace(".md", ".mp3")

    print(f"Transcript:  {transcript_path}")
    turns = parse_transcript(transcript_path)
    print(f"Turns:       {len(turns)}")
    print(f"Voice A:     {VOICE_A_ID}")
    print(f"Voice B:     {VOICE_B_ID}")
    print(f"Model:       {MODEL_ID}")
    print(f"Speed:       {SPEECH_SPEED}x")
    print(f"Pause:       {PAUSE_BETWEEN_TURNS_MS}ms between turns")
    print(f"Output:      {output_path}")
    print()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        silence_path = str(tmpdir / "silence.mp3")
        generate_silence(PAUSE_BETWEEN_TURNS_MS, silence_path)

        segment_files = []
        for i, turn in enumerate(turns):
            voice_id = VOICE_A_ID if turn["role"] == "A" else VOICE_B_ID
            seg_path = str(tmpdir / f"turn_{i:03d}.mp3")
            generate_speech(turn["text"], voice_id, i + 1, len(turns), seg_path)
            segment_files.append(seg_path)

        concat_list = tmpdir / "concat.txt"
        with open(concat_list, "w") as f:
            for i, seg in enumerate(segment_files):
                f.write(f"file '{seg}'\n")
                if i < len(segment_files) - 1:
                    f.write(f"file '{silence_path}'\n")

        print(f"\nStitching {len(segment_files)} segments...")
        concatenate_with_ffmpeg(str(concat_list), output_path)

    duration = get_duration(output_path)
    print(f"\nDone! {duration:.1f}s ({duration/60:.1f} min)")
    print(f"Saved: {output_path}")


if __name__ == "__main__":
    main()
