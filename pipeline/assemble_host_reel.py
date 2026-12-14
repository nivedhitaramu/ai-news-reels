#!/usr/bin/env python3
"""Zero-credit "human host" Reel: one presenter portrait + open-source voice.

Kokoro (open-source TTS) voices the script, Whisper times each word, and ffmpeg
adds a slow push-in, name bar, headline bars, animated stat cards, flashes on
cuts, a progress bar and word-by-word captions. The host's lips do not move:
for real lip-sync, render the talking clip in HeyGen / Hedra and use it instead.

Needs:  pip install kokoro-onnx soundfile faster-whisper
        kokoro-v1.0.onnx + voices-v1.0.bin from
        https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0
Usage:  python pipeline/assemble_host_reel.py configs/reel3_tara_host.json
"""
import json, os, re, subprocess, sys

GAP = 0.3


def sh(c):
    return subprocess.run(c, shell=True, check=True, capture_output=True, text=True).stdout


def ts(t):
    return f"0:{int(t // 60):02d}:{t % 60:05.2f}"


def main(cfg_path):
    cfg = json.load(open(cfg_path))
    model_dir = os.path.abspath(cfg.get("kokoro_dir", "models"))
    work = os.path.join("build", cfg["name"])
    os.makedirs(work, exist_ok=True)
    os.chdir(work)
    if not os.path.exists("host.png"):
        sh(f"curl -sfL --retry 3 '{cfg['portrait']}' -o host.png")

    # 1. voice
    import numpy as np, soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro(f"{model_dir}/kokoro-v1.0.onnx", f"{model_dir}/voices-v1.0.bin")
    lens = []
    for i, line in enumerate(cfg["lines"]):
        a, sr = k.create(line["say"], voice=cfg["voice"], speed=cfg.get("speed", 1.1), lang="en-us")
        a = np.concatenate([a, np.zeros(int(sr * GAP), dtype=a.dtype)])
        sf.write(f"l{i}.wav", a, sr)
        lens.append(len(a) / sr)
    lens[-1] += 0.6
    with open("l.txt", "w") as f:
        f.writelines(f"file 'l{i}.wav'\n" for i in range(len(lens)))
    sh("ffmpeg -v error -y -f concat -safe 0 -i l.txt -af apad=pad_dur=0.6,loudnorm=I=-14:TP=-1.5 -ar 44100 full.wav")
    T = sum(lens)
    st = [sum(lens[:i]) for i in range(len(lens))]

    # 2. word timing: Whisper if its word count matches the script, else proportional
    from faster_whisper import WhisperModel
    m = WhisperModel("small.en", device="cpu", compute_type="int8")
    words = []
    for i, line in enumerate(cfg["lines"]):
        show = line.get("show", line["say"]).split()
        segs, _ = m.transcribe(f"l{i}.wav", word_timestamps=True)
        ww = [w for sg in segs for w in sg.words if w.word.strip()]
        if len(ww) == len(show):
            words += [(st[i] + w.start, st[i] + w.end, t) for w, t in zip(ww, show)]
        else:
            end = lens[i] - GAP - (0.6 if i == len(lens) - 1 else 0) - 0.05
            wts = [len(re.sub(r"[^A-Za-z0-9]", "", t)) + 2 for t in show]
            c = 0.05
            for t, wt in zip(show, wts):
                d = (end - 0.05) * wt / sum(wts)
                words.append((st[i] + c, st[i] + c + d, t))
                c += d

    # 3. captions + stat cards (ASS)
    ass = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "", "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
           "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
           "MarginL, MarginR, MarginV, Encoding",
           "Style: Cap,Montserrat,84,&H00FFFFFF,&H00FFFFFF,&H00400A30,&H96000000,-1,0,0,0,100,100,0,0,1,8,4,2,80,80,300,1",
           "Style: Stat,Montserrat,190,&H00FFFFFF,&H00FFFFFF,&H00D62BFF,&H00000000,-1,0,0,0,100,100,0,0,1,10,0,7,0,0,0,1",
           "Style: StatL,Montserrat,58,&H003DC8FF,&H00FFFFFF,&H00400A30,&H00000000,-1,0,0,0,100,100,2,0,1,6,0,7,0,0,0,1",
           "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    chunks, cur = [], []
    for w in words:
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
            txt = " ".join(("{\\c&H00FFE522&\\fscx108\\fscy108}" + x[2].upper() + "{\\c&HFFFFFF&\\fscx100\\fscy100}")
                           if j == wi else x[2].upper() for j, x in enumerate(ch))
            ass.append(f"Dialogue: 0,{ts(w[0])},{ts(en)},Cap,,0,0,0,,{txt}")
    for s in cfg["stats"]:
        i = s["line"]
        a, b = st[i] + s.get("delay", 0.6), st[i] + lens[i] - 0.2
        ass.append(f"Dialogue: 1,{ts(a)},{ts(b)},Stat,,0,0,0,,{{\\move(-500,1020,70,1020,0,280)\\fad(0,200)}}{s['big']}")
        ass.append(f"Dialogue: 1,{ts(a + 0.15)},{ts(b)},StatL,,0,0,0,,{{\\move(-500,1240,80,1240,0,280)\\fad(0,200)}}{s['label']}")
    open("caps.ass", "w").write("\n".join(ass) + "\n")

    # 4. graphics + render
    font = sh("fc-match -f '%{file}' 'Montserrat:extrabold'")
    nf = int(T * 30)
    chain = (f"[0:v]scale=2160:-2,zoompan=z='1.0+0.10*on/({nf})':x='iw/2-(iw/zoom/2)':"
             f"y='ih*0.30-(ih/zoom*0.30)':d={nf + 1}:s=1080x1920:fps=30,setsar=1,"
             "drawbox=x=0:y=0:w=iw:h=500:color=0x14002A@0.35:t=fill")
    for j, h in enumerate(cfg["heads"]):
        a = st[h["line"]]
        b = a + lens[h["line"]]
        open(f"k{j}.txt", "w").write(h["kicker"])
        open(f"h{j}.txt", "w").write(h["head"])
        en = f"enable='between(t,{a:.2f},{b:.2f})'"
        chain += (f",drawtext=fontfile='{font}':textfile=k{j}.txt:fontsize=44:fontcolor=0xFFC83D:x=(w-tw)/2:y=240:{en}"
                  f",drawtext=fontfile='{font}':textfile=h{j}.txt:fontsize=72:fontcolor=white:box=1:"
                  f"boxcolor=0xE020C8:boxborderw=22:x=(w-tw)/2:y=320:{en}")
    open("name.txt", "w").write(cfg["name_bar"])
    open("role.txt", "w").write(cfg["role_bar"])
    chain += (f",drawtext=fontfile='{font}':textfile=name.txt:fontsize=56:fontcolor=white:box=1:boxcolor=0xE020C8:"
              f"boxborderw=18:x='min(70,-700+2600*t)':y=1270:enable='lt(t,{lens[0]:.2f})'"
              f",drawtext=fontfile='{font}':textfile=role.txt:fontsize=38:fontcolor=0x14002A:box=1:boxcolor=0x22E5FF:"
              f"boxborderw=14:x='min(70,-700+2400*t)':y=1365:enable='lt(t,{lens[0]:.2f})'")
    for b in st[1:]:
        chain += f",drawbox=x=0:y=0:w=iw:h=ih:color=white@0.55:t=fill:enable='between(t,{b:.2f},{b + 0.08:.2f})'"
    fc = [chain + "[v1]", f"color=c=0x22E5FF:s=1080x14:r=30:d={T:.3f}[bar]",
          f"[v1][bar]overlay=x='-W+W*t/{T:.3f}':y=0:shortest=1,ass=caps.ass[out]"]
    open("fc.txt", "w").write(";\n".join(fc))
    os.makedirs("out", exist_ok=True)
    out = f"out/{cfg['name']}.mp4"
    subprocess.run(f"ffmpeg -v error -y -loop 1 -framerate 30 -t {T:.3f} -i host.png -i full.wav "
                   f"-filter_complex_script fc.txt -map '[out]' -map 1:a -c:v libx264 -preset veryfast -crf 19 "
                   f"-pix_fmt yuv420p -c:a aac -b:a 192k -ar 44100 -movflags +faststart -t {T:.3f} out/tmp.mp4",
                   shell=True, check=True)
    os.replace("out/tmp.mp4", out)
    print(json.dumps({"output": os.path.join(work, out), "line_lengths": lens, "total_s": round(T, 2)}))


if __name__ == "__main__":
    main(sys.argv[1])
