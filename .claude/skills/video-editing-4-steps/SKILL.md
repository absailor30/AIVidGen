---
name: video-editing-4-steps
description: Make a short vertical ad (15-60 s) for the owner's own business, such as the astrology service or a game they launched. Brief, then script, then storyboard, with the owner's approval at each step; then build, QC and deliver. Use when asked for an ad, promo, Reel or Short for a product, service, app or game.
---

# Video editing in 4 steps

Storyboard first, build second. Never render video before the owner approves the storyboard. Stop at every **STOP** and wait.

## Step 0: Brief (STOP)
Ask only for what you don't already have, in one message:
1. The business: name, what it offers, link (store, site or WhatsApp).
2. The audience: country, language, age. The one action wanted after watching (book, download, DM).
3. Assets: logo, brand colours, fonts, photos, **real gameplay footage or screenshots** (games), testimonials.
4. Placement: Shorts, Reels or paid Meta/Google ads; length 15, 30 or 60 s; voiceover language and voice.
5. The one line that makes it different.

Save the answers to `ads/<slug>/brief.md`.

## Step 1: Script, 3 options (STOP)
Write 3 hook-first scripts:
- 0-2 s: the hook (pattern break, question or bold claim).
- Middle: problem → the product → proof.
- Last 3 s: the action and the link or handle on screen.

Each script states its spoken words, its on-screen text and its length. The owner picks one or edits it.

## Step 2: Storyboard (STOP)
- List the scenes in `ads/<slug>/jobs.json` as `[{"id":"S01","seconds":3,"seed":1,"prompt":"..."}]`.
- Make one still per scene. Use real assets where they exist. Use generated stills only for mood or B-roll, never fake product UI.
- Build a review page of the stills, showing each scene's still, length and prompt. If `experiments/ai_story/episode_tools.py` exists, run `python experiments/ai_story/episode_tools.py storyboard ads/<slug>/jobs.json --stills ads/<slug>/stills --out ads/<slug>/storyboard.html`.
- Fix the scenes the owner flags, one at a time. Don't redo the whole board.
- Proceed only on "storyboard approved".

## Step 3: Build
- Voiceover first. It sets the timing. Cut on words.
- Clips: real footage, image-to-video from the approved stills, or HyperFrames/HTML motion graphics for text, logos and UI.
- Captions synced to the words. Brand colours and fonts.
- Text stays inside 9:16 safe margins (1080×1920): out of the top 250 px, the bottom 400 px and the right 120 px.
- Music only from a licence that covers paid ads (YouTube Audio Library is not enough for paid client or brand ads). Pick 3 tracks and let the owner choose (STOP).
- Before anything paid (GPU, credits, API), state the cost and wait for the go-ahead.

## Step 4: QC (must pass before delivery)
- 1080×1920, voice and picture in sync, no black frames, no dead air.
- Loudness −14 LUFS, true peak ≤ −1 dBTP, music 18-20 dB under the voice.
- Transcribe the final video and compare it word by word with the script.
- Spelling, prices, links and the handle are correct; text is readable and nothing is cut off.

`episode_tools.py qc <video> --script <script>` does all of this when the file exists. Otherwise use ffmpeg `ebur128`, `blackdetect`, `silencedetect` and faster-whisper.

## Step 5: Deliver
- Put the outputs in `ads/<slug>/output/`: `ad-v1.mp4`, a cover frame, and caption plus hashtags for each platform.
- Write `report.md`: what was made, the QC results, the music licence, and anything you couldn't verify.
- Fixes: change only the named shots and output `ad-v2`.

## Honesty and policy rules (always)
- **Games:** show real gameplay only. Stores and ad networks reject misleading ads.
- **Astrology:** no guaranteed outcomes ("will fix your marriage", "guaranteed wealth"). No health, financial or legal promises. No fake testimonials or fake reviews. Meta and Google restrict these claims.
- Label AI-generated realistic people when posting (YouTube disclosure). Don't imitate real people or celebrities.

## House rules
When the owner corrects something that should apply to every ad, propose it as a one-line rule. Add it below, with the date, only after they say yes. These rules override everything above.

<!-- rules go here -->
