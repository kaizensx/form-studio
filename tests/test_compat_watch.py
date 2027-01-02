"""The compatibility watch, the app's reading of its list, and the upstream radar: all from recorded fixtures
(tests/fixtures/compat), no network. The real runs are the workflows' (compat-watch.yml, upstream-radar.yml)."""
import shutil
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "compat"
sys.path.insert(0, str(ROOT / "scripts" / "compat"))
sys.path.insert(0, str(ROOT / "scripts" / "modules"))

import radar  # noqa: E402
import smoke  # noqa: E402
import upstream  # noqa: E402
import watch  # noqa: E402

from form.modules import compat, ed25519  # noqa: E402


def _load_frozen_reader():
    spec = importlib.util.spec_from_file_location("reader_v1", FIX / "reader_v1.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def recorded(url: str, accept=None) -> bytes:
    """The network, as recorded on 2026-11-28."""
    if url.startswith("https://api.github.com/repos/OrcaSlicer/OrcaSlicer/releases"):
        return (FIX / "github_releases_orca.json").read_bytes()
    if url.startswith("https://api.github.com/repos/numpy/numpy/releases"):
        return (FIX / "github_releases_numpy.json").read_bytes()
    if url == "https://pypi.org/pypi/numpy/json":
        return (FIX / "pypi_numpy.json").read_bytes()
    raise upstream.UpstreamError(f"{url}: not recorded")


def recorded_post(url: str, body: bytes) -> bytes:
    q = json.loads(body)
    if url == "https://api.osv.dev/v1/query" and q["package"]["name"] == "transformers" and q["version"] == "4.57.6":
        return (FIX / "osv_transformers_4.57.6.json").read_bytes()
    return b"{}"


def orca_251() -> tuple[dict, dict]:
    """tools.json and lock.json as they are today, with OrcaSlicer pinned at 2.5.1 as modules-1.1.0 had it: the world
    the recorded GitHub answers (2.5.3 and 2.5.2 newer) belong to, whatever the lock pins now."""
    pin = json.loads((FIX / "orca-2.5.1-pin.json").read_text(encoding="utf-8"))
    t = upstream.tools()
    t["programs"] = [pin["tools"] if p["id"] == "slicer.orca" else p for p in t["programs"]]
    lk = watch._lock()
    lk["apps"]["slicer.orca"] = pin["lock_app"]
    lk["files"] = [f for f in lk["files"] if f.get("package") != "slicer.orca"] + pin["lock_files"]
    return t, lk


class Offline(unittest.TestCase):
    def setUp(self):
        upstream.set_fetcher(recorded)
        upstream.set_poster(recorded_post)

    def tearDown(self):
        upstream.set_fetcher(None)
        upstream.set_poster(None)


# ---- the signature ------------------------------------------------------------------------------------------------

class Signature(unittest.TestCase):
    SEED = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")

    def test_rfc8032_vector_1(self):
        pub = ed25519.public_key(self.SEED)
        self.assertEqual(pub.hex(), "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
        sig = ed25519.sign(self.SEED, b"")
        self.assertEqual(sig.hex()[:32], "e5564300c360ac729086e2cc806e828a")
        self.assertTrue(ed25519.verify(pub, b"", sig))

    def test_a_changed_byte_or_key_fails(self):
        pub = ed25519.public_key(self.SEED)
        sig = ed25519.sign(self.SEED, b"compat")
        self.assertFalse(ed25519.verify(pub, b"compaT", sig))
        self.assertFalse(ed25519.verify(ed25519.public_key(bytes(32)), b"compat", sig))
        self.assertFalse(ed25519.verify(pub, b"compat", sig[:-1] + bytes([sig[-1] ^ 1])))
        self.assertFalse(ed25519.verify(pub, b"compat", b"short"))


# ---- reading compat.json ------------------------------------------------------------------------------------------

class Reading(unittest.TestCase):
    def test_the_recorded_run_parses(self):
        doc = compat.parse((FIX / "compat-run-2026-11-28.json").read_bytes())
        self.assertEqual(doc["schema"], 1)
        v = compat.verdict(doc, "slicer.orca", "2.5.3", "macos-arm64", "dev")
        self.assertEqual(v["verdict"], "works")
        self.assertTrue(v["known"])
        self.assertEqual(v["last_good"], "2.5.3")
        # released 1.1.0 has no board adapters: untested, never a pass
        v = compat.verdict(doc, "kicad", "10.0.8", "macos-arm64", "1.1.0")
        self.assertEqual((v["verdict"], v["step"]), ("untested", "adapter"))

    def test_a_verdict_belongs_to_one_form_studio_version_and_platform(self):
        doc = compat.parse((FIX / "compat-run-2026-11-28.json").read_bytes())
        self.assertEqual(compat.verdict(doc, "slicer.orca", "2.5.3", "windows-x86_64", "dev")["verdict"], "untested")
        self.assertEqual(compat.verdict(doc, "slicer.orca", "2.5.3", "macos-arm64", "1.3.0")["verdict"], "untested")
        self.assertEqual(compat.verdict(None, "slicer.orca", "2.5.3")["verdict"], "untested")
        # the person's copy reports its version its own way
        self.assertEqual(compat.verdict(doc, "slicer.orca", "OrcaSlicer 2.5.3", "macos-arm64", "dev")["verdict"], "works")

    def test_app_key(self):
        self.assertEqual(compat.app_key("1.2.0-dev"), "dev")
        self.assertEqual(compat.app_key("1.2.0.dev0"), "dev")
        self.assertEqual(compat.app_key("1.1.0"), "1.1.0")

    def test_a_newer_schema_reads_with_todays_reader(self):
        doc = compat.parse((FIX / "compat-future.json").read_bytes())
        self.assertEqual(doc["schema"], 4)
        self.assertEqual(len(doc["entries"]), 4)                         # the malformed ones are skipped
        self.assertEqual(compat.verdict(doc, "slicer.orca", "2.6.1", "macos-arm64", "1.2.0")["verdict"], "works")
        self.assertEqual(compat.verdict(doc, "slicer.orca", "2.6.1", "windows-x86_64", "1.2.0")["verdict"],
                         "untested")                                     # a verdict it does not know
        self.assertEqual(compat.verdict(doc, "kicad", "10.0.9", "macos-arm64", "1.2.0")["verdict"], "not_working")
        self.assertEqual(doc["programs"]["slicer.orca"]["pinned"]["1.2.0"], "2.5.1")

    def test_the_frozen_reader_reads_todays_and_tomorrows_lists(self):
        old = _load_frozen_reader()
        for name in ("compat-run-2026-11-28.json", "compat-future.json"):
            d = old.parse((FIX / name).read_bytes())
            self.assertGreaterEqual(d["schema"], 1)
        # what today's writer makes, read by the 1.2.0 reader
        frag = {"program": "slicer.orca", "version": "2.6.0", "platform": "linux-x86_64", "app": "1.2.0",
                "verdict": "works", "date": "2027-01-01T00:00:00Z", "step": "", "message": "", "adapters": "x"}
        written = watch.merge([frag], json.loads((FIX / "compat-future.json").read_text(encoding="utf-8")), _apps(), None, {})
        d = old.parse(json.dumps(written))
        self.assertEqual(old.verdict(d, "slicer.orca", "2.6.0", "linux-x86_64", "1.2.0")["verdict"], "works")

    def test_rejects_what_is_not_a_list(self):
        for bad in (b"not json", b"[]", b'{"entries": []}', b'{"schema": "x"}'):
            with self.assertRaises(compat.CompatError):
                compat.parse(bad)


class Verifying(unittest.TestCase):
    BODY = (FIX / "compat-run-2026-11-28.json").read_bytes()

    def test_the_hash(self):
        compat.verify(self.BODY, hashlib.sha256(self.BODY).hexdigest() + "  compat.json\n", None, pubkey="")
        with self.assertRaises(compat.CompatError):
            compat.verify(self.BODY + b" ", hashlib.sha256(self.BODY).hexdigest(), None, pubkey="")
        with self.assertRaises(compat.CompatError):
            compat.verify(self.BODY, "", None, pubkey="")

    def test_the_signature_when_a_key_is_configured(self):
        seed = bytes(range(32))
        pub = ed25519.public_key(seed).hex()
        sha = hashlib.sha256(self.BODY).hexdigest()
        sig = ed25519.sign(seed, self.BODY).hex().encode()
        compat.verify(self.BODY, sha, sig, pubkey=pub)
        with self.assertRaises(compat.CompatError):
            compat.verify(self.BODY, sha, None, pubkey=pub)              # a key and no signature: refused
        with self.assertRaises(compat.CompatError):
            compat.verify(self.BODY, sha, ed25519.sign(bytes(32), self.BODY).hex().encode(), pubkey=pub)
        compat.verify(self.BODY, sha, sig, pubkey="")                    # no key yet: the signature is not needed


class Fetching(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="compat-fetch-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.site = self.tmp / "site"
        self.site.mkdir()
        self.cfg = {"data": {"dir": str(self.tmp / "data")}}
        self.env = {k: os.environ.get(k) for k in ("FORM_COMPAT_URL", "FORM_MODULES_DIR", "FORM_NO_UPDATE_CHECK",
                                                    "FORM_NO_COMPAT_CHECK", "FORM_COMPAT_PUBKEY")}
        for k in self.env:
            os.environ.pop(k, None)
        os.environ["FORM_COMPAT_URL"] = (self.site / "compat.json").as_uri()

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def publish(self, body: bytes, sha: str | None = None):
        (self.site / "compat.json").write_bytes(body)
        (self.site / "compat.json.sha256").write_text((sha or hashlib.sha256(body).hexdigest()) + "  compat.json\n", encoding="utf-8")

    def test_once_a_day_then_cached_and_offline(self):
        body = (FIX / "compat-run-2026-11-28.json").read_bytes()
        self.publish(body)
        d = compat.fetch(self.cfg, now=1000.0)
        self.assertEqual(d["schema"], 1)
        self.assertEqual(compat.cached(self.cfg)["fetched"], 1000.0)
        (self.site / "compat.json").unlink()                              # offline from here on
        self.assertEqual(compat.fetch(self.cfg, now=2000.0)["fetched"], 1000.0)          # within a day: not asked
        self.assertIsNotNone(compat.fetch(self.cfg, now=1000.0 + compat.DAY + 1))        # gone: the cached one
        self.assertIsNotNone(compat.cached(self.cfg))

    def test_a_list_that_does_not_match_its_hash_is_not_used(self):
        good = (FIX / "compat-run-2026-11-28.json").read_bytes()
        self.publish(good)
        compat.fetch(self.cfg, now=0.0)
        self.publish((FIX / "compat-future.json").read_bytes(), sha="0" * 64)
        d = compat.fetch(self.cfg, force=True, now=10.0)
        self.assertEqual(d["schema"], 1)                                  # still the verified one

    def test_nothing_at_all_is_fine(self):
        self.assertIsNone(compat.fetch(self.cfg, now=0.0))
        os.environ["FORM_NO_COMPAT_CHECK"] = "1"
        self.publish((FIX / "compat-run-2026-11-28.json").read_bytes())
        self.assertIsNone(compat.fetch(self.cfg, now=0.0))                # switched off: nothing is fetched


# ---- the decision table -------------------------------------------------------------------------------------------

class Decide(unittest.TestCase):
    DOC = compat.parse({"schema": 1, "entries": [
        {"program": "kicad", "version": "10.0.8", "platform": "macos-arm64", "app": "dev", "verdict": "works",
         "date": "2026-11-28T21:17:27Z"},
        {"program": "kicad", "version": "9.0.1", "platform": "macos-arm64", "app": "dev", "verdict": "not_working",
         "date": "2026-11-28T00:00:00Z", "step": "fab export: drill", "message": "no --generate-map",
         "last_good": "10.0.8"}]})

    def d(self, **kw):
        return compat.decide("kicad", self.DOC, plat="macos-arm64", app="dev", **kw)

    def test_own_copy_known_to_work_is_used_without_a_download(self):
        r = self.d(own_version="10.0.8", own_path="/x/kicad-cli")
        self.assertEqual(r["action"], "use_own")
        self.assertIn("known to work", r["text"])

    def test_own_copy_unknown_runs_the_local_test(self):
        seen = []
        r = self.d(own_version="10.0.9", own_path="/x/kicad-cli", smoke=lambda a, p: seen.append(p) or (True, "ok"))
        self.assertEqual((r["action"], seen), ("use_own", ["/x/kicad-cli"]))
        r = self.d(own_version="10.0.9", own_path="/x/kicad-cli", smoke=lambda a, p: (False, "DRC failed"))
        self.assertEqual(r["action"], "offer_pinned")
        self.assertIn("DRC failed", r["text"])
        self.assertEqual(self.d(own_version="10.0.9", own_path="/x/kicad-cli")["action"], "check_own")

    def test_own_copy_known_bad_offers_the_pinned_copy(self):
        r = self.d(own_version="9.0.1", own_path="/x/kicad-cli", smoke=lambda a, p: self.fail("not run for a known version"))
        self.assertEqual(r["action"], "offer_pinned")
        self.assertIn("fab export: drill", r["text"])
        self.assertIn("10.0.8", r["text"])

    def test_no_copy_installs_the_pinned_one(self):
        self.assertEqual(self.d()["action"], "install_pinned")
        self.assertEqual(self.d(pinned_installed=True)["action"], "use_pinned")

    def test_settings_line(self):
        v = compat.verdict(self.DOC, "kicad", "10.0.8", "macos-arm64", "dev")
        self.assertEqual(compat.summary(v), "Works with this Form Studio · checked 2026-11-28")
        v = compat.verdict(self.DOC, "kicad", "9.0.1", "macos-arm64", "dev")
        self.assertIn("last good 10.0.8", compat.summary(v))
        self.assertEqual(compat.summary(compat.verdict(None, "kicad", "1")), "Not tested yet with this Form Studio")

    def test_the_modules_row_reads_the_cached_list(self):
        tmp = Path(tempfile.mkdtemp(prefix="compat-row-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        old = os.environ.get("FORM_MODULES_DIR")
        os.environ["FORM_MODULES_DIR"] = str(tmp)
        try:
            d = tmp / ".compat"
            d.mkdir()
            body = json.dumps({"schema": 1, "entries": [
                {"program": "kicad", "version": "10.0.8", "platform": compat._lock.platform_key(), "app": compat.app_key(),
                 "verdict": "works", "date": "2026-11-28T21:17:27Z"}]}).encode()
            (d / "compat.json").write_bytes(body)
            import time
            (d / "meta.json").write_text(json.dumps({"fetched": time.time(), "sha256": hashlib.sha256(body).hexdigest()}), encoding="utf-8")
            r = compat.row("kicad", {"data": {"dir": str(tmp)}}, {"path_full": "/x/kicad-cli", "version": "10.0.8"}, False,
                           run_smoke=False)
            self.assertEqual(r["action"], "use_own")
            self.assertTrue(r["listed"])
            if compat._lock.app_version("kicad"):          # a pinned copy for this system (macOS, Windows)
                self.assertEqual(r["pinned_text"][:27], "Works with this Form Studio")
            else:                                         # none (Linux: upstream publishes no file): no pinned line
                self.assertIsNone(r["pinned"])
                self.assertEqual(r["pinned_text"], "")
        finally:
            if old is None:
                os.environ.pop("FORM_MODULES_DIR", None)
            else:
                os.environ["FORM_MODULES_DIR"] = old


# ---- upstream and the radar ---------------------------------------------------------------------------------------

class Versions(unittest.TestCase):
    def test_order(self):
        self.assertTrue(upstream.newer("2.5.3", "2.5.1"))
        self.assertTrue(upstream.newer("02.09.02.62", "02.09.01.70"))
        self.assertFalse(upstream.newer("02.09.01.70", "2.9.1.70"))
        self.assertFalse(upstream.newer("25+36", "25.0.5.1+2"))          # the release part decides first
        self.assertTrue(upstream.newer("25.0.5.1+3", "25.0.5.1+2"))
        self.assertTrue(upstream.prerelease("2.6.0-beta") and upstream.prerelease("2.5.0rc1"))
        self.assertFalse(upstream.prerelease("2.5.3"))

    def test_tags_and_assets(self):
        self.assertEqual(upstream.tag_version("v2.6.0", "v{v}"), "2.6.0")
        self.assertEqual(upstream.tag_version("version_2.9.8", "version_{v}"), "2.9.8")
        self.assertEqual(upstream.tag_version("jdk-25.0.6+1", "jdk-{v}"), "25.0.6+1")
        self.assertIsNone(upstream.tag_version("nightly", "v{v}"))
        p = upstream.asset_pattern("Bambu_Studio_mac-v02.09.01.70-20261103183404.dmg", "02.09.01.70", "02.09.02.62")
        self.assertTrue(p.match("Bambu_Studio_mac-v02.09.02.62-20261124164959.dmg"))
        self.assertFalse(p.match("Bambu_Studio_win-v02.09.02.62-20261124164959.zip"))
        p = upstream.asset_pattern("OpenJDK25U-jre_x64_linux_hotspot_25.0.5.1_2.tar.gz", "25.0.5.1+2", "25.0.6+1")
        self.assertTrue(p.match("OpenJDK25U-jre_x64_linux_hotspot_25.0.6_1.tar.gz"))


class Upstream(Offline):
    def test_newer_program_releases_with_their_files(self):
        p = upstream.program("slicer.orca", orca_251()[0])
        cands = upstream.candidates(p, limit=5)
        self.assertEqual([c["version"] for c in cands], ["2.5.3", "2.5.2"])      # not the pinned 2.5.1, no beta
        f = cands[0]["files"]
        self.assertEqual(sorted(f), ["linux-x86_64", "macos-arm64", "macos-x86_64", "windows-x86_64"])
        self.assertEqual(f["macos-arm64"]["name"], "OrcaSlicer_Mac_universal_V2.5.3.dmg")
        self.assertEqual(f["macos-arm64"]["sha256"][:12], "7bc16298bf45")       # GitHub's published digest
        self.assertEqual(f["macos-x86_64"]["url"], f["macos-arm64"]["url"])       # one universal file
        self.assertEqual(f["linux-x86_64"]["name"], "OrcaSlicer_Linux_AppImage_Ubuntu2404_V2.5.3.AppImage")
        self.assertEqual(f["windows-x86_64"]["format"], "zip")

    def test_plan_has_a_job_per_platform_and_no_build_stays_untested(self):
        def cands(p, limit):
            if p["id"] != "slicer.orca":
                return []
            c = upstream.candidates(p, limit)
            del c[0]["files"]["windows-x86_64"]
            c[0]["no_build"] = ["windows-x86_64"]
            return c[:1]
        t, lk = orca_251()
        pl = watch.plan(lk, t, cand_fn=cands)
        jobs = [j for j in pl["jobs"] if j["program"] == "slicer.orca"]
        self.assertEqual(len(jobs), 4)
        self.assertEqual([j["platform"] for j in jobs if j.get("no_build")], ["windows-x86_64"])
        self.assertEqual(pl["programs"]["slicer.orca"]["latest"], "2.5.3")

    def test_library_versions_notes_and_advisories(self):
        self.assertEqual(upstream.pypi_newer("numpy", "2.5.3"), ["2.5.5", "2.5.4"])
        self.assertEqual(upstream.repo_of(upstream.pypi("numpy")["info"]), "numpy/numpy")
        notes = upstream.release_notes("numpy/numpy", ["2.5.5", "2.5.4"])
        self.assertEqual(sorted(notes), ["2.5.4", "2.5.5"])
        adv = upstream.osv_advisories("transformers", "4.57.6")
        self.assertEqual(len(adv), 3)
        self.assertTrue(all(a["id"].startswith("GHSA-") for a in adv))
        self.assertTrue(any(a["fixed"] for a in adv))

    def test_radar_maps_advisories_to_a_recommendation(self):
        pin = {"name": "transformers", "version": "4.57.6", "versions": ["4.57.6"], "modules": ["recon.learned"]}

        def fetch(url, accept=None):
            if url == "https://pypi.org/pypi/transformers/json":
                return json.dumps({"info": {"project_urls": {"Source": "https://github.com/huggingface/transformers"}},
                                   "releases": {"4.57.6": [{}], "5.0.0": [{}], "5.1.0rc1": [{}]}}).encode()
            raise upstream.UpstreamError("not recorded")
        upstream.set_fetcher(fetch)
        item = radar.scan_library("transformers", pin)
        self.assertEqual(item["newer"], ["5.0.0"])
        self.assertEqual(item["recommendation"], "update now")
        self.assertIn("advisor", item["why"])
        md = radar.report(item)
        self.assertIn("GHSA-", md)
        self.assertIn("Recommendation: update now", md)

    def test_program_recommendation_follows_the_watch(self):
        doc = json.loads((FIX / "compat-run-2026-11-28.json").read_text(encoding="utf-8"))
        item = radar.scan_program(upstream.program("slicer.orca", orca_251()[0]), doc)
        self.assertEqual(item["newer"][0], "2.5.3")
        self.assertTrue(item["watch"]["works"])
        self.assertEqual(item["recommendation"], "wait")                  # one platform of four so far
        self.assertIn("1 of 4 platforms", item["why"])
        for plat in ("macos-x86_64", "windows-x86_64", "linux-x86_64"):
            doc["entries"].append({"program": "slicer.orca", "version": "2.5.3", "platform": plat, "app": "dev",
                                   "verdict": "works", "date": doc["generated"]})
        item = radar.scan_program(upstream.program("slicer.orca", orca_251()[0]), doc)
        self.assertEqual(item["recommendation"], "update now")
        self.assertIn("## Compatibility watch", radar.report(item))


class RadarText(unittest.TestCase):
    def test_upstream_text_notifies_nobody(self):
        t = radar.quiet("fix (#51085) by @hmellor, see `@decorator` and a@b.c")
        self.assertNotIn(" @hmellor", t)
        self.assertNotIn("(#51085", t)
        self.assertIn("a@b.c", t)

    def test_breaking_and_feature_lines(self):
        notes = "- Removed the --old flag\n- New: faster arachne wall generator\n- Fixed CVE-2026-1234 in the CLI"
        self.assertEqual(radar.lines(radar.BREAKING, notes), ["Removed the --old flag"])
        self.assertEqual(radar.lines(radar.SECURITY, notes), ["Fixed CVE-2026-1234 in the CLI"])
        self.assertIn("wall paths in the slice", radar.integrate("slicer.orca", notes))

    def test_bump_pin_moves_every_module_that_pins_it(self):
        text = 'A = ("numpy==2.5.4", "scipy==1.18.1")\nB = ("numpy==2.5.5",)\n'
        out, n = radar.bump_pin(text, "numpy", "2.6.0")
        self.assertEqual(n, 2)
        self.assertEqual(out.count("numpy==2.6.0"), 2)
        self.assertIn("scipy==1.18.1", out)


# ---- the watch ----------------------------------------------------------------------------------------------------

def _apps():
    return watch.supported_apps(["v1.0.0", "v1.1.0", "v1.1.0-preview.1", "v1.2.0"], "1.3.0-dev")


class Watch(unittest.TestCase):
    def test_supported_versions_are_dev_and_the_two_latest_stables(self):
        a = _apps()
        self.assertEqual([(x["version"], x["channel"]) for x in a],
                         [("dev", "dev"), ("1.2.0", "stable"), ("1.1.0", "previous_stable")])

    def frag(self, **kw):
        f = {"program": "slicer.orca", "version": "2.5.3", "platform": "macos-arm64", "app": "dev", "verdict": "works",
             "date": "2026-11-28T00:00:00Z", "step": "", "message": "", "adapters": "x", "sha256": "ab" * 32}
        return {**f, **kw}

    def test_merge_replaces_keeps_and_works_out_last_good(self):
        prev = json.loads((FIX / "compat-run-2026-11-28.json").read_text(encoding="utf-8"))
        prev["a_field_from_a_newer_writer"] = {"kept": True}
        doc = watch.merge([self.frag(version="2.5.4", verdict="not_working", step="cube20: layers", message="140")],
                          prev, _apps(), None, {"slicer.orca": {"dev": "2.5.1"}})
        self.assertTrue(doc["a_field_from_a_newer_writer"]["kept"])
        e = next(x for x in doc["entries"] if x["version"] == "2.5.4")
        self.assertEqual((e["verdict"], e["last_good"]), ("not_working", "2.5.3"))
        self.assertEqual(doc["form_studio"], {"dev": "1.3.0-dev", "stable": "1.2.0", "previous_stable": "1.1.0"})
        self.assertEqual(doc["programs"]["slicer.orca"]["pinned"]["dev"], "2.5.1")
        self.assertEqual(doc["history"][-1]["verdict"], "not_working")
        self.assertEqual(doc["schema"], 1)

    def test_only_a_version_that_works_everywhere_is_promoted(self):
        lock = {"apps": {"slicer.orca": {"platforms": {"macos-arm64": {}, "linux-x86_64": {}}}}}
        plan_ = {"programs": {"slicer.orca": {"pinned": "2.5.1", "candidates": [{"version": "2.5.3"}]}},
                 "jobs": [{"program": "slicer.orca", "version": "2.5.3", "platform": p, "url": f"https://x/{p}",
                           "name": p, "format": "dmg", "exe": ["a"], "sha256": ""} for p in ("macos-arm64", "linux-x86_64")]}
        doc = watch.merge([self.frag()], None, _apps(), None, {})
        self.assertEqual(watch.promotable(doc, plan_, lock), [])
        doc = watch.merge([self.frag(), self.frag(platform="linux-x86_64")], None, _apps(), None, {})
        pr = watch.promotable(doc, plan_, lock)
        self.assertEqual([(x["program"], x["to"]) for x in pr], [("slicer.orca", "2.5.3")])
        self.assertEqual(pr[0]["files"]["macos-arm64"]["sha256"], "ab" * 32)     # the hash the watch checked
        # a pass with an old release only does not move the lock
        doc = watch.merge([self.frag(app="1.2.0"), self.frag(app="1.2.0", platform="linux-x86_64")], None, _apps(), None, {})
        self.assertEqual(watch.promotable(doc, plan_, lock), [])

    def test_bump_tools_and_the_next_tag(self):
        t = orca_251()[0]
        pr = [{"program": "slicer.orca", "from": "2.5.1", "to": "2.5.3", "platforms": ["macos-arm64"],
               "files": {"macos-arm64": {"url": "https://github.com/OrcaSlicer/OrcaSlicer/releases/download/v2.5.3/OrcaSlicer_Mac_universal_V2.5.3.dmg",
                                         "name": "OrcaSlicer_Mac_universal_V2.5.3.dmg", "sha256": "cd" * 32}}}]
        out = upstream.program("slicer.orca", watch.bump_tools(t, pr, submodules=lambda r, ref: []))
        self.assertEqual(out["version"], "2.5.3")
        self.assertEqual(out["platforms"]["macos-arm64"]["sha256"], "cd" * 32)
        self.assertTrue(out["platforms"]["macos-x86_64"].get("same_as"))
        self.assertIn("v2.5.3", out["sources"][0]["url"])
        self.assertEqual(upstream.program("slicer.orca", t)["version"], "2.5.1")   # the input is not changed
        self.assertEqual(watch.next_tag("modules-1.1.0"), "modules-1.1.1")

    def test_bump_renames_a_single_file_programs_exe(self):
        """A jar is its own exe: the 1.1.1 bump moved Freerouting to 2.6.0 but left exe at freerouting-2.5.0.jar."""
        t = upstream.tools()
        t["programs"] = [json.loads(json.dumps(p)) for p in t["programs"] if p["id"] == "freerouting"]
        p = t["programs"][0]
        p["version"] = "2.5.0"
        p["platforms"]["all"].update(url="https://github.com/freerouting/freerouting/releases/download/v2.5.0/freerouting-2.5.0.jar",
                                     exe=["freerouting-2.5.0.jar"])
        p["sources"] = [{"url": "https://github.com/freerouting/freerouting/archive/refs/tags/v2.5.0.tar.gz",
                         "name": "SOURCE-freerouting-2.5.0.tar.gz"}]
        url = "https://github.com/freerouting/freerouting/releases/download/v2.7.0/freerouting-2.7.0.jar"
        pr = [{"program": "freerouting", "from": "2.5.0", "to": "2.7.0", "platforms": ["macos-arm64"],
               "files": {"all": {"url": url, "name": "freerouting-2.7.0.jar", "sha256": "ab" * 32}}}]
        out = upstream.program("freerouting", watch.bump_tools(t, pr, sha_of=lambda u: "cd" * 32,
                                                               submodules=lambda r, ref: []))
        self.assertEqual(out["platforms"]["all"]["exe"], ["freerouting-2.7.0.jar"])
        self.assertEqual(out["platforms"]["all"]["url"], url)

    def test_the_pinned_freerouting_names_its_own_jar(self):
        p = upstream.program("freerouting", upstream.tools())
        self.assertEqual(p["platforms"]["all"]["exe"], [f"freerouting-{p['version']}.jar"])

    # OpenSCAD's source is pinned by commit: the 1.1.1 bump renamed the 2026.10.11 archive (21780e09) to 2026.11.30
    # and kept its URL and checksum. The binaries report edbc49b3 (`openscad --info`).
    OLD_SCAD = "21780e0987e72f6ea9ceaa5a8e2d41f58fe66b96"
    NEW_SCAD = "edbc49b3e4" + "0" * 30

    def scad_tools(self) -> dict:
        t = upstream.tools()
        t["programs"] = [p for p in t["programs"] if p["id"] == "openscad"]
        p = t["programs"][0]
        p["version"] = "2026.10.11"
        p["sources"] = [{"url": f"https://github.com/openscad/openscad/archive/{self.OLD_SCAD}.tar.gz",
                         "name": "SOURCE-OpenSCAD-2026.10.11-21780e09.tar.gz"},
                        {"url": "https://github.com/openscad/openscad/archive/c0ac8289f1c9db6f70891da5df3b4085b7eaf8b6.tar.gz",
                         "name": "SOURCE-OpenSCAD-2026.10.05-c0ac8289.tar.gz"}]
        p["platforms"]["windows-x86_64"].update(version="2026.10.05", note="the newest Windows snapshot (git c0ac8289)")
        return t

    def scad_promo(self, commits: dict | None) -> list[dict]:
        plats = ["linux-x86_64", "macos-arm64", "macos-x86_64", "windows-x86_64"]
        files = {x: {"url": f"https://files.openscad.org/snapshots/OpenSCAD-2026.11.30-{x}", "name": "",
                     "sha256": "ef" * 32} for x in plats if x != "macos-x86_64"}
        pr = {"program": "openscad", "from": "2026.10.11", "to": "2026.11.30", "platforms": plats, "files": files}
        if commits is not None:
            pr["commits"] = commits
        return [pr]

    def github(self, known: dict, gitmodules: str | None = None):
        """api.github.com/repos/openscad/openscad/commits/<ref> answering from `known` (ref -> full sha)."""
        def fetch(url, accept=None):
            pre = "https://api.github.com/repos/openscad/openscad/commits/"
            ref = url[len(pre):] if url.startswith(pre) else None
            if ref in known:
                return json.dumps({"sha": known[ref]}).encode()
            if url.startswith("https://raw.githubusercontent.com/openscad/openscad/") and url.endswith("/.gitmodules"):
                if gitmodules is None:
                    raise upstream.UpstreamError(f"{url}: HTTP 404")
                return gitmodules.encode()
            raise upstream.UpstreamError(f"{url}: HTTP 422")
        return fetch

    def bump_scad(self, promo, known):
        fetched = []
        orig = getattr(watch, "source_sha256", None)
        watch.source_sha256 = lambda url: (fetched.append(url), hashlib.sha256(url.encode()).hexdigest())[1]
        upstream.set_fetcher(self.github(known))
        try:
            return watch.bump_tools(self.scad_tools(), promo), fetched
        finally:
            if orig is None:
                del watch.source_sha256
            else:
                watch.source_sha256 = orig
            upstream.set_fetcher(None)

    def test_a_source_pinned_by_commit_moves_to_the_commit_of_the_new_build(self):
        commits = {x: "edbc49b3" for x in ("linux-x86_64", "macos-arm64", "macos-x86_64", "windows-x86_64")}
        t, fetched = self.bump_scad(self.scad_promo(commits), {"edbc49b3": self.NEW_SCAD})
        p = upstream.program("openscad", t)
        url = f"https://github.com/openscad/openscad/archive/{self.NEW_SCAD}.tar.gz"
        self.assertEqual(p["sources"], [{"url": url, "name": "SOURCE-OpenSCAD-2026.11.30-edbc49b3.tar.gz",
                                         "sha256": hashlib.sha256(url.encode()).hexdigest()}])
        self.assertEqual(fetched, [url])                       # the new archive itself was fetched and hashed
        self.assertFalse(any(self.OLD_SCAD[:8] in json.dumps(s) for s in p["sources"]))
        win = p["platforms"]["windows-x86_64"]
        self.assertNotIn("note", win)                          # it described the 2026.10.05 file this one replaced
        self.assertNotIn("version", win)

    def test_a_tag_names_the_commit_when_the_program_reported_none(self):
        t, _ = self.bump_scad(self.scad_promo(None), {"refs/tags/openscad-2026.11.30": self.NEW_SCAD})
        self.assertIn(self.NEW_SCAD, upstream.program("openscad", t)["sources"][0]["url"])

    def test_no_commit_for_the_new_version_refuses_the_bump(self):
        # no tag and nothing reported: never the old source under the new name
        with self.assertRaises(watch.SourceUnresolved):
            self.bump_scad(self.scad_promo(None), {})
        # one platform did not say what it was built from
        with self.assertRaises(watch.SourceUnresolved):
            self.bump_scad(self.scad_promo({"macos-arm64": "edbc49b3"}), {"edbc49b3": self.NEW_SCAD})
        # a reported commit GitHub does not know
        with self.assertRaises(watch.SourceUnresolved):
            self.bump_scad(self.scad_promo({x: "deadbeef" for x in ("linux-x86_64", "macos-arm64", "macos-x86_64",
                                                                     "windows-x86_64")}), {})
        # with a list, only that program is refused and left as it was
        refused = []
        upstream.set_fetcher(self.github({}))
        try:
            t = watch.bump_tools(self.scad_tools(), self.scad_promo(None), refused=refused)
        finally:
            upstream.set_fetcher(None)
        self.assertEqual([x for x, _ in refused], ["openscad"])
        self.assertEqual(upstream.program("openscad", t)["version"], "2026.10.11")
        self.assertIn(self.OLD_SCAD, upstream.program("openscad", t)["sources"][0]["url"])

    def test_the_build_commit_travels_from_the_smoke_test_to_the_promotion(self):
        lock = {"apps": {"openscad": {"platforms": {"macos-arm64": {}, "linux-x86_64": {}}}}}
        plan_ = {"programs": {"openscad": {"pinned": "2026.10.11", "candidates": [{"version": "2026.11.30"}]}},
                 "jobs": [{"program": "openscad", "version": "2026.11.30", "platform": x, "url": f"https://x/{x}",
                           "name": x, "format": "dmg", "exe": ["a"], "sha256": ""} for x in ("macos-arm64", "linux-x86_64")]}
        job = {"program": "openscad", "version": "2026.11.30", "platform": "macos-arm64"}
        fr = watch.fragment(job, _apps()[0], {"verdict": "works", "build_commit": "edbc49b3"})
        self.assertEqual(fr["build_commit"], "edbc49b3")
        frags = [self.frag(program="openscad", version="2026.11.30", platform=x, build_commit="edbc49b3")
                 for x in ("macos-arm64", "linux-x86_64")]
        pr = watch.promotable(watch.merge(frags, None, _apps(), None, {}), plan_, lock)
        self.assertEqual(pr[0]["commits"], {"linux-x86_64": "edbc49b3", "macos-arm64": "edbc49b3"})

    def test_failures_become_one_issue_per_version(self):
        out = watch.issues([self.frag(verdict="not_working", step="cube20: layers", message="140"),
                            self.frag(verdict="not_working", platform="linux-x86_64", step="install", message="x"),
                            self.frag(version="2.5.2")])
        self.assertEqual(len(out), 1)
        self.assertIn("does not work", out[0]["title"])
        self.assertEqual(out[0]["body"].count("| macos-arm64") + out[0]["body"].count("| linux-x86_64"), 2)

    def test_every_released_lock_is_checked(self):
        lk = json.loads((ROOT / "form" / "modules" / "lock.json").read_text(encoding="utf-8"))
        urls = watch.lock_urls({"v1.2.0": lk, "HEAD": lk})
        self.assertIn(f"https://github.com/{watch.MIRROR_REPO}/releases/download/{lk['tag']}/lock.json", urls)
        split = [f for f in lk["files"] if f.get("parts")]
        for f in split:
            self.assertNotIn(f"https://github.com/{watch.MIRROR_REPO}/releases/download/{lk['tag']}/{f['name']}", urls)
        self.assertEqual(urls[next(iter(urls))], ["v1.2.0", "HEAD"])

    def test_head_ok_reads_the_status(self):
        import urllib.error

        class R:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def gone(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
        self.assertEqual(watch.head_ok("https://x/a", opener=lambda req, timeout: R()), (True, "200"))
        self.assertEqual(watch.head_ok("https://x/a", opener=gone), (False, "404"))

    def test_head_ok_asks_again_after_a_server_error(self):
        import urllib.error

        class R:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        calls, waits = [], []

        def flaky(req, timeout):              # two transient 500s, then the asset
            calls.append(1)
            if len(calls) <= 2:
                raise urllib.error.HTTPError(req.full_url, 500, "Internal Server Error", {}, None)
            return R()
        self.assertEqual(watch.head_ok("https://x/a", opener=flaky, sleep=waits.append), (True, "200"))
        self.assertEqual((len(calls), waits), (3, [1, 2]), "backoff between the tries")

        calls.clear(), waits.clear()

        def down(req, timeout):
            calls.append(1)
            raise urllib.error.HTTPError(req.full_url, 502, "Bad Gateway", {}, None)
        ok, why = watch.head_ok("https://x/a", opener=down, sleep=waits.append)
        self.assertFalse(ok)
        self.assertEqual((len(calls), why), (watch.HEAD_TRIES, "502 after %d tries" % watch.HEAD_TRIES))

        calls.clear()

        def gone(req, timeout):
            calls.append(1)
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
        self.assertEqual(watch.head_ok("https://x/a", opener=gone, sleep=waits.append), (False, "404"))
        self.assertEqual(len(calls), 1, "a 404 is final: asked once")

    def test_signing_never_shows_the_key(self):
        tmp = Path(tempfile.mkdtemp(prefix="compat-sign-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        f = tmp / "compat.json"
        f.write_bytes(b'{"schema": 1}')
        old = os.environ.get("COMPAT_SIGNING_KEY")
        seed = bytes(range(32))
        os.environ["COMPAT_SIGNING_KEY"] = seed.hex()
        try:
            self.assertTrue(watch.sign_file(f))
            sig = (tmp / "compat.json.sig").read_text(encoding="utf-8").strip()
            self.assertNotIn(seed.hex(), sig)
            self.assertTrue(ed25519.verify(ed25519.public_key(seed), f.read_bytes(), bytes.fromhex(sig)))
            os.environ.pop("COMPAT_SIGNING_KEY")
            self.assertFalse(watch.sign_file(f))
            self.assertFalse((tmp / "compat.json.sig").exists())
        finally:
            if old is not None:
                os.environ["COMPAT_SIGNING_KEY"] = old

    def test_trial_lock_pins_only_the_version_under_test(self):
        lk = orca_251()[1]
        tmp = Path(tempfile.mkdtemp(prefix="compat-trial-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        f = tmp / "OrcaSlicer_Mac_universal_V2.5.3.dmg"
        f.write_bytes(b"x" * 10)
        job = {"program": "slicer.orca", "version": "2.5.3", "platform": "macos-arm64", "name": f.name,
               "url": "https://example/x.dmg", "format": "dmg", "exe": ["OrcaSlicer.app/Contents/MacOS/OrcaSlicer"]}
        t = watch.trial_lock(lk, job, f, "ef" * 32)
        a = t["apps"]["slicer.orca"]
        self.assertEqual((a["version"], list(a["platforms"])), ("2.5.3", ["macos-arm64"]))
        self.assertEqual(next(x for x in t["files"] if x["name"] == f.name)["sha256"], "ef" * 32)
        self.assertEqual(lk["apps"]["slicer.orca"]["version"], "2.5.1")         # the real lock is untouched


class Publish(unittest.TestCase):
    def test_a_large_list_goes_to_gh_in_a_file_never_on_the_command_line(self):
        import argparse
        import base64
        import subprocess as sp
        d = Path(tempfile.mkdtemp(prefix="compat-publish-"))
        self.addCleanup(shutil.rmtree, d, True)
        big = d / "compat.json"
        big.write_text(json.dumps({"schema": 1, "entries": [{"message": "x" * 200}] * 2000}), encoding="utf-8")
        (d / "compat.json.sha256").write_text("0" * 64 + "  compat.json\n", encoding="utf-8")
        calls, bodies = [], []

        def run(cmd, **kw):
            calls.append(cmd)
            if "--input" in cmd:
                bodies.append(json.loads(Path(cmd[cmd.index("--input") + 1]).read_text(encoding="utf-8")))
            out = json.dumps({"sha": "abc"}) if "contents/" in cmd[2] and "PUT" not in cmd else "{}"
            return sp.CompletedProcess(cmd, 0, out, "")
        old = watch.subprocess.run
        watch.subprocess.run = run
        try:
            watch.cmd_publish(argparse.Namespace(file=str(big), repo="o/r", branch="compat", yes=True))
        finally:
            watch.subprocess.run = old
        self.assertGreater(big.stat().st_size, 128 * 1024)
        self.assertLess(max(len(a) for c in calls for a in c), 4096, "no argument near Linux's 128 KB limit")
        self.assertEqual(base64.b64decode(bodies[0]["content"]), big.read_bytes())
        self.assertEqual((bodies[0]["branch"], bodies[0]["sha"]), ("compat", "abc"))

    def _publish_fixture(self):
        import argparse

        d = Path(tempfile.mkdtemp(prefix="compat-publish-"))
        self.addCleanup(shutil.rmtree, d, True)
        f = d / "compat.json"
        f.write_text('{"schema": 1}', encoding="utf-8")
        (d / "compat.json.sha256").write_text(hashlib.sha256(f.read_bytes()).hexdigest() + "  compat.json\n",
                                              encoding="ascii")
        return argparse.Namespace(file=str(f), repo="o/r", branch="compat", yes=True)

    def test_bad_credentials_fail_before_branch_lookup_and_preserve_diagnostic(self):
        import subprocess as sp
        from unittest.mock import patch

        args = self._publish_fixture()
        response = sp.CompletedProcess([], 1, "", "gh: Bad credentials (HTTP 401) token=secret-example")
        with patch.dict(os.environ, {"GH_TOKEN": "secret-example"}), \
                patch.object(watch.subprocess, "run", return_value=response) as run:
            with self.assertRaisesRegex(RuntimeError, r"repos/o/r.*HTTP 401") as err:
                watch.cmd_publish(args)
        self.assertNotIn("secret-example", str(err.exception))
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0], ["gh", "api", "repos/o/r"])

    def test_forbidden_branch_or_file_lookup_is_not_treated_as_missing(self):
        import subprocess as sp
        from unittest.mock import patch

        args = self._publish_fixture()
        for endpoint in ("repos/o/r/branches/compat", "repos/o/r/contents/compat.json?ref=compat"):
            with self.subTest(endpoint=endpoint):
                def run(cmd, **kw):
                    if cmd[2] == endpoint:
                        return sp.CompletedProcess(cmd, 1, "", "gh: Forbidden (HTTP 403)")
                    return sp.CompletedProcess(cmd, 0, '{"default_branch":"main"}', "")

                with patch.object(watch.subprocess, "run", side_effect=run) as calls:
                    with self.assertRaisesRegex(RuntimeError, r"HTTP 403"):
                        watch.cmd_publish(args)
                self.assertFalse(any("-X" in call.args[0] for call in calls.call_args_list))

    def test_explicit_404_allows_creating_the_missing_branch_and_files(self):
        import subprocess as sp
        from unittest.mock import patch

        args = self._publish_fixture()
        writes = []

        def run(cmd, **kw):
            endpoint = cmd[2]
            if "-X" in cmd:
                if "--input" in cmd:
                    body = json.loads(Path(cmd[cmd.index("--input") + 1]).read_text(encoding="utf-8"))
                    self.assertNotIn("sha", body)
                writes.append((endpoint, cmd[cmd.index("-X") + 1]))
                return sp.CompletedProcess(cmd, 0, "{}", "")
            if endpoint == "repos/o/r":
                return sp.CompletedProcess(cmd, 0, '{"default_branch":"main"}', "")
            if endpoint == "repos/o/r/git/ref/heads/main":
                return sp.CompletedProcess(cmd, 0, '{"object":{"sha":"abc"}}', "")
            return sp.CompletedProcess(cmd, 1, "", "gh: Not Found (HTTP 404)")

        with patch.object(watch.subprocess, "run", side_effect=run):
            self.assertEqual(watch.cmd_publish(args), 0)
        self.assertEqual(writes, [("repos/o/r/git/refs", "POST"),
                                  ("repos/o/r/contents/compat.json", "PUT"),
                                  ("repos/o/r/contents/compat.json.sha256", "PUT")])


class Retire(unittest.TestCase):
    """D6b: the verdicts of a deleted release are re-keyed, never inherited by a later release of the same number."""

    def doc(self):
        e = lambda app, v="works": {"program": "slicer.orca", "version": "2.5.1", "platform": "macos-arm64",  # noqa: E731
                                    "app": app, "verdict": v, "date": "2026-11-30T00:00:00Z", "step": "",
                                    "message": "", "adapters": "x", "last_good": "2.5.1"}
        return {"schema": 1, "generated": "2026-12-02T00:00:00Z", "entries": [e("1.1.0", "not_working"), e("1.2.0"),
                                                                             e("dev")],
                "history": [{"app": "1.1.0", "verdict": "not_working"}, {"app": "dev", "verdict": "works"}],
                "programs": {"slicer.orca": {"label": "x", "pinned": {"dev": "2.5.1", "1.2.0": "2.5.1"}}},
                "a_field_from_a_newer_writer": 1}

    def test_a_deleted_release_keeps_nothing_a_new_release_would_read(self):
        from form.modules import compat as fcompat
        doc, moved = watch.retire(self.doc(), ["1.1.0", "1.2.0"], "deleted before the 1.0.0 launch", "2026-12-02T00:00:00Z")
        self.assertEqual(moved, {"entries": 2, "history": 1, "pinned": 1})
        self.assertEqual(sorted(e["app"] for e in doc["entries"]), ["dev", "retired-1.1.0", "retired-1.2.0"])
        self.assertEqual(doc["programs"]["slicer.orca"]["pinned"], {"dev": "2.5.1", "retired-1.2.0": "2.5.1"})
        self.assertEqual([(r["app"], r["entries"], r["history"], r["pinned"]) for r in doc["retired"]],
                         [("1.1.0", 1, 1, 0), ("1.2.0", 1, 0, 1)])
        self.assertEqual(doc["a_field_from_a_newer_writer"], 1)               # the schema only gains fields
        for k in self.doc()["entries"][0]:
            self.assertIn(k, doc["entries"][0])                                # no field renamed or removed
        parsed = fcompat.parse(json.dumps(doc))
        for v in ("1.1.0", "1.2.0"):                                           # a new 1.1.0 or 1.2.0 reads untested
            self.assertEqual(fcompat.verdict(parsed, "slicer.orca", "2.5.1", "macos-arm64", v)["verdict"], "untested")
        self.assertEqual(fcompat.verdict(parsed, "slicer.orca", "2.5.1", "macos-arm64", "dev")["verdict"], "works")
        # the watch's next merge keeps them where they are; a second retire adds no second record
        merged = watch.merge([], doc, [{"version": "dev", "ref": "dev", "channel": "dev", "form_studio": "1.0.0"}],
                             None, {})
        self.assertIn("retired-1.1.0", {e["app"] for e in merged["entries"]})
        again, moved2 = watch.retire(merged, ["1.1.0"], "again")
        self.assertEqual((len(again["retired"]), moved2["entries"]), (2, 0))

    def test_only_plain_release_numbers(self):
        with self.assertRaises(ValueError):
            watch.retire(self.doc(), ["dev"], "no")

    def test_the_command_writes_the_list_and_its_sha256(self):
        import argparse
        import hashlib
        d = Path(tempfile.mkdtemp(prefix="compat-retire-"))
        self.addCleanup(shutil.rmtree, d, True)
        f = d / "compat.json"
        f.write_text(json.dumps(self.doc()), encoding="utf-8")
        old = os.environ.pop("COMPAT_SIGNING_KEY", None)
        try:
            watch.cmd_retire(argparse.Namespace(file=str(f), app=["1.1.0"], reason="r", out=""))
        finally:
            if old is not None:
                os.environ["COMPAT_SIGNING_KEY"] = old
        body = f.read_bytes()
        self.assertIn("retired-1.1.0", body.decode())
        self.assertEqual((d / "compat.json.sha256").read_text().split()[0], hashlib.sha256(body).hexdigest())


class SingleFilePrograms(unittest.TestCase):
    """A jar (or a single file) is the program whatever upstream calls it: freerouting-2.6.0.jar under a lock whose
    pattern names freerouting-2.5.0.jar."""

    def test_the_kept_jar_is_found_by_any_name(self):
        from form.modules import apps
        d = Path(tempfile.mkdtemp(prefix="compat-jar-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "freerouting-2.6.0.jar").write_bytes(b"PK")
        self.assertIsNone(apps.find_exe(d, ["freerouting-2.5.0.jar"]))              # the pattern alone misses it
        self.assertEqual(apps.find_exe(d, ["freerouting-2.5.0.jar"], "jar").name, "freerouting-2.6.0.jar")
        self.assertEqual(apps.find_exe(d, ["freerouting-2.6.0.jar"], "jar").name, "freerouting-2.6.0.jar")
        (d / "other.jar").write_bytes(b"PK")                                          # two jars: never a guess
        self.assertIsNone(apps.find_exe(d, ["freerouting-2.5.0.jar"], "jar"))
        self.assertIsNone(apps.find_exe(d, ["x.app/x"], "zip"))                       # archives keep their patterns

    def test_installing_a_renamed_jar(self):
        from form.modules import apps
        d = Path(tempfile.mkdtemp(prefix="compat-jar-install-"))
        self.addCleanup(shutil.rmtree, d, True)
        src = d / "freerouting-2.6.0.jar"
        src.write_bytes(b"PK\x03\x04")
        dest = d / "out"
        apps.unpack("jar", src, dest, {"format": "jar", "exe": ["freerouting-2.5.0.jar"]}, None, None)
        self.assertEqual(apps.find_exe(dest, ["freerouting-2.5.0.jar"], "jar"), dest / "freerouting-2.6.0.jar")


class Smoke(unittest.TestCase):
    @unittest.skipIf(sys.platform == "win32", "a shell script stands in for the program")
    def test_the_build_commit_is_read_from_the_programs_own_report(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "openscad"
            exe.write_text("#!/bin/sh\necho 'OpenSCAD Version: 2026.11.30 (git edbc49b3)'\n", encoding="utf-8")
            exe.chmod(0o755)
            self.assertEqual(smoke.build_commit(str(exe)), "edbc49b3")
            exe.write_text("#!/bin/sh\necho 'OpenSCAD Version: 2021.01'\n", encoding="utf-8")
            self.assertEqual(smoke.build_commit(str(exe)), "")
        self.assertEqual(smoke.build_commit(str(Path(d) / "gone")), "")

    def test_reference_parts_are_closed_prisms(self):
        d = Path(tempfile.mkdtemp(prefix="compat-parts-"))
        self.addCleanup(shutil.rmtree, d, True)
        ps = smoke.parts(d)
        self.assertEqual([p[0] for p in ps], ["cube20", "cyl20x10", "star24x15"])
        self.assertEqual(ps[0][1].read_text(encoding="utf-8").count("facet normal"), 16)

    def test_gcode_invariants_against_a_baseline(self):
        d = Path(tempfile.mkdtemp(prefix="compat-gcode-"))
        self.addCleanup(shutil.rmtree, d, True)
        (d / "p.gcode").write_text("M140 S60\nM104 S220\nM109 S220\nG1 X1\n", encoding="utf-8")
        base = json.loads((ROOT / "scripts" / "compat" / "baselines.json").read_text(encoding="utf-8"))["slicers"]["orca"]["cube20"]
        ok = smoke.slicer_checks("orca", "cube20", {"gcode": "p.gcode", "layers": 100, "time_s": 1150, "filament_g": 3.7},
                                 d, 20, base)
        self.assertTrue(all(c["ok"] for c in ok), ok)
        bad = smoke.slicer_checks("orca", "cube20", {"gcode": "p.gcode", "layers": 140, "time_s": 3000, "filament_g": 3.7},
                                  d, 20, base)
        self.assertEqual([c["name"] for c in bad if not c["ok"]], ["cube20: layers", "cube20: print time"])
        sane = smoke.slicer_checks("prusa", "cube20", {"gcode": "p.gcode", "layers": 100, "time_s": 1150,
                                                       "filament_g": 3.7}, d, 20, None)
        self.assertTrue(all("(sanity band)" in c["name"] for c in sane[:3]))
        missing = smoke.slicer_checks("orca", "cube20", {"layers": 100, "time_s": 1150, "filament_g": 3.7}, d, 20, base)
        self.assertFalse(missing[-1]["ok"])                                       # no G-code is not a pass

    def test_the_routing_smoke_switches_the_module_on_like_settings(self):
        d = Path(tempfile.mkdtemp(prefix="compat-route-"))
        self.addCleanup(shutil.rmtree, d, True)
        keep = {k: os.environ.get(k) for k in ("FORM_CONFIG", "FORM_DATA", "FORM_NO_UPDATE_CHECK")}
        try:
            cfg = smoke.routing_on("C:\\fr\\freerouting-2.6.0.jar", d)
            from form import use
            from form.board import specctra
            self.assertTrue(use.on("freerouting", cfg))
            self.assertTrue(use.on("freerouting", None), "written to studio.toml, as Settings › Modules does")
            self.assertIn("freerouting = true", (d / "studio.toml").read_text(encoding="utf-8"))
            self.assertEqual(cfg["cad"]["freerouting"], "C:/fr/freerouting-2.6.0.jar")
            self.assertNotIn("switched off", specctra.status(cfg).get("reason", ""))
            self.assertFalse(use.on("freerouting", {}), "off on a new install: the smoke test must switch it on")
        finally:
            for k, v in keep.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def test_the_ci_presets_with_their_own_slicer_table_stay_valid_toml(self):
        import tomllib
        d = Path(tempfile.mkdtemp(prefix="compat-cfg-"))
        self.addCleanup(shutil.rmtree, d, True)
        keep = {k: os.environ.get(k) for k in ("FORM_CONFIG", "FORM_DATA", "FORM_NO_UPDATE_CHECK", "FORM_TREE")}
        try:
            for kind in ("elegoo", "snapmaker", "prusa", "orca", "bambu"):
                with self.subTest(kind):
                    smoke._config(kind, "C:\\Program Files\\X\\x.exe", d)
                    t = tomllib.loads((d / "studio.toml").read_text(encoding="utf-8"))
                    app = t["slicer"]["app"] if kind == "bambu" else t["slicer"][kind]["app"]
                    self.assertEqual(app, "C:/Program Files/X/x.exe")
        finally:
            for k, v in keep.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def test_same_version(self):
        self.assertTrue(smoke.same_version("2.9.2.62", "02.09.02.62"))
        self.assertTrue(smoke.same_version("OrcaSlicer 2.5.3", "2.5.3"))
        self.assertFalse(smoke.same_version("2.5.1", "2.5.3"))
        self.assertFalse(smoke.same_version(None, "2.5.3"))


class SitePage(unittest.TestCase):
    """/compat/'s modules section, as site/build.py stamps it (site/js/compat.js draws the same in the browser)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "site" / "tools"))
        import compat_programs
        from test_neutral_names import NAMES
        cls.cp, cls.names = compat_programs, NAMES
        cls.lock = json.loads((ROOT / "form" / "modules" / "lock.json").read_text(encoding="utf-8"))

    def test_before_the_watch_has_run_it_says_so(self):
        h = self.cp.render(None, self.lock)
        self.assertIn("has not run yet", h)
        self.assertIn("Pinned version", h)
        self.assertNotIn("✅", h)
        self.assertIn(f"Slicing for Bambu printers · {self.lock['apps']['slicer.bambu']['version']}", h)
        self.assertIn("Board module · 10.0.8", h)
        self.assertNotIn(">slicer.", h)

    def test_a_run_shows_its_verdicts_by_module_name_only(self):
        import datetime as dt
        doc = json.loads((FIX / "compat-run-2026-11-28.json").read_text(encoding="utf-8"))
        doc["entries"].append({"program": "slicer.orca", "version": "2.5.4", "platform": "linux-x86_64", "app": "dev",
                               "verdict": "not_working", "date": doc["generated"], "step": "cube20: layers",
                               "message": "OrcaSlicer said: layers 140", "last_good": "2.5.3"})
        now = dt.datetime.fromisoformat(doc["generated"].replace("Z", "+00:00")) + dt.timedelta(hours=3)
        h = self.cp.render(doc, self.lock, now)
        self.assertIn("✅ Works", h)
        self.assertIn("❌ Not working on this version", h)
        self.assertIn("last good 2.5.3", h)
        self.assertIn("Slicing for most printers · 2.5.3", h)
        self.assertIn("Board module · 10.0.8", h)
        self.assertIn("not in this Form Studio version", h)                 # 1.1.0 has no board adapters
        self.assertIn("Form Studio stable <b>1.1.0</b>", h)
        visible = __import__("re").sub(r"<script\b.*?</script>", "", h, flags=__import__("re").S)
        self.assertIsNone(self.names.search(visible), self.names.search(visible))

    def test_old_results_are_never_shown_as_current(self):
        import datetime as dt
        doc = json.loads((FIX / "compat-run-2026-11-28.json").read_text(encoding="utf-8"))
        now = dt.datetime.fromisoformat(doc["generated"].replace("Z", "+00:00")) + dt.timedelta(days=5)
        h = self.cp.render(doc, self.lock, now)
        self.assertNotIn("✅ Works", h)
        self.assertIn("✅ Worked", h)
        self.assertIn("has not run for 5 days", h)


class AppendOnlyMirror(unittest.TestCase):
    def test_publish_refuses_to_delete_or_replace(self):
        import publish_mirror as pm
        for args in (("release", "delete", "modules-1.0.0"), ("release", "delete-asset", "t", "a"),
                     ("release", "upload", "t", "a", "--clobber"), ("release", "edit", "t"),
                     ("repo", "delete", "kaizensx/form-studio-modules"),
                     ("api", "repos/x/releases/1", "-X", "DELETE"), ("api", "-X", "PATCH", "repos/x/releases/1")):
            with self.assertRaises(pm.AppendOnly, msg=args):
                pm.gh(*args)
        pm.refuse_destructive(("release", "upload", "t", "a"))                    # adding is fine
        pm.refuse_destructive(("release", "view", "t", "--json", "assets"))


if __name__ == "__main__":
    unittest.main()
