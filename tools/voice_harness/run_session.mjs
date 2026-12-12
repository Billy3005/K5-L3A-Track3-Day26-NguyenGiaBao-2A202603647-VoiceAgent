// Chạy một phiên hỏi đáp bằng giọng nói với voice agent qua trình duyệt thật (Playwright).
//
// Micro: getUserMedia được thay bằng một luồng WebAudio; mỗi câu hỏi là một file WAV
// (VieNeu-TTS, xem make_audio.py) phát vào luồng đó, đi qua WebRTC như giọng người thật.
// Loa: track audio của bot được đưa vào AnalyserNode để biết lúc bot bắt đầu / ngừng nói.
// Câu tiếp theo chỉ phát khi bot đã im lặng >= QUIET_MS, nên không có hai bên nói chồng.
//
//   node run_session.mjs --plan plan.json --audio <dir wav> --out <dir> [--record] [--headed]
//
// plan.json: {"steps": [{"say": "e01"}, {"say": "e05", "interrupt": "x01", "after_ms": 2000},
//                      {"banner": "1. Câu hỏi trong tài liệu"}, {"wait_ms": 1500}]}
// Kết quả: <out>/session.json (thời điểm từng câu, latency phía client), và nếu --record:
// <out>/video/*.webm (hình) + <out>/audio.webm (tiếng mic + bot) để ghép bằng ffmpeg.

import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, a, i, all) => {
    if (a.startsWith("--")) acc.push([a.slice(2), all[i + 1]?.startsWith("--") || all[i + 1] === undefined ? true : all[i + 1]]);
    return acc;
  }, []),
);
const PLAN = JSON.parse(fs.readFileSync(args.plan, "utf8"));
const AUDIO = args.audio;
const OUT = args.out;
const URL = args.url || "http://localhost:7860/client/";
const QUIET_MS = Number(args.quiet_ms || 2200); // bot im lặng bao lâu thì coi là nói xong
const ONSET_TIMEOUT_MS = Number(args.onset_timeout_ms || 20000);
fs.mkdirSync(OUT, { recursive: true });

async function loadPlaywright() {
  try {
    return await import("playwright");
  } catch {
    const fallback = process.env.PLAYWRIGHT_MODULE;
    if (!fallback) throw new Error("Không tìm thấy playwright; đặt PLAYWRIGHT_MODULE=<.../playwright/index.mjs>");
    return await import(pathToFileURL(fallback).href);
  }
}

const INIT = () => {
  const H = (window.__h = { onsets: [], offsets: [], speaking: false, lastLoud: 0, remote: 0 });
  let ctx;
  const ensure = () => {
    if (!ctx) {
      ctx = new AudioContext({ sampleRate: 48000 });
      H.mic = ctx.createMediaStreamDestination();
      H.mix = ctx.createMediaStreamDestination();
    }
    return ctx;
  };
  navigator.mediaDevices.getUserMedia = async () => {
    ensure();
    await ctx.resume();
    return new MediaStream(H.mic.stream.getAudioTracks());
  };
  H.play = async (b64) => {
    ensure();
    await ctx.resume();
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const buf = await ctx.decodeAudioData(bytes.buffer);
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(H.mic);
    src.connect(H.mix);
    const startedAt = Date.now();
    src.start();
    await new Promise((r) => (src.onended = r));
    return { startedAt, endedAt: Date.now(), duration: buf.duration };
  };
  const attach = (stream) => {
    ensure();
    H.remote += 1;
    const node = ctx.createMediaStreamSource(stream);
    const an = ctx.createAnalyser();
    an.fftSize = 1024;
    node.connect(an);
    node.connect(H.mix);
    const data = new Float32Array(an.fftSize);
    setInterval(() => {
      an.getFloatTimeDomainData(data);
      let sum = 0;
      for (const v of data) sum += v * v;
      const rms = Math.sqrt(sum / data.length);
      const now = Date.now();
      if (rms > 0.008) {
        if (!H.speaking) {
          H.speaking = true;
          H.onsets.push(now);
        }
        H.lastLoud = now;
      } else if (H.speaking && now - H.lastLoud > 600) {
        H.speaking = false;
        H.offsets.push(H.lastLoud);
      }
    }, 20);
  };
  const Orig = window.RTCPeerConnection;
  window.RTCPeerConnection = function (...a) {
    const pc = new Orig(...a);
    pc.addEventListener("track", (e) => {
      if (e.track.kind === "audio") attach(new MediaStream([e.track]));
    });
    return pc;
  };
  window.RTCPeerConnection.prototype = Orig.prototype;
  H.startRecording = () => {
    ensure();
    H.chunks = [];
    H.rec = new MediaRecorder(H.mix.stream, { mimeType: "audio/webm;codecs=opus" });
    H.rec.ondataavailable = (e) => e.data.size && H.chunks.push(e.data);
    H.rec.start(500);
    H.recStartedAt = Date.now();
    return H.recStartedAt;
  };
  H.stopRecording = async () => {
    await new Promise((r) => {
      H.rec.onstop = r;
      H.rec.stop();
    });
    const blob = new Blob(H.chunks, { type: "audio/webm" });
    const b = new Uint8Array(await blob.arrayBuffer());
    let s = "";
    for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode(...b.subarray(i, i + 0x8000));
    return btoa(s);
  };
  H.banner = (text) => {
    let el = document.getElementById("__banner");
    if (!el) {
      el = document.createElement("div");
      el.id = "__banner";
      el.style.cssText =
        "position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:99999;" +
        "background:#111827;color:#fff;font:600 22px system-ui;padding:10px 22px;" +
        "border-radius:10px;box-shadow:0 4px 18px rgba(0,0,0,.35);max-width:90vw;text-align:center";
      document.body.appendChild(el);
    }
    el.textContent = text;
    el.style.display = text ? "block" : "none";
  };
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const state = (page) => page.evaluate(() => ({ onsets: __h.onsets.slice(), speaking: __h.speaking, lastLoud: __h.lastLoud }));

async function waitOnsetAfter(page, t0, timeout = ONSET_TIMEOUT_MS) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    const s = await state(page);
    const hit = s.onsets.find((t) => t > t0);
    if (hit) return hit;
    await sleep(50);
  }
  return null;
}

