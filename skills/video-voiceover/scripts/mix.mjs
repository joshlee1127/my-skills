// mix.mjs <voiceover.json> <輸出.mp4>：套用停頓、把旁白放到時間點、壓低配樂、輸出影片
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';

const [cfgPath, outPath] = process.argv.slice(2);
const stop = (m) => { console.error(m); process.exit(1); };
if (!cfgPath || !outPath) stop('用法：node mix.mjs voiceover.json out.mp4');
const base = dirname(resolve(cfgPath)), cfg = JSON.parse(readFileSync(cfgPath, 'utf8'));
const { duration: D, lines } = cfg, { music = -4, intro = -1, clarity = false } = cfg.mix ?? {};
const picture = resolve(base, cfg.picture), score = resolve(base, cfg.music);
if (resolve(outPath) === picture) stop('輸出檔不能跟原本的畫面檔相同');
for (const f of [picture, score, ...lines.map((l) => join(base, 'voice', l.id + '.wav'))]) if (!existsSync(f)) stop('找不到 ' + f);

const run = (cmd, args) => { const r = spawnSync(cmd, args, { encoding: 'utf8' }); if (r.error || r.status) stop(cmd + ' 失敗：' + (r.error?.message ?? r.stderr.slice(-1500))); return r; };
const ff = (...a) => run('ffmpeg', ['-hide_banner', '-y', ...a]).stderr;
const seconds = (f) => Number(run('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]).stdout);
const loud = (f, pre = '') => { const t = ff('-i', f, '-vn', '-af', pre + 'ebur128=peak=true', '-f', 'null', '-'); const last = (re) => Number([...t.matchAll(re)].pop()?.[1]); return { i: last(/I:\s+(-?[\d.]+) LUFS/g), peak: last(/Peak:\s+(-?[\d.]+) dBFS/g) }; };
const tmp = mkdtempSync(join(tmpdir(), 'voiceover-')), T = (n) => join(tmp, n);
process.on('exit', () => rmSync(tmp, { recursive: true, force: true }));

// 1. 每句：剪掉或插入停頓、去頭尾空白、（男聲）加強清晰度
const trim = 'silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse';
const clear = 'highpass=f=90,equalizer=f=250:t=q:w=1:g=-2.5,equalizer=f=3000:t=q:w=1:g=4,dynaudnorm=f=150:g=7:m=6:p=0.7,acompressor=threshold=-22dB:ratio=3:attack=5:release=90';
const rows = lines.map((l) => {
  const cuts = [...(l.pauses ?? [])].sort((a, b) => a.at - b.at), parts = [];
  let from = 0;
  for (const { at, add } of cuts) { parts.push({ from, to: at, pad: Math.max(0, add) }); from = at + Math.max(0, -add); }
  parts.push({ from, pad: 0 });
  const graph = parts.map((p, i) => `[s${i}]atrim=start=${p.from}${p.to === undefined ? '' : ':end=' + p.to},asetpts=PTS-STARTPTS${p.pad ? ',apad=pad_dur=' + p.pad : ''}[p${i}]`).join(';');
  const f = T(l.id + '.wav'), tempo = l.tempo ?? cfg.voice.tempo ?? 1;
  ff('-i', join(base, 'voice', l.id + '.wav'), '-filter_complex', `[0]aresample=48000,asplit=${parts.length}${parts.map((_, i) => `[s${i}]`).join('')};${graph};${parts.map((_, i) => `[p${i}]`).join('')}concat=n=${parts.length}:v=0:a=1,${trim}${tempo === 1 ? '' : ',atempo=' + tempo}${clarity ? ',' + clear : ''}[o]`, '-map', '[o]', '-ac', '1', f);
  const at = l.start + (l.offset ?? 0.4), len = seconds(f);
  return { id: l.id, f, at, end: at + len, gap: l.end - at - len, gain: -17 - loud(f).i };
});

// 2. 旁白軌
ff(...rows.flatMap((r) => ['-i', r.f]), '-filter_complex', rows.map((r, i) => `[${i}]highpass=f=80,volume=${r.gain.toFixed(2)}dB,acompressor=threshold=-18dB:ratio=2.5:attack=8:release=120:makeup=1.2,afade=t=in:d=0.015,adelay=${Math.round(r.at * 1000)}:all=1[v${i}]`).join(';') + ';' + rows.map((_, i) => `[v${i}]`).join('') + `amix=inputs=${rows.length}:normalize=0,apad=whole_dur=${D},atrim=0:${D}[o]`, '-map', '[o]', '-ac', '1', '-c:a', 'pcm_f32le', T('voice.wav'));

// 3. 配樂：片頭片尾正常音量，旁白期間降低，說話時再自動閃避
const a = lines[0].start - 0.2, b = lines.at(-1).end - 2, dip = intro - music;
const gain = `pow(10,(${intro}-${dip}*clip((t-${a})/1.2,0,1)+${dip}*clip((t-${b})/1.5,0,1))/20)`.replaceAll(',', '\\,');
ff('-i', score, '-i', T('voice.wav'), '-filter_complex', `[0]aresample=48000,apad=whole_dur=${D},atrim=0:${D},volume=${gain}:eval=frame[m];[m][1]sidechaincompress=threshold=0.022:ratio=${clarity ? 3.5 : 3}:attack=40:release=450:knee=4[o]`, '-map', '[o]', '-ac', '2', '-c:a', 'pcm_f32le', T('bed.wav'));

// 4. 合成到 -16 LUFS
ff('-i', T('voice.wav'), '-i', T('bed.wav'), '-filter_complex', '[0]pan=stereo|c0=c0|c1=c0[v];[v][1]amix=inputs=2:normalize=0[o]', '-map', '[o]', '-c:a', 'pcm_f32le', T('pre.wav'));
ff('-i', T('pre.wav'), '-af', `volume=${(-16 - loud(T('pre.wav')).i).toFixed(2)}dB,aresample=192000,alimiter=limit=0.79:level=false:attack=3:release=60,aresample=48000`, '-c:a', 'pcm_s24le', T('mix.wav'));
ff('-i', picture, '-i', T('mix.wav'), '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-t', String(D), '-movflags', '+faststart', resolve(outPath));

for (const r of rows) {
  const w = `atrim=${r.at}:${r.end},`, over = loud(T('voice.wav'), w + 'pan=stereo|c0=c0|c1=c0,').i - loud(T('bed.wav'), w).i;
  console.log(`${r.id}  ${r.at.toFixed(1)}–${r.end.toFixed(1)}s  gap ${r.gap.toFixed(2)}s  over music ${over.toFixed(1)} dB${r.gap < 0.3 ? '  ← 太長' : ''}${over < (clarity ? 13 : 9) ? '  ← 可能被音樂蓋住' : ''}`);
}
const end = loud(resolve(outPath));
console.log(`成品 ${seconds(resolve(outPath)).toFixed(1)}s  ${end.i} LUFS  峰值 ${end.peak} dB`);
