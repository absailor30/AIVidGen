# Pipeline checkpoint — 2026-10-24

A snapshot of how Twisty! StoryVault runs, why it is set up this way, and what
is still open. Update this in place rather than adding dated copies.

## Lanes

| Lane | Cadence | Destinations | Scheduler |
|---|---|---|---|
| `short` | 1x daily (from 2026-11-26) | YouTube + Instagram | 15:45 UTC (21:15 IST). The Worker still fires 12:45 / 17:45 / 19:45; `.github/skip_slots` turns those into no-ops |
| `cartoon` | paused (2026-11-02) | YouTube + Instagram | none: `.github/cartoon_slots` is empty. Since the hook fix cartoons had median 43 views vs 68 for stock (15 vs 43 videos) and 43% vs 48% average viewed |
| `long` (generate) | paused with the render (scheduled run writes nothing while `.github/pause_long` exists) | Supabase queue | GitHub cron, `0 13 * * *` |
| `long` (render) | **paused** (2026-11-02) while `.github/pause_long` exists; otherwise every other day | YouTube only | Cloudflare Worker, `30 21 * * *` (03:00 IST) fires nightly; the `gate` job in `story_render_long.yml` skips odd UTC epoch-days. A manual run with `force` always posts |
| `trial` | paused | Instagram trial Reels | none: the account was below the follower minimum |
| `illustrated` | manual | YouTube (unlisted) | none, experiment |
| metrics | 1x daily | Supabase | GitHub cron, `30 2 * * *` |
| IG token refresh | weekly | Supabase | GitHub cron, `0 1 * * 1` |