async function waitQuiet(page, quietMs = QUIET_MS, timeout = 60000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    const s = await state(page);
    if (!s.speaking && Date.now() - s.lastLoud >= quietMs) return s.lastLoud;
    await sleep(100);
  }
  return null;
}

const wav = (id) => fs.readFileSync(path.join(AUDIO, `${id}.wav`)).toString("base64");

const { chromium } = await loadPlaywright();
const browser = await chromium.launch({
  headless: !args.headed,
  args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"],
});
const context = await browser.newContext({
  viewport: { width: 1280, height: 720 },
  permissions: ["microphone"],
  ...(args.record ? { recordVideo: { dir: path.join(OUT, "video"), size: { width: 1280, height: 720 } } } : {}),
});
await context.addInitScript(INIT);
const videoStartedAt = Date.now();
const page = await context.newPage();
const log = [];
page.on("console", (m) => m.type() === "error" && log.push(`[console] ${m.text()}`));
await page.goto(URL, { waitUntil: "networkidle" });
await sleep(800);
const session = { url: URL, videoStartedAt, steps: [] };
if (args.record) session.recStartedAt = await page.evaluate(() => __h.startRecording());

// Kết nối: nút Connect của client mẫu Pipecat.
const connect = page.getByRole("button", { name: /connect/i }).first();
await connect.click();
const connectedAt = Date.now();
session.connectedAt = connectedAt;
const greet = await waitOnsetAfter(page, connectedAt, 30000);
session.greetingOnset = greet;
await waitQuiet(page);

for (const step of PLAN.steps) {
  if (step.banner !== undefined) {
    await page.evaluate((t) => __h.banner(t), step.banner);
    continue;
  }
  if (step.wait_ms) {
    await sleep(step.wait_ms);
    continue;
  }
  if (step.say) {
    const played = await page.evaluate((b) => __h.play(b), wav(step.say));
    const rec = { id: step.say, ...played };
    const onset = await waitOnsetAfter(page, played.endedAt);
    rec.botOnset = onset;
    rec.clientLatency = onset ? (onset - played.endedAt) / 1000 : null;
    if (onset && step.interrupt) {
      await sleep(step.after_ms || 2000);
      const cut = await page.evaluate((b) => __h.play(b), wav(step.interrupt));
      rec.interrupt = { id: step.interrupt, ...cut };
      const s = await state(page);
      rec.interrupt.botWasSpeakingAtEnd = s.speaking;
      const onset2 = await waitOnsetAfter(page, cut.endedAt);
      rec.interrupt.botOnset = onset2;
      rec.interrupt.clientLatency = onset2 ? (onset2 - cut.endedAt) / 1000 : null;
    }
    rec.botQuietAt = await waitQuiet(page);
    session.steps.push(rec);
    console.log(`${rec.id}: client latency ${rec.clientLatency ?? "NO RESPONSE"}s` + (rec.interrupt ? ` | interrupt -> ${rec.interrupt.clientLatency}s` : ""));
  }
}

await sleep(1500);
if (args.record) {
  const b64 = await page.evaluate(() => __h.stopRecording());
  fs.writeFileSync(path.join(OUT, "audio.webm"), Buffer.from(b64, "base64"));
}
await page.getByRole("button", { name: /disconnect|end/i }).first().click().catch(() => {});
await sleep(1000);
session.log = log;
fs.writeFileSync(path.join(OUT, "session.json"), JSON.stringify(session, null, 1));
await context.close();
await browser.close();
const lat = session.steps.map((s) => s.clientLatency).filter((x) => x != null);
console.log(`done: ${session.steps.length} steps, client latency mean ${(lat.reduce((a, b) => a + b, 0) / (lat.length || 1)).toFixed(2)}s`);
