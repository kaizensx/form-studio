// A stand-in for the Workers static-assets binding (env.ASSETS): serves dashboard/ from disk by path, as Cloudflare
// does with html_handling = "none". Used by the tests and by test/local.js.
import { readFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url)); // paths, not URLs: a DOM test environment replaces URL

export function fakeAssets(dir = join(HERE, "..", "dashboard")) {
  const seen = [];
  return {
    seen, // the requests it was asked for, so a test can check that no header reached it
    async fetch(request) {
      seen.push(request);
      const name = request.url.replace(/^[a-z]+:\/\/[^/]+\//, "").replace(/[?#].*$/, "");
      if (!/^[a-z0-9.-]+$/.test(name)) return new Response("Not found", { status: 404 });
      try {
        return new Response(await readFile(join(dir, name)), { status: 200 });
      } catch {
        return new Response("Not found", { status: 404 });
      }
    },
  };
}
