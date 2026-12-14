# AI News Reels — AI Video Pipeline for Instagram Reels

Topic in, finished Reel out: 1080×1920, English voiceover, burned-in word-synced captions,
a hook in the first 3 seconds and a call to action at the end. Built for the
"AI Video Pipeline for Instagram Reels" weekly project, with the topic set to **latest AI news and technology**.

## 🎬 Videos

**Google Drive folder (all videos):** [AI News Reels on Google Drive](https://drive.google.com/drive/folders/1NEESacgxRpJr5uP1RKmlpL3bSiOcxUZr)

| Reel | Type | Length | Stories | Direct link |
|---|---|---|---|---|
| 1. *5 AI stories you missed this week* | Without a character (motion) | 44 s | Amazon Ergo · Qwen 4 · GPT-5 retirement · "Slopaganda" · NeurIPS 2026 | [MP4](https://d2ol7oe51mr4n9.cloudfront.net/user_3N2yHMs2OCOMrx8vOVjesrurEW4/b53ccbd2-45c0-424c-9d04-abde9ceb66eb.mp4) |
| 2. *Byte, the AI news robot* | With a character (original mascot) | 18 s | Google's Search agent · China's robot export licences | [MP4](https://d2ol7oe51mr4n9.cloudfront.net/user_3N2yHMs2OCOMrx8vOVjesrurEW4/e61c70de-a816-4b15-af7e-0db2a788b6bb.mp4) |
| 3. *Tara, AI news in 30 seconds* (bonus) | Human host, zero credits | 24 s | Microsoft MAI-Transcribe-2.5 · DoorDash AI cost cut | [MP4](https://d2ol7oe51mr4n9.cloudfront.net/user_3N2yHMs2OCOMrx8vOVjesrurEW4/d421a8c5-1964-492d-ae9b-47f30a4316a6.mp4) |

Storyboards: [`docs/storyboards.md`](docs/storyboards.md) · Post captions + sources: [`docs/post_captions.md`](docs/post_captions.md)

## How the pipeline works

```
 1. Script        research the week's AI news → hook (≤3 s) + one beat per story + CTA
 2. Storyboard    per scene: spoken line, visual prompt, motion, on-screen text, duration
 3. Voice         one TTS line per scene (Higgsfield Seed Audio, or open-source Kokoro)
 4. Visuals       9:16 clips per scene (Higgsfield Grok Video 1.5 Lite; character scenes are
                  first generated as stills with Nano Banana 2.1, reusing scene 1 as a
                  reference so the character stays consistent, then animated from that still)
 5. Assemble      pipeline/assemble_reel.py
                    • trims silence and tightens pauses in each voice line
                    • times every word with faster-whisper (per line, not the whole track)
                    • fits each clip to its line's length (slows a short clip slightly)
                    • headline card per scene, progress bar, flash cuts (character style)
                    • word-by-word captions with the active word highlighted (ASS subtitles)
                    • loudness-normalised to -14 LUFS, encoded once to H.264/AAC
```

Steps 1–4 were run by an AI agent (Claude) through the Higgsfield MCP connector; every prompt,
model, voice and generated asset URL is recorded in [`configs/`](configs), so step 5 rebuilds
each finished Reel exactly.

## Setup and run

Requirements: Python 3.10+, ffmpeg with libass, the Montserrat font (`fc-list | grep Montserrat`).

```bash
pip install -r requirements.txt
./generate.sh configs/reel1_ai_news_motion.json   # Reel 1, without a character
./generate.sh configs/reel2_byte_character.json   # Reel 2, with a character
./generate.sh configs/reel3_tara_host.json        # Reel 3, human host (downloads the Kokoro voice model)
```

The finished file is written to `build/<reel name>/out/<reel name>.mp4`.

To make a new Reel, copy a config, change the scenes (line, kicker, headline, voice-line and clip URLs) and run it.
The two caption styles are defined in `STYLES` at the top of `pipeline/assemble_reel.py`.

## Time and cost per video

| Reel | Generation cost | Wall-clock time (agent) | Render time |
|---|---|---|---|
| 1 — no character, 6 scenes | ~50 Higgsfield credits (6 clips = 45, 6 voice lines ≈ 5) | ~25 min | ~60 s |
| 2 — character, 2 scenes | ~21 credits (2 stills = 3, 2 voice lines ≈ 2, 2 clips = 16) | ~12 min | ~45 s |
| 3 — human host | ~0.1 credits (portrait only); voice and edit are open-source | ~15 min | ~40 s |

Grok Video 1.5 Lite costs 1 credit per second of 720p video; Seedance 2.5 would cost 70 credits per 10 s clip.

## Notes and limitations

- **Rendering engine:** the brief names HyperFrames; these Reels were assembled with ffmpeg + ASS subtitles.
  The scene/timing data in `configs/` maps directly onto HyperFrames scenes if a HyperFrames render is required.
- **Reel 3 lip-sync:** Tara is a still portrait with camera motion, so her lips do not move. For real lip-sync,
  render her portrait + script in HeyGen (Avatar IV) or Hedra and swap the talking clip in.
- **Lengths:** Reels 2 and 3 are shorter than 30 s because of the credit budget; add scenes to the configs to extend them.
- **Characters:** Byte and Tara are original, fictional characters generated for this project.
- **News accuracy:** stories reflect reports from Dec 1–7, 2026; sources are listed in `docs/post_captions.md`.
