// Run the Worker on this computer to look at the dashboard: node test/local.js [--sample] [--port 8787]
//
// The Worker's own code, on the local D1 stand-in (test/d1.js) and the dashboard files from dashboard/. Nothing is sent
// anywhere. --sample fills the local database with made-up numbers (test/sample.js) so the charts have something to
// draw; without it the dashboard shows its empty states, as the live one does today. The token is "local".
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import worker from "../src/index.js";
import { makeD1 } from "./d1.js";
import { fakeAssets } from "./assets.js";
import { fakeGitHub, fillSample } from "./sample.js";

const args = process.argv.slice(2);
const port = Number(args[args.indexOf("--port") + 1]) || 8787;
// GitHub stays unasked here too: the sample has made-up numbers, the empty run a GitHub that does not answer
const env = { DB: makeD1(), STATS_TOKEN: "local", ASSETS: fakeAssets(), UPSTREAM_FETCH: fakeGitHub({ fail: !args.includes("--sample") }) };
if (args.includes("--sample")) {
  const fx = JSON.parse(await readFile(new URL("./fixtures/signed-pack.json", import.meta.url), "utf8"));
  env.TUNING_SIGNING_KEY = fx.seed; // the test seed: never the real signing key
  await fillSample(env);
}

createServer(async (req, res) => {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  const body = chunks.length ? Buffer.concat(chunks) : undefined;
  const r = await worker.fetch(new Request(`http://localhost:${port}${req.url}`, { method: req.method, headers: req.headers, body: req.method === "GET" || req.method === "HEAD" ? undefined : body }), env);
  res.writeHead(r.status, Object.fromEntries(r.headers));
  res.end(Buffer.from(await r.arrayBuffer()));
}).listen(port, "127.0.0.1", () => {
  console.log(`dashboard: http://localhost:${port}/dashboard/  (token: local${args.includes("--sample") ? ", sample data" : ", empty"})`);
});
