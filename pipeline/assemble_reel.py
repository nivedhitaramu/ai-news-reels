#!/usr/bin/env python3
"""Assemble a 1080x1920 Instagram Reel from generated clips + voice lines.

Steps: download assets -> tighten voice pauses -> per-line Whisper word timing
-> word-by-word ASS captions -> one ffmpeg pass (fit each clip to its line,
headline cards, progress bar, captions, loudness-normalised audio).

Usage:  python pipeline/assemble_reel.py configs/reel1_ai_news_motion.json
"""
import json, os, re, subprocess, sys

STYLES = {
    # Reel 1 (no character): dark + orange
    "motion": dict(kicker="0xFF7A2D", box="0xFF5A1F", panel="black@0.35", bar="0xFF5A1F",
                   hl="&H002D7AFF&", cap_size=86, outline="&H00000000", back="&H64000000",
                   ol=7, sh=3, margin_v=560, flash=False),
    # Reel 2 (character): neon magenta / cyan / gold
    "character": dict(kicker="0xFFC83D", box="0xE020C8", panel="0x14002A@0.35", bar="0x22E5FF",
                      hl="&H00FFE522&", cap_size=88, outline="&H00400A30", back="&H96000000",
                      ol=8, sh=4, margin_v=330, flash=True),
}
GAP = 0.25          # silence after each voice line (s)
TAIL = 0.8          # extra hold on the last scene (s)


def sh(c):
    return subprocess.run(c, shell=True, check=True, capture_output=True, text=True).stdout


def dur(f):
    return float(sh(f"ffprobe -v error -show_entries format=duration -of csv=p=0 '{f}'"))


