"""speak.py <voiceover.json> [句子 id ...]：把旁白錄成 voice/<id>.wav（未套用停頓）。"""
import asyncio, json, os, subprocess, sys
from pathlib import Path

HOME = Path(os.environ.get("VOICEOVER_HOME", Path.home() / ".cache/video-voiceover"))
STYLE = "像在跟同事聊自己的工作經驗，語氣輕鬆自然，不像播音員。語速稍快，句子連貫，每個字都咬字清楚，聲音低沉平穩。"


async def edge(lines, voice, out):
    import edge_tts
    failed = []
    for l in lines:
        mp3 = out / f"{l['id']}.mp3"
        for attempt in range(2):  # 服務偶爾斷線；再試一次就好，不要一直打
            try:
                job = edge_tts.Communicate(l.get("say", l["text"]), voice["name"], rate=l.get("rate", voice.get("rate", "+0%")))
                await asyncio.wait_for(job.save(str(mp3)), 30)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, out / f"{l['id']}.wav"], check=True)
                print("ok", l["id"], flush=True)
                break
            except Exception as e:
                if attempt:
                    failed.append(l["id"])
                    print("失敗", l["id"], type(e).__name__, flush=True)
                await asyncio.sleep(2)
            finally:
                mp3.unlink(missing_ok=True)
    return failed


def qwen(lines, voice, out):
    import soundfile, torch
    from qwen_tts import Qwen3TTSModel
    torch.set_num_threads(min(8, os.cpu_count() or 4))
    model = Qwen3TTSModel.from_pretrained(str(HOME / "models/qwen"), device_map="cpu", dtype=torch.float32)
    for l in lines:
        torch.manual_seed(l.get("seed", voice.get("seed", 1)))
        w, rate = model.generate_custom_voice(text=l.get("say", l["text"]), language="Chinese", speaker=voice.get("name", "Uncle_Fu"),
                                              instruct=voice.get("style", STYLE), max_new_tokens=250)
        soundfile.write(out / f"{l['id']}.wav", w[0], rate)
        print("ok", l["id"], flush=True)
    return []


def main():
    sys.stdout.reconfigure(encoding="utf8")
    path = Path(sys.argv[1])
    cfg = json.loads(path.read_text("utf8"))
    want = sys.argv[2:]
    unknown = set(want) - {l["id"] for l in cfg["lines"]}
    if unknown:
        sys.exit(f"設定檔沒有這些句子：{sorted(unknown)}")
    lines = [l for l in cfg["lines"] if not want or l["id"] in want]
    out = path.parent / "voice"
    out.mkdir(exist_ok=True)
    voice = cfg["voice"]
    if voice["engine"] == "qwen":
        exe = next((p for p in (HOME / "venv-qwen/Scripts/python.exe", HOME / "venv-qwen/bin/python") if p.exists()), None)
        if exe is None:
            sys.exit("還沒安裝離線男聲：bash setup.sh qwen")
        if (HOME / "venv-qwen").resolve() != Path(sys.prefix).resolve():
            sys.exit(subprocess.run([exe, "-X", "utf8", __file__, *sys.argv[1:]]).returncode)
        failed = qwen(lines, voice, out)
    elif voice["engine"] == "edge":
        failed = asyncio.run(edge(lines, voice, out))
    else:
        sys.exit("voice.engine 要是 edge 或 qwen")
    if failed:
        sys.exit(f"沒有錄成：{failed}")


main()
