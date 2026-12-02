// Frames of art/banner.html for art/welcome.gif, through a headless Chromium: no window at all (art/frames.py
// records the same page from a web view window). Time is virtual: the page's clock is advanced exactly one frame
// between pictures, so every frame lands on its time whatever the machine's speed.
//   node art/frames_headless.mjs /path/to/headless_shell art/banner.html OUTDIR 1600 900 12.5 6 0.6
//   (Chromium's headless shell, the page, the page size, frames a second, seconds, zoom)
// then join the frames at the times in OUTDIR/t.txt, as for frames.py (Pillow: save_all, duration from the
// differences, loop=0). Needs Node 22 or later (its built-in WebSocket).
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [shell, src, outdir, w, h, fps, secs, zoomArg] = process.argv.slice(2);
const W = Number(w), H = Number(h), step = 1000 / Number(fps), total = Number(secs) * 1000, zoom = Number(zoomArg || 0.5);
const profile = mkdtempSync(join(tmpdir(), "form-frames-"));
const chrome = spawn(shell, ["--headless", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
  "--remote-debugging-port=0", `--user-data-dir=${profile}`, `--window-size=${W},${H}`, "about:blank"]);

const wsUrl = await new Promise((ok, fail) => {
  let err = "";
  chrome.stderr.on("data", (d) => { err += d; const m = err.match(/DevTools listening on (ws:\/\/\S+)/); if (m) ok(m[1]); });
  chrome.on("exit", (c) => fail(new Error("headless shell exited " + c + "\n" + err)));
});
const port = new URL(wsUrl).port;
const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const ws = new WebSocket(pages.find((p) => p.type === "page").webSocketDebuggerUrl);
await new Promise((ok) => ws.addEventListener("open", ok, { once: true }));
let id = 0;
const waiting = new Map(), events = [];
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && waiting.has(m.id)) { const [ok, fail] = waiting.get(m.id); waiting.delete(m.id); m.error ? fail(new Error(m.error.message)) : ok(m.result); }
  else if (m.method) { for (const l of events.splice(0)) if (!l(m)) events.push(l); }
});
const send = (method, params = {}) => new Promise((ok, fail) => { const i = ++id; waiting.set(i, [ok, fail]); ws.send(JSON.stringify({ id: i, method, params })); });
const once = (name) => new Promise((ok) => events.push((m) => { if (m.method === name) { ok(m); return true } return false }));
// advance the page's clock by `ms` and wait until it has run that far
const advance = async (ms) => { const done = once("Emulation.virtualTimeBudgetExpired"); await send("Emulation.setVirtualTimePolicy", { policy: "pauseIfNetworkFetchesPending", budget: ms }); await done; };

await send("Page.enable");
await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: zoom, mobile: false });
await send("Emulation.setVirtualTimePolicy", { policy: "pause" });
await send("Page.navigate", { url: pathToFileURL(resolve(src)).href });
await advance(600);                                    // the page loads and lays out, as frames.py waits 600 ms
const times = [];
for (let n = 0, t = 0; t <= total; n++, t += step) {
  const shot = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(outdir, `f${String(n).padStart(4, "0")}.png`), Buffer.from(shot.data, "base64"));
  times.push((t / 1000).toFixed(3));
  await advance(step);
}
writeFileSync(join(outdir, "t.txt"), times.join("\n") + "\n");
ws.close();
const gone = new Promise((ok) => chrome.once("exit", ok)); chrome.kill(); await gone;   // then its profile can go
rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
console.log(times.length, "frames");
