"""QC, per-scene regenerate, stitch and storyboard for AI-only episodes.

    python episode_tools.py qc VIDEO [--script script.txt] [--json out.json]
    python episode_tools.py regen JOBS --ids P3_S04[,P3_S07] [--seed N] [--prompt TEXT] [--out FILE]
    python episode_tools.py stitch JOBS --clips DIR --out final.mp4
    python episode_tools.py storyboard JOBS --stills DIR [--out storyboard.html]

qc exits 1 when a hard check fails, so it can gate publish_episode.yml.
regen writes a jobs file holding only the named scenes, with a new seed and
"force": true so run_h3.py ignores its cached encoding; feed it to run_h3.py or
qwen_stills.py, then stitch again. Nothing else is regenerated.
"""
import argparse, difflib, html, json, os, re, subprocess, sys

# Thresholds (house rules from the QC checklist).
LUFS_TARGET, LUFS_TOL = -14.0, 1.5
TRUE_PEAK_MAX = -1.0
BLACK_MIN_S = 0.25
SILENCE_MIN_S = 2.0
SYNC_TOL_S = 0.3
WORD_MATCH_MIN = 0.90


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(path):
    r = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path])
    if r.returncode:
        sys.exit(f"ffprobe failed: {r.stderr.strip()}")
    return json.loads(r.stdout)


def loudness(path):
    err = run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    summary = err[err.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", summary)
    tp = re.search(r"Peak:\s+(-?[\d.]+) dBFS", summary)
    return (float(i.group(1)) if i else None, float(tp.group(1)) if tp else None)


def black_segments(path):
    err = run(["ffmpeg", "-nostats", "-i", path, "-vf", f"blackdetect=d={BLACK_MIN_S}:pix_th=0.10",
               "-an", "-f", "null", "-"]).stderr
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]


def silences(path):
    err = run(["ffmpeg", "-nostats", "-i", path, "-af", f"silencedetect=n=-45dB:d={SILENCE_MIN_S}",
               "-vn", "-f", "null", "-"]).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return list(zip(starts, ends + [None] * (len(starts) - len(ends))))


