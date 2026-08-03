---
description: Generate human-like ElevenLabs speech from a narrative using your voice_id
argument-hint: <narrative text to speak>
allowed-tools: Bash(mkdir:*), mcp__elevenlabs__text_to_speech, mcp__elevenlabs__search_voices
---

Generate a natural, human-sounding narration audio file from the narrative below, using the ElevenLabs MCP.

## Narrative to speak

$ARGUMENTS

## How to generate

1. **Voice**: use the voice id from the `ELEVENLABS_VOICE_ID` environment variable. If it is not set, first run `mcp__elevenlabs__search_voices` and ask the user which of their voices to use — do not fall back to a random default voice, since the whole point is to use *their* voice.

2. **Call `mcp__elevenlabs__text_to_speech`** with the narrative as `text` and these settings, tuned for the most human-like result:
   - `voice_id`: the resolved voice id (above)
   - `model_id`: `eleven_v3` (highest quality, widest emotional range)
   - `stability`: `0.45` (natural variation without wobble)
   - `similarity_boost`: `0.85` (stay close to the original voice)
   - `style`: `0.3` (light expressiveness)
   - `use_speaker_boost`: `true`
   - `speed`: `1.0`
   - `output_format`: `mp3_44100_128`
   - `output_directory`: `output/narration`

3. **Long / multi-sentence narrative**: split into natural segments and use request stitching — pass `previous_text` (the prior segment) and `next_text` (the following segment) on each call so boundaries have no pops or tone shifts. For a short single-paragraph narrative, one call is fine.

4. Create the output directory first if needed (`mkdir -p output/narration`).

5. Report the saved audio file path(s). If ElevenLabs returns `401 invalid_api_key`, stop and tell the user to export a valid `ELEVENLABS_API_KEY` into the environment the MCP server sees (it does not read `.env`).

Do not add music, effects, or extra narration beyond the given text. Output audio only — this feeds the `assemble-video` step of feature-video-recorder.