def ts(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def word_timings(m, wav, offset, show, fixes):
    """Whisper word timestamps for one line. If `show` text is given and the word
    counts match, use its spelling; otherwise spread `show` words proportionally."""
    segs, _ = m.transcribe(wav, word_timestamps=True)
    ww = []
    for sg in segs:
        for w in sg.words:
            t = w.word.strip()
            if not t:
                continue
            if ww and t[0] in "-.%,":            # "1 .1" -> "1.1", "GPT -5" -> "GPT-5"
                a, _, p = ww[-1]
                ww[-1] = (a, w.end, p + t)
            else:
                ww.append((w.start, w.end, fixes.get(t.strip(".,!?").lower(), t)))
    if not show:
        return [(offset + a, offset + b, t) for a, b, t in ww]
    words = show.split()
    if len(words) == len(ww):
        return [(offset + a, offset + b, t) for (a, b, _), t in zip(ww, words)]
    end = ww[-1][1] if ww else dur(wav)
    wts = [len(re.sub(r"[^A-Za-z0-9]", "", t)) + 2 for t in words]
    tot, c, out = sum(wts), 0.05, []
    for t, wt in zip(words, wts):
        d = (end - 0.05) * wt / tot
        out.append((offset + c, offset + c + d, t))
        c += d
    return out


def build_ass(words, T, st):
    ass = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "",
           "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
           "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
           "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
           f"Style: Cap,Montserrat,{st['cap_size']},&H00FFFFFF,&H00FFFFFF,{st['outline']},{st['back']},"
           f"-1,0,0,0,100,100,0,0,1,{st['ol']},{st['sh']},2,80,80,{st['margin_v']},1", "",
           "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    chunks, cur = [], []
    for w in words:                      # up to 3 words per caption, break on punctuation
        cur.append(w)
        if len(cur) == 3 or w[2][-1:] in ".,!?":
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    for ci, ch in enumerate(chunks):
        nxt = chunks[ci + 1][0][0] if ci + 1 < len(chunks) else T
        for wi, w in enumerate(ch):
            en = ch[wi + 1][0] if wi + 1 < len(ch) else min(nxt, ch[-1][1] + 0.35)
            parts = []
            for wj, x in enumerate(ch):
                t = x[2].upper().replace("{", "").replace("}", "")
                parts.append("{\\c" + st["hl"] + "\\fscx108\\fscy108}" + t + "{\\c&HFFFFFF&\\fscx100\\fscy100}"
                             if wj == wi else t)
            ass.append(f"Dialogue: 0,{ts(w[0])},{ts(en)},Cap,,0,0,0,,{' '.join(parts)}")
    return "\n".join(ass) + "\n"


def main(cfg_path):
    cfg = json.load(open(cfg_path))
    st = STYLES[cfg.get("style", "motion")]
    work = os.path.join("build", cfg["name"])
    for d in ("vo", "clips", "txt"):
        os.makedirs(os.path.join(work, d), exist_ok=True)
    os.chdir(work)
    scenes = cfg["scenes"]

    # 1. download + tighten voice lines
    for i, s in enumerate(scenes):
        for url, path in ((s["vo"], f"vo/raw{i}.wav"), (s["clip"], f"clips/c{i}.mp4")):
            if not (os.path.exists(path) and os.path.getsize(path)):
                sh(f"curl -sfL --retry 3 '{url}' -o {path}")
        sh(f"ffmpeg -v error -y -i vo/raw{i}.wav -af \"silenceremove=start_periods=1:start_threshold=-45dB,"
           f"silenceremove=stop_periods=-1:stop_duration=0.3:stop_threshold=-45dB,aresample=44100\" -ac 1 vo/v{i}.wav")
        pad = GAP + (TAIL if i == len(scenes) - 1 else 0)
        sh(f"ffmpeg -v error -y -i vo/v{i}.wav -af apad=pad_dur={pad} -t {dur(f'vo/v{i}.wav') + pad:.3f} vo/p{i}.wav")
    lens = [dur(f"vo/p{i}.wav") for i in range(len(scenes))]
    starts = [sum(lens[:i]) for i in range(len(lens))]
    T = sum(lens)
    with open("vo/list.txt", "w") as f:
        f.writelines(f"file 'p{i}.wav'\n" for i in range(len(scenes)))
    sh("ffmpeg -v error -y -f concat -safe 0 -i vo/list.txt -af loudnorm=I=-14:TP=-1.5:LRA=11 -ar 44100 vo/full.wav")

    # 2. captions (per-line transcription is far more reliable than the whole track)
    from faster_whisper import WhisperModel
    m = WhisperModel("small.en", device="cpu", compute_type="int8")
    words = []
    for i, s in enumerate(scenes):
        words += word_timings(m, f"vo/v{i}.wav", starts[i], s.get("show"), cfg.get("fixes", {}))
    json.dump(words, open("words.json", "w"))
    open("caps.ass", "w").write(build_ass(words, T, st))

    # 3. one ffmpeg pass
    font = sh("fc-match -f '%{file}' 'Montserrat:extrabold'")
    fc = []
    for i, L in enumerate(lens):
        open(f"txt/k{i}.txt", "w").write(scenes[i]["kicker"])
        open(f"txt/h{i}.txt", "w").write(scenes[i]["head"])
        k = max(1.0, (L + 0.05) / dur(f"clips/c{i}.mp4"))       # slow a short clip to fit its line
        flash = "fade=t=in:st=0:d=0.35:color=white," if st["flash"] else ""
        fc.append(
            f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,"
            f"setpts={k:.4f}*(PTS-STARTPTS),fps=30,trim=duration={L:.3f},setpts=PTS-STARTPTS,{flash}"
            f"drawbox=x=0:y=0:w=iw:h=520:color={st['panel']}:t=fill,"
            f"drawtext=fontfile='{font}':textfile=txt/k{i}.txt:fontsize=44:fontcolor={st['kicker']}:"
            f"x=(w-tw)/2:y=250:alpha='min(1,t/0.25)',"
            f"drawtext=fontfile='{font}':textfile=txt/h{i}.txt:fontsize=72:fontcolor=white:box=1:"
            f"boxcolor={st['box']}:boxborderw=22:x=(w-tw)/2:y=330:alpha='min(1,t/0.25)'[v{i}]")
    n = len(lens)
    fc.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cat]")
    fc.append(f"color=c={st['bar']}:s=1080x14:r=30:d={T:.3f}[bar]")
    fc.append(f"[cat][bar]overlay=x='-W+W*t/{T:.3f}':y=0:shortest=1,ass=caps.ass[out]")
    open("fc.txt", "w").write(";\n".join(fc))
    os.makedirs("out", exist_ok=True)
    inputs = " ".join(f"-i clips/c{i}.mp4" for i in range(n))
    out = f"out/{cfg['name']}.mp4"
    subprocess.run(
        f"ffmpeg -v error -y {inputs} -i vo/full.wav -filter_complex_script fc.txt -map '[out]' -map {n}:a "
        f"-c:v libx264 -preset veryfast -crf 19 -pix_fmt yuv420p -r 30 -c:a aac -b:a 192k -ar 44100 "
        f"-movflags +faststart -t {T:.3f} out/tmp.mp4", shell=True, check=True)
    os.replace("out/tmp.mp4", out)
    print(json.dumps({"output": os.path.join(work, out), "scene_lengths": lens, "total_s": round(T, 2)}))


if __name__ == "__main__":
    main(sys.argv[1])
