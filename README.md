# Transcript to Call Recording

Generate realistic two-speaker call recordings from a markdown transcript using ElevenLabs TTS.

Give it a transcript with two speakers tagged in XML, it gives you back an MP3 that sounds like a real phone call.

## Prerequisites

- Python 3.9+
- [ffmpeg](https://ffmpeg.org/) installed (`brew install ffmpeg` on macOS, `apt install ffmpeg` on Ubuntu)
- [ElevenLabs](https://elevenlabs.io) API key

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:
1. Add your ElevenLabs API key
2. Set `VOICE_A_ID` and `VOICE_B_ID` — pick any two voices from the [ElevenLabs Voice Library](https://elevenlabs.io/voice-library)

## Usage

```bash
python generate_recording.py <transcript.md> [output.mp3]
```

```bash
# Uses the included example
python generate_recording.py example/transcript.md

# Custom output path
python generate_recording.py my_call.md recordings/my_call.mp3

# Batch generate
for f in transcripts/*.md; do
  python generate_recording.py "$f"
done
```

Output defaults to the same path as input but with `.mp3` extension.

## Transcript Format

Your markdown file needs a `## Transcript` section with XML tags for each speaker:

```markdown
## Transcript

<agent>
Hello, this is Priya calling from Acme Corp. Am I speaking with Rajesh?
</agent>

<customer>
Yes hi, that's me.
</customer>

<agent>
Great! I wanted to discuss your policy renewal...
</agent>
```

Tags are configurable via `SPEAKER_A_TAGS` and `SPEAKER_B_TAGS` in `.env`. Default mapping:

| Voice | Default tags |
|-------|-------------|
| Voice A | `agent`, `doctor`, `speaker_a` |
| Voice B | `customer`, `patient`, `speaker_b` |

So `<doctor>` / `<patient>` works out of the box for healthcare transcripts. Add custom tags if needed (comma-separated in `.env`).

Anything outside the `## Transcript` section (metadata, headers, notes) is ignored.

## Configuration

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ELEVENLABS_API_KEY` | Yes | — | Your API key |
| `VOICE_A_ID` | Yes | — | ElevenLabs voice ID for speaker A |
| `VOICE_B_ID` | Yes | — | ElevenLabs voice ID for speaker B |
| `ELEVENLABS_MODEL` | No | `eleven_multilingual_v2` | TTS model |
| `SPEECH_SPEED` | No | `1.2` | Speed multiplier (1.0 = normal) |
| `PAUSE_MS` | No | `350` | Silence between turns (milliseconds) |
| `SPEAKER_A_TAGS` | No | `agent,doctor,speaker_a` | Tags that map to Voice A |
| `SPEAKER_B_TAGS` | No | `customer,patient,speaker_b` | Tags that map to Voice B |

## How It Works

1. Parses the `## Transcript` section for tagged dialogue turns
2. Sends each turn to ElevenLabs TTS with the appropriate voice
3. Generates short silence segments for pauses between turns
4. Concatenates everything into a single MP3 via ffmpeg

## Tips

- **Indian English voices** work great for Indian call center scenarios. Search "Indian" in the ElevenLabs voice library.
- **Speed 1.2x** sounds natural for phone conversations. 1.0 can sound slow.
- **350ms pause** between turns mimics real call rhythm. Increase to 500-700ms for a more deliberate pace.
- Long transcripts (20+ turns) will take a minute or two due to API calls. The script handles rate limiting automatically.
