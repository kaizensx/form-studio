// A small stand-in for Cloudflare D1 over Node's built-in SQLite, so the Worker's own SQL runs in the tests (no
// network, no Cloudflare account). It implements what src/index.js uses: prepare().bind().first()/all()/run(), batch().
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { DatabaseSync } from "node:sqlite";

class Stmt {
  constructor(db, sql, args = []) {
    this.db = db;
    this.sql = sql;
    this.args = args;
  }
  bind(...args) {
    return new Stmt(this.db, this.sql, args);
  }
  first() {
    return Promise.resolve(this.db.prepare(this.sql).get(...this.args) ?? null);
  }
  all() {
    return Promise.resolve({ results: this.db.prepare(this.sql).all(...this.args) });
  }
  run() {
    const r = this.db.prepare(this.sql).run(...this.args);
    return Promise.resolve({ meta: { changes: Number(r.changes) } });
  }
}

export function makeD1() {
  const db = new DatabaseSync(":memory:");
  const dir = join(dirname(fileURLToPath(import.meta.url)), "..", "migrations"); // a path: a DOM test environment replaces URL
  for (const m of readdirSync(dir).filter((f) => f.endsWith(".sql")).sort()) db.exec(readFileSync(join(dir, m), "utf8"));
  return {
    raw: db,
    prepare: (sql) => new Stmt(db, sql),
    batch: async (stmts) => {
      db.exec("BEGIN");
      try {
        const out = [];
        for (const s of stmts) out.push(await s.run());
        db.exec("COMMIT");
        return out;
      } catch (e) {
        db.exec("ROLLBACK");
        throw e;
      }
    },
  };
}