def words(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def transcribe(path):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    model = WhisperModel(os.environ.get("WHISPER_MODEL", "base.en"), device="cpu", compute_type="int8")
    import numpy as np  # decode with ffmpeg ourselves: avoids PyAV version clashes
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    segs, _ = model.transcribe(np.frombuffer(pcm, np.int16).astype(np.float32) / 32768, vad_filter=True)
    return " ".join(s.text for s in segs)


def script_text(path):
    """Spoken lines only: quoted dialogue if the file has any, else the whole file."""
    raw = open(path, encoding="utf-8").read()
    if path.endswith(".json"):
        jobs = json.load(open(path))
        raw = " ".join(j.get("prompt", "") for j in jobs)
    quoted = re.findall(r"[\"“]([^\"”]+)[\"”]", raw)
    return " ".join(quoted) if quoted else raw


def cmd_qc(a):
    info = probe(a.video)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    au = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"]["duration"])
    checks = []

    def add(name, ok, detail, hard=True):
        checks.append({"check": name, "ok": ok, "hard": hard, "detail": detail})

    if v:
        w, h = v["width"], v["height"]
        add("format", (w, h) == (1080, 1920), f"{w}x{h}, {v.get('r_frame_rate')} fps, {dur:.1f}s", hard=False)
    else:
        add("format", False, "no video stream")
    if not au:
        add("audio", False, "no audio stream")
    else:
        vd = float(v.get("duration", dur)) if v else dur
        ad = float(au.get("duration", dur))
        add("av_sync", abs(vd - ad) <= SYNC_TOL_S, f"video {vd:.2f}s vs audio {ad:.2f}s")
        i, tp = loudness(a.video)
        add("loudness", i is not None and abs(i - LUFS_TARGET) <= LUFS_TOL,
            f"{i} LUFS (target {LUFS_TARGET} ±{LUFS_TOL})")
        add("true_peak", tp is not None and tp <= TRUE_PEAK_MAX, f"{tp} dBTP (max {TRUE_PEAK_MAX})", hard=False)
        sil = silences(a.video)
        add("dead_air", not sil, ", ".join(f"{s:.1f}-{e if e is None else round(e, 1)}s" for s, e in sil) or "none",
            hard=False)
    blk = black_segments(a.video)
    add("black_frames", not blk, ", ".join(f"{s:.2f}-{e:.2f}s" for s, e in blk) or "none")

    if a.script:
        heard = transcribe(a.video)
        if heard is None:
            add("words", True, "skipped: pip install faster-whisper", hard=False)
        else:
            want, got = words(script_text(a.script)), words(heard)
            sm = difflib.SequenceMatcher(None, want, got, autojunk=False)
            ratio = sm.ratio()
            diffs = [f"{op}: '{' '.join(want[i1:i2])}' -> '{' '.join(got[j1:j2])}'"
                     for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"]
            add("words", ratio >= WORD_MATCH_MIN, f"match {ratio:.0%}; " + ("; ".join(diffs[:12]) or "exact"))

    failed = [c for c in checks if c["hard"] and not c["ok"]]
    for c in checks:
        mark = "PASS" if c["ok"] else ("FAIL" if c["hard"] else "WARN")
        print(f"[{mark}] {c['check']}: {c['detail']}")
    print("QC FAILED" if failed else "QC PASSED")
    if a.json:
        json.dump({"video": a.video, "passed": not failed, "checks": checks}, open(a.json, "w"), indent=1)
    sys.exit(1 if failed else 0)


def cmd_regen(a):
    jobs = json.load(open(a.jobs))
    ids = [x.strip() for x in a.ids.split(",") if x.strip()]
    unknown = set(ids) - {j["id"] for j in jobs}
    if unknown:
        sys.exit(f"unknown scene ids: {', '.join(sorted(unknown))}")
    out = []
    for j in jobs:
        if j["id"] in ids:
            j = dict(j, force=True)
            j["seed"] = a.seed if a.seed is not None else j.get("seed", 7) + 1000
            if a.prompt:
                j["prompt"] = a.prompt
            out.append(j)
    if a.prompt or a.seed is not None or not a.out:
        # Keep the master jobs file in step, so stitch/storyboard and later runs match what was made.
        by_id = {j["id"]: j for j in out}
        json.dump([{k: v for k, v in by_id.get(j["id"], j).items() if k != "force"} for j in jobs],
                  open(a.jobs, "w"), indent=1, ensure_ascii=False)
    path = a.out or a.jobs.replace(".json", f"_regen_{'_'.join(ids)}.json")
    json.dump(out, open(path, "w"), indent=1, ensure_ascii=False)
    print(f"wrote {path} ({len(out)} scene(s)); master {a.jobs} updated with new seed/prompt")
    print(f"next: run it on the pod (run_h3.py or qwen_stills.py), copy the clip(s) back, then stitch")


def cmd_stitch(a):
    jobs = json.load(open(a.jobs))
    clips = [os.path.join(a.clips, f"{j['id']}.mp4") for j in jobs]
    missing = [c for c in clips if not os.path.exists(c)]
    if missing:
        sys.exit("missing clips: " + ", ".join(missing))
    inputs, parts = [], []
    for n, c in enumerate(clips):
        inputs += ["-i", c]
        has_audio = any(s["codec_type"] == "audio" for s in probe(c)["streams"])
        parts.append(f"[{n}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
                     f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2,fps=24,setsar=1[v{n}];")
        if has_audio:
            parts.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo[a{n}];")
        else:
            d = float(probe(c)["format"]["duration"])
            parts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{d}[a{n}];")
    cat = "".join(f"[v{n}][a{n}]" for n in range(len(clips)))
    fc = "".join(parts) + f"{cat}concat=n={len(clips)}:v=1:a=1[v][a0];[a0]loudnorm=I=-14:TP=-1.5:LRA=11[a]"
    r = run(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
             "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", a.out])
    if r.returncode:
        sys.exit(r.stderr[-2000:])
    print(f"wrote {a.out} from {len(clips)} clips; now run: python episode_tools.py qc {a.out}")


def cmd_storyboard(a):
    jobs = json.load(open(a.jobs))
    cards = []
    for n, j in enumerate(jobs, 1):
        img = next((os.path.join(a.stills, j["id"] + e) for e in (".png", ".jpg", ".webp")
                    if os.path.exists(os.path.join(a.stills, j["id"] + e))), None)
        rel = os.path.relpath(img, os.path.dirname(os.path.abspath(a.out))) if img else None
        pic = f'<img src="{html.escape(rel)}" loading="lazy">' if rel else '<div class="ph">no still yet</div>'
        cards.append(f'<figure>{pic}<figcaption><b>{n}. {html.escape(j["id"])}</b> · {j.get("seconds", "?")}s'
                     f' · seed {j.get("seed", "?")}<p>{html.escape(j.get("prompt", ""))}</p></figcaption></figure>')
    total = sum(j.get("seconds", 0) for j in jobs)
    page = f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Storyboard</title><style>
:root{{--bg:#fff;--fg:#111;--mut:#666;--card:#f4f4f4}}
@media (prefers-color-scheme:dark){{:root{{--bg:#111;--fg:#eee;--mut:#999;--card:#1d1d1d}}}}
body{{background:var(--bg);color:var(--fg);font:14px system-ui;margin:0;padding:16px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:16px}}
figure{{margin:0;background:var(--card);border-radius:8px;overflow:hidden}}
img,.ph{{width:100%;aspect-ratio:9/16;object-fit:cover;display:block}}
.ph{{display:grid;place-items:center;color:var(--mut)}}
figcaption{{padding:10px}} p{{color:var(--mut);font-size:12px;max-height:9em;overflow:auto}}
</style><h1>{html.escape(os.path.basename(a.jobs))}</h1>
<p>{len(jobs)} scenes · {total}s total. To fix one: <code>python episode_tools.py regen {html.escape(a.jobs)} --ids ID --prompt "..."</code></p>
<div class="grid">{''.join(cards)}</div>"""
    open(a.out, "w", encoding="utf-8").write(page)
    print(f"wrote {a.out}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    q = sp.add_parser("qc"); q.add_argument("video"); q.add_argument("--script"); q.add_argument("--json")
    r = sp.add_parser("regen"); r.add_argument("jobs"); r.add_argument("--ids", required=True)
    r.add_argument("--seed", type=int); r.add_argument("--prompt"); r.add_argument("--out")
    s = sp.add_parser("stitch"); s.add_argument("jobs"); s.add_argument("--clips", required=True)
    s.add_argument("--out", required=True)
    b = sp.add_parser("storyboard"); b.add_argument("jobs"); b.add_argument("--stills", required=True)
    b.add_argument("--out", default="storyboard.html")
    a = p.parse_args()
    {"qc": cmd_qc, "regen": cmd_regen, "stitch": cmd_stitch, "storyboard": cmd_storyboard}[a.cmd](a)


if __name__ == "__main__":
    main()
