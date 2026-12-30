"""check.py <voiceover.json> [成品.mp4]：逐句聽寫，列出長度、停頓和語調起伏。給了成品就檢查含配樂的聲音。"""
import json, os, subprocess, sys
from pathlib import Path
import numpy as np
import sherpa_onnx

HOME = Path(os.environ.get("VOICEOVER_HOME", Path.home() / ".cache/video-voiceover"))
RATE = 16000


def load(path, start=None, end=None):
    cut = [] if start is None else ["-ss", str(start), "-to", str(end)]
    raw = subprocess.run(["ffmpeg", "-v", "error", *cut, "-i", str(path), "-vn", "-ar", str(RATE), "-ac", "1", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def pauses(x):  # 句中超過 0.12 秒的安靜：(開始, 長度)
    n = RATE // 100
    loud = np.where([np.sqrt((x[i:i + n] ** 2).mean()) > 0.01 for i in range(0, len(x) - n, n)])[0]
    return [(round(float(a) / 100 + .01, 2), round(float(b - a - 1) / 100, 2)) for a, b in zip(loud, loud[1:]) if b - a > 12]


def spread(x):  # 音高第 10 到 90 百分位的距離，單位半音
    n, st = RATE // 25, []
    for i in range(0, len(x) - n, n // 2):
        w = x[i:i + n] - x[i:i + n].mean()
        if np.sqrt((w ** 2).mean()) < .02:
            continue
        a = np.correlate(w, w, "full")[n - 1:]
        k = RATE // 400 + a[RATE // 400:RATE // 70].argmax()
        if a[k] > .5 * a[0]:
            st.append(12 * np.log2(RATE / k))
    return round(float(np.percentile(st, 90) - np.percentile(st, 10)), 1) if st else None


def main():
    sys.stdout.reconfigure(encoding="utf8")
    path = Path(sys.argv[1])
    final = sys.argv[2] if len(sys.argv) > 2 else None
    cfg = json.loads(path.read_text("utf8"))
    model = next((HOME / "models").glob("sherpa-onnx-sense-voice*/model.int8.onnx"), None)
    if model is None:
        sys.exit("還沒安裝語音辨識模型：bash setup.sh")
    asr = sherpa_onnx.OfflineRecognizer.from_sense_voice(model=str(model), tokens=str(model.parent / "tokens.txt"), num_threads=4)
    for l in cfg["lines"]:
        x = load(final, l["start"], l["end"]) if final else load(path.parent / "voice" / f"{l['id']}.wav")
        s = asr.create_stream()
        s.accept_waveform(RATE, x)
        asr.decode_stream(s)
        print(f"[{l['id']}]\n  稿子 {l['text']}\n  聽到 {s.result.text}")
        if not final:
            loud = np.where(np.abs(x) > .006)[0]
            took = (loud[-1] - loud[0]) / RATE if len(loud) else 0
            print(f"  長度 {took:.2f}s（場景 {l['end'] - l['start']}s）  spread {spread(x)} 半音  停頓 {pauses(x)}")


main()