Slot times are set in the Cloudflare dashboard (the Worker's Cron Triggers),
moved to the IST evening on 2026-10-06 from Instagram's audience insights. The
long-form cron must stay in `LONG_CRONS` in `cloudflare_worker.js`.

### The cartoon lane

A Short drawn instead of filmed: each beat of the story becomes an animated
scene (setting, cast with expressions, phone / call / document props) with
word-synced captions, rendered by HyperFrames (headless Chrome + ffmpeg) in
`cartoon_render.py` + `cartoon/template.html`. Groq storyboards each story;
a keyword plan takes over when Groq is out of quota. Narration is Jenny at
1.4x, music levelled like the stock lane and scaled by 0.9.

- It draws from the regular `short` queue and records `variant = cartoon` in
  `story_state`, so its numbers can be compared with stock footage.
- `.github/cartoon_slots` decides which Worker slots it takes: `*T17` means the
  17:45 UTC slot every day; a dated line (`2026-10-10T19`) takes one slot once.
- `story_render.yml` takes `variant` and `dry_run` inputs. A dry run renders,
  posts nothing, returns the story to the queue, attaches the video to the run,
  and pushes it to the `previews` branch.
- **Sound pass (2026-11-02), `cartoon_audio.py`.** Rules from
  github.com/lemomo-ai/lemo-opuscar: synthesised sound effects on screen
  actions (phone buzz, call ring, paper slap, scene whoosh, a low hit on the
  hook and the twist), 0.8 s of silence before the twist beat and 0.5 s before
  the last beat with the music dipped under them, voice compressed and held
  >= 10 dB over the music, two-pass loudnorm to -14 LUFS. Only previewed by a
  dry run; the lane is paused, so it posts nothing until a slot is handed back.
- **A cloned voice was tried and rejected** (2026-10-10). Chatterbox (MIT)
  cloned the owner's voice from a sample in the private bucket
  (`rendered-videos/voice/`), but the result was judged far worse than Jenny.
  `voice_clone.py` and `voice_test.yml` remain on main, unused.

**Long-form generation is a separate workflow from long-form rendering**, and
that separation is load-bearing. They shared a slot until run #14, which found
an empty queue, tried to generate inline, and was rate-limited by Groq — a long
story is 17 sequential calls, the heaviest thing on the free tier. Nothing
posted. Now `story_generate_long.yml` fills a buffer of 3 about six hours
ahead, and the render's own top-up step is `continue-on-error` so a 429 in that
fallback can never take down a render that has a story waiting.

## How content is chosen

Themes are weighted by **median views at day 3** — reach, not retention — in
`THEME_WEIGHTS` in `generate_stories_cloud.py`.

An earlier version ranked on average view percentage. The two measures turned
out to be nearly unrelated: Career Sabotage retains best of everything and
reaches almost fewest people. Weighting on retention demoted Marriage &
Infidelity, which is second on reach, and channel-wide daily views fell from
~1750 to ~550 before matched-age data showed what had happened. Re-derive the
weights from `story_metrics` periodically rather than trusting them
indefinitely; medians, not means, because single videos go viral and drag a
mean badly.

Day-3 views are the fair comparison because raw view counts are dominated by
how recently a video was posted — anything older than ~5 days barely moves.

## Things that are true and easy to forget

- **A green run proves the whole Google credential chain.** The access token in
  `GOOGLE_TOKEN_PICKLE_B64` expires hourly, so every run refreshes against the
  live OAuth client before it can upload.
- **`GOOGLE_CLIENT_SECRET_JSON` is read by no code.** It is passed by two
  workflows and referenced in one docstring. Deleting it breaks nothing.
- **The Instagram token lives in Supabase**, in `ig_token`, refreshed weekly.
  The `IG_ACCESS_TOKEN` secret is only the seed for the first refresh and the
  way back in if the stored one ever lapses. Instagram tokens cannot be
  refreshed once expired, which is why the job runs weekly rather than monthly.
- **YouTube can drop an upload mid-transfer** with `410 Gone` (run #361). The
  upload now restarts with a fresh session up to 3 times on 404/410/429/5xx;
  nothing publishes until an upload completes, so a retry cannot double-post.
- **Music is levelled per track** to -32 LUFS (`_pick_bgm`); "too loud" was
  one track being much hotter than the rest, not the overall volume.
- **Groq's free tier is 200k tokens a day** and a busy day uses nearly all of
  it. Generation fails fast on a daily-quota 429 and the render still posts
  from the queue; a cartoon storyboard falls back to the keyword plan.
- **Groq 429s now wait, and say why.** The backoff honours a reported reset up
  to 120s over 6 attempts (it used to clip every wait to 30s, which could not
  ride out a per-minute token cap), and each retry logs Groq's response body.
  A per-minute limit and an exhausted daily quota are both a bare `429` and
  need opposite responses; the body is the only thing that tells them apart.
- **Failures that are not failures.** A run can exit non-zero with the video
  already live on YouTube — that is deliberate, so an Instagram or bookkeeping
  problem cannot pass silently. Read the log before assuming nothing posted.

## Theme experiment (2026-10-24 to 2026-11-23)

Four new themes (Neighbour & Roommate Conflicts, Family Money & Borrowed Cash,
Bridesmaid & Wedding Party Drama, Holiday Dinner Blow-Up) run at weight 2 each,
8 of 20, in shorts and long-form alike. **Do not change `THEME_WEIGHTS` before
the review**: moving them mid-run is what makes the comparison unreadable. At
the review, compare median day-3 views and subs per 1k views by theme from
`story_metrics` (shorts: about 12 videos per new theme; long-form: about 3, so
long-form is a quality check only), then cut the losers and re-weight.
Confounders to remember: thumbnails went live on long-form 2026-10-23, the
cartoon lane runs daily, and the hook change merged 2026-10-15.

## Added since 2026-10-11

- **Subscriber and audience tracking.** `collect_metrics.py` records per-video
  `subscribers_gained/lost/shares` in `story_metrics` and fills
  `channel_breakdown` (daily, traffic source, subscribed status, country, each
  split Shorts vs long-form, last 28 days). First read: ~1.2% of Shorts views
  come from subscribers; Shorts views are almost all the Shorts feed; long-form
  gets almost no search or channel-page views. Shorts ~1.0 subs per 1k views,
  long-form ~3.4; US ~65% of audience.
- **Long-form thumbnails.** `thumbnail.py` takes the sharpest of 12 frames from
  the finished video (8-60% in), darkens the bottom and adds 3-5 words of
  story-based text (Groq, falls back to title words). `upload_to_youtube`
  sets it for the `long` variant only, best effort (log line "Thumbnail not
  set" if the channel is not phone-verified). **Not yet seen on a real upload**;
  check the first 21:30 UTC long-form after 2026-10-23.
- **Audit (2026-10-23).** Long-form is the critical failure (median 13 views,
  60% leave in the first 10%). Shorts reach has plateaued, CTAs are ineffective,
  cartoons lose viewers early (hook change merged 2026-10-15). Re-audit
  cartoon vs stock once there is a week of data after the hook change.
- **Decided against:** AI cute-animal videos (saturated, low subscriber
  conversion, policy risk, muddles the channel's audience signal).

## The character film (not built, planned)

Goal: a character-driven "movie", 10 min now and 1 hour later, with the owner's
own characters (Maya, Vanessa, Daniel, Leo have images; a 16-person cast is
planned), a distinct voice per character, no narrator, rendered on RunPod with
open models. `film/the-will-part-2.md` is a full Part 2 script, 34-shot list
with prompts, TTS script and RunPod order of work.
- **"The Will" was invented by Claude on 2026-10-15** (Daniel reads his will,
  Vanessa goes after the firm, Maya and Leo find a forged page). It is not a
  channel story. **Part 1 does not exist yet**; Part 2 assumes the recap in its
  section 1. "The Pitch He Stole" (Short, 2026-10-05) is a different, workplace
  story. Open question for the owner: rebuild Part 2 around the pitch story, or
  write a proper Part 1 of "The Will".
- Open-model route found by research: voice design (MOSS-VoiceGenerator or
  Qwen3-TTS VoiceDesign) -> MOSS-TTSD dialogue -> LongCat-Video-Avatar /
  InfiniteTalk talking video; Wan 2.2 for non-dialogue shots; Qwen-Image-Edit
  for stills; SeedVR2 upscale. Models make 5-15 s clips, at most 2 speakers per
  shot, so cut shot/reverse-shot. MiniMax-H3 is unusable (licence excludes
  US/EU/UK/Korea); JoyAI-Echo is non-commercial.
- Flow (Google) works for the owner (Omni 15 credits per 10 s; 1,000 monthly +
  50 daily credits). Suggested Chapter 1 in Flow with ~500 credits, as 3-4
  chapters over a month, to test whether viewers stay.
- The owner made a Short, "The Stolen pitch" (AI-labelled, realistic woman in a
  yellow jacket), outside this repo's pipeline; the model and workflow behind
  it are unknown to Claude.
- Idea under review: github.com/lemomo-ai/lemo-opuscar (MIT, film styles made
  in code, tuned for Claude Opus 5.5, Kokoro TTS). Possibly useful for cartoon
  pacing/sound and a new long-form look; not for lip-synced character dialogue.
  Only its README was read; next step was to read `DIRECTOR.md` and
  `TECHNIQUE.md` and borrow what helps.

## Theme review (2026-11-26)

The 30-day experiment ended: weights in `THEME_WEIGHTS` were re-derived from
median day-3 views (In-Law 3, Bridesmaid 3, Holiday Dinner 2, Wedding 2,
Marriage / Friendship / Family Money / Neighbour 1). Career Sabotage, Family
Inheritance and Sibling Rivalry were cut (lowest reach, no subscribers).
Same day the owner cut to the top three only (In-Law 3, Bridesmaid 3,
Holiday Dinner 2) and to one Short a day. Re-check around 2026-12-26. Recipe Clause ep1 parts ended at 21/24/22/19/35
views: viewers came back, but reach is a fraction of a stock Short.

## AI-only stories: The Last Chair, 3 parts (2026-11-26 to 2026-11-30)

Owner wants every story fully AI-made (no stock footage): we write it, clips are
generated on RunPod, stitched and posted. No Flow or Grok. Pilot #1 "The Last
Chair" (In-Law, Thanksgiving) ran as a 3-part series:

| Part | YouTube | Instagram | Notes |
|---|---|---|---|
| 1 | https://youtube.com/shorts/fiQFrs9n-dc | Reel 18100854107682333 | text-only clips; owner: "ruined" (delivery) |
| 2 | https://youtube.com/shorts/z6RrmKm_2aY | reposted with end card | first frames from Qwen stills |
| 3 (finale) | https://youtube.com/shorts/ytw8kUe1rCA, public 2026-11-30 15:15 UTC | scheduled task in this session posts it 2026-11-30 15:15 UTC | if it did not post, dispatch publish_episode.yml (source_ref previews, video episodes/the_last_chair_p3/part1.mp4, kit episodes/the_last_chair_p3_kit.json) |

Scripts and prompts: `experiments/ai_story/the_last_chair.md`, `the_last_chair_part2.md`,
`the_last_chair_part3.md`, run job lists `jobs_the_last_chair*.json`. All clips,
stills, cuts and posted mp4s are on branch `previews` (same paths).

**Pipeline that works (one RTX PRO 6000 96 GB, ~$2.69/h, ~$2.50-3 per part with setup):**
1. Cast photos: `experiments/ai_story/refs/cast/` (owner's studio refs: eleanor/priya/ethan
   _34, expressions, _back). Owner does not want new character images invented.
2. First-frame stills: Qwen-Image-Edit-2509 + Lightning 8-step LoRA
   (`experiments/ai_story/qwen_stills.py`, jobs `qwen_stills_jobs.json`): image 1 = speaker
   photo, image 2 = listener back view; ~9 s/still on the PRO 6000. Resize condition images
   to 384x384 area before encode_prompt (else it ignores the photos). The model keeps the
   speaker small; crop 72% width toward the listener side (crop3 logic in the job notes).
   Owner rejected hand-made composites ("pasted", "randomly darkened").
3. Clips: MiniMax-H3 + Turbo LoRA (`experiments/ai_story/run_h3.py`), 768x1344, 6 steps,
   ~70 s per 5 s clip. Prompt starts "Keep this exact framing, faces and lighting from the
   first frame."; narration goes in the prompt as voice-over (matches voices).
   Needs torch 2.11 cu130, diffusers @665f578, and
   LD_LIBRARY_PATH=.../nvidia/cu13/lib (else nvrtc builtins error). Duration 5-15 s only.
4. Finish: concat, -14 LUFS, 1.3x (setpts + atempo), ASS captions in 4-word chunks in the
   bottom third, scale to 1080x1920, end card (CTA for next part), thumbnail.
5. Post: post_episode_parts.yml (manifest `episodes/the_last_chair_p*.json`, supports
   "thumbnail" on upload and "set_thumbnails" for existing videos) and
   publish_episode.yml for Instagram (no scheduling in the IG API).

**Pod control:** key-protected command server on port 8888 via dockerArgs (owner approved).
RunPod GraphQL works with the "Runpod API" secret. Do not edit owner's old pods without
asking. 2x A40 fails (100 GB RAM cap). Pods' RAM caps: A6000 50 GB, PRO 6000 188 GB.
HF ZeroGPU Spaces were unusable from scripts (anonymous quota, server TypeErrors).

**Spend:** RunPod ~$11 across the three parts and tests; balance $3.18 on 2026-11-28 (top
up before the next story). All pods from this work terminated, disks deleted.

**Next:** watch retention on the 3 parts; next story next week. Delivery is the weak spot:
consider TTS per line + audio-driven lip-sync instead of the model's own voices.

## Character episodes as Shorts (2026-11-03)

"The Recipe Clause" episode 1 (made in another session on RunPod; source on
branch `claude/short-story-tier-4-aividgen-6ow70v`,
`experiments/character_video/`) was posted whole as a 5:16 Short-format video
and got single-digit views. It is re-cut into five ~1 min parts (cuts at
dialogue pauses, "PART n/5" label for 4 s, "PART n+1 TOMORROW" for the last
3 s), stored on the `previews` branch under `episodes/recipe_clause_ep1/`, and
uploaded by `post_episode_parts.yml` with manifest
`episodes/recipe_clause_ep1.json`: one part public per day at 14:15 UTC from
2026-11-04. This runs alongside the four daily Shorts.

## Open items

- Compare the `cartoon` and `short` lanes in `story_metrics` (hook change merged
  2026-10-15) and the hook/CTA experiment arms.
- Theme experiment review is scheduled for 2026-11-26 (see above).
- Long-form is ~11.3 min from 2026-11-02 (owner wants every one over 10:15):
  body beats split in thirds, total gated at 2150-2650 words. First new story
  generated fine: 2433 words, ~11.9 min. The two old ~9.4 min stories (ids
  430, 436) are extended in place with `story_generate_long.yml` input
  `extend_ids` (writes the missing middle thirds) and re-queued.
- **Auto long-form paused 2026-11-02.** 25 videos in 30 days, median 10 views,
  ~27% viewed; home-feed viewers leave in ~15 s. Test instead: compilations of
  the best Shorts (`build_compilation.py`, `story_generate_long.yml` input
  `compilation`), ~7 stories of one theme, best story last, chapters in the
  description, theme `Compilation` in story_state so it stays out of the theme
  experiment. Post by hand: `story_render_long.yml` with `force` and
  `theme=Compilation` (an empty `theme` claims the oldest queued story).
- Pin `openai/gpt-oss-120b` via `/model` on the Telegram bot if not done.
- Re-enable the `trial` lane once Instagram allows trial Reels on the account.
- Delete the `previews` branch (it held a cloned-voice sample) and, if unused,
  the voice sample in `rendered-videos/voice/`.
- Drop the dead `GOOGLE_CLIENT_SECRET_JSON` references from both workflows.
- Point the image provider at a router once its API shape is known. Keep
  Pollinations as the keyless fallback, and parallelise the frame fetches —
  they are currently sequential, which is most of the illustrated lane's
  runtime.
- The illustrated lane has no schedule and posts unlisted. Give it a cron only
  once the look has been judged and its `story_metrics` rows can be compared
  against the short lane.

## QC, per-scene regenerate, storyboard (2026-11-29)

`experiments/ai_story/episode_tools.py`:
- `qc VIDEO [--script jobs.json]`: format, A/V sync, -14 LUFS, true peak, dead
  air, black frames, and a Whisper (faster-whisper) word diff against the quoted
  lines in the script. Exits 1 on a hard failure. The Last Chair p3 passes (96%
  word match; true peak -0.6 dBTP is a warning).
- `regen JOBS --ids X [--prompt ...] [--seed N]`: writes a jobs file with only
  those scenes, new seed, `force: true` (run_h3.py now skips its cache for
  those), and updates the master jobs file.
- `stitch JOBS --clips DIR --out final.mp4`: concat in jobs order, 1080x1920,
  loudnorm -14.
- `storyboard JOBS --stills DIR`: HTML contact sheet of first-frame stills for
  approval before any clip is rendered.
