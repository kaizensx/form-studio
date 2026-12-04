"""The smart setup and the updates module: what this computer has (inventory), what the person needs (the plan, the
disk check), parallel resumable downloads, offline bundles that refuse a wrong hash, the health check and repair,
company networks (proxy, CA, the TLS message), update channels, the rollout bucket, the swap helper and rollback,
and module updates that keep an older app on its own lock. Every test serves a file:// mirror from a temp folder
(tests/modules_fixture.py) and blocks the network."""
import hashlib
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import modules_fixture  # noqa: E402

from form import appupdate, config, installer, net, updates  # noqa: E402
from form.modules import (apps, doctor, inventory, lock, lockindex, mirror, offline, plan, prefetch,  # noqa: E402
                          verdicts)

POSIX = os.name != "nt"
EXE = "#!/bin/sh\necho 'Program 2.5.1'\n"


def _no_network(*a, **k):
    raise AssertionError("a test tried to use the network")


def cfg_for(tmp: Path) -> dict:
    c = {k: dict(v) for k, v in config.DEFAULTS.items()}
    c["data"]["dir"] = str(tmp / "data")
    c["_path"] = str(tmp / "studio.toml")
    return c


class IO:
    def __init__(self):
        self.lines, self.stop = [], False

    def say(self, t):
        self.lines.append(t)

    def cancelled(self):
        return self.stop


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-smart-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = cfg_for(self.tmp)
        self.m = modules_fixture.make(self.tmp / "modules", modules=("game.coacd",))
        self.lk = self.m["lk"]
        self.env = mock.patch.dict(os.environ, {"FORM_MODULES_LOCK": self.m["lock"], "FORM_MODULES_MIRROR": self.m["mirror"],
                                                "FORM_CONFIG": str(self.tmp / "studio.toml"),
                                                "FORM_DATA": str(self.tmp / "data"), "FORM_NO_COMPAT_CHECK": "1",
                                                "FORM_NO_DOCTOR": "1"})
        self.env.start()
        for k in ("FORM_MODULES_DIR", "FORM_MODULES_SEED", "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy",
                  "NO_PROXY", "no_proxy", "FORM_CA_FILE", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "FORM_FAKE_LATEST"):
            os.environ.pop(k, None)
        self.net = mock.patch("urllib.request.urlopen", _no_network)
        self.net.start()
        lock.ACCEPTED = None

    def tearDown(self):
        self.net.stop()
        self.env.stop()
        lock.ACCEPTED = None
        shutil.rmtree(self.tmp, ignore_errors=True)

    def app(self, aid="slicer.orca", version="2.5.1"):
        payload = modules_fixture.zip_of({"Prog/orca-slicer": EXE.encode(), "Prog/readme.txt": b"x" * 5000},
                                         {"Prog/orca-slicer": 0o755})
        return modules_fixture.add_app(self.tmp / "modules", self.lk, aid, payload, "zip", ["*/orca-slicer"],
                                       version=version)

    def rows(self, **over):
        """Survey rows shaped like installer.survey's, without detecting anything on this computer."""
        base = [
            {"id": "kernel", "label": "CAD kernel", "group": "engine", "status": "ok", "installable": False,
             "module": {"label": "CAD kernel", "kind": "builtin", "state": "ready"}},
            {"id": "parts", "label": "Standard parts", "group": "engine", "status": "ok", "installable": False,
             "module": {"label": "Standard parts module", "kind": "builtin", "state": "ready"}},
            {"id": "slicer.orca", "label": "OrcaSlicer", "group": "slicer", "status": "missing", "installable": True,
             "module": {"label": "Slicing module for most printers", "kind": "app", "state": "missing",
                        "size_bytes": 150_000_000}, "program": {"pinned": {"version": "2.5.1"}, "state": "missing"}},
            {"id": "slicer.bambu", "label": "Bambu Studio", "group": "slicer", "status": "missing", "installable": True,
             "module": {"label": "Slicing module for Bambu printers", "kind": "app", "state": "missing",
                        "size_bytes": 200_000_000}, "program": {"pinned": {"version": "2.9"}, "state": "missing"}},
            {"id": "kicad", "label": "KiCad", "group": "cad", "status": "missing", "installable": True,
             "module": {"label": "Board module", "kind": "app", "state": "missing", "size_bytes": 1_400_000_000},
             "program": {"pinned": {"version": "10"}, "state": "missing"}},
            {"id": "freerouting", "label": "Freerouting", "group": "cad", "status": "missing", "installable": True,
             "module": {"label": "Routing module", "kind": "app", "state": "missing", "size_bytes": 90_000_000}},
            {"id": "fea", "label": "Strength", "group": "engine", "status": "missing", "installable": True,
             "module": {"label": "Strength module", "kind": "env", "state": "missing", "size_bytes": 190_000_000}},
            {"id": "blender", "label": "Blender", "group": "cad", "status": "ok", "installable": False, "version": "5.2.3",
             "module": {"label": "Blender", "kind": "app", "state": "own"},
             "program": {"pinned": {"version": "5.2.3", "installed": False}, "own": {"path": "~/x", "on": False},
                         "state": "own", "compat": {"pinned": {"verdict": "untested"}, "own": {"verdict": "works"},
                                                    "text": "Your copy works"}}},
            {"id": "recon.learned", "label": "CAD-Recode", "group": "engine", "status": "missing", "installable": True,
             "noncommercial": True, "module": {"label": "Learned reconstruction module", "kind": "env",
                                               "state": "missing", "size_bytes": 4_000_000_000, "noncommercial": True}},
            {"id": "exemplars.cadevolve", "label": "Corpus", "group": "engine", "status": "missing", "installable": True,
             "module": {"label": "Example library module", "kind": "download", "state": "missing",
                        "size_bytes": 56_000_000}},
        ]
        for r in base:
            r.update(over.get(r["id"], {}))
        return base

    def project(self, pid, **p):
        d = Path(self.cfg["data"]["dir"]) / pid
        d.mkdir(parents=True, exist_ok=True)
        (d / "project.json").write_text(json.dumps({"id": pid, "purpose": "model", "recipe": "box", **p}), encoding="utf-8")
        return d


# ---- inventory ---------------------------------------------------------------------------------------------------

class Inventory(Base):
    def test_from_fixture_rows_with_the_copy_that_runs_and_its_verdict(self):
        rows = self.rows()
        progs = {p["id"]: p for p in inventory.programs(rows)}
        self.assertEqual(progs["blender"]["copy"], "own")
        self.assertEqual(progs["blender"]["verdict"], "works")          # the compat row's own verdict, not invented
        self.assertEqual(progs["slicer.orca"]["copy"], "none")
        self.assertFalse(progs["slicer.orca"]["found"])
        mods = {m["id"]: m for m in inventory.modules(rows, {"broken": [{"id": "fea"}]})}
        self.assertEqual(mods["kernel"]["state"], "builtin")
        self.assertEqual(mods["fea"]["state"], "missing")                # broken only matters once installed
        mods = {m["id"]: m for m in inventory.modules(self.rows(fea={"module": {"label": "S", "kind": "env",
                                                                                 "state": "ready"}}),
                                                       {"broken": [{"id": "fea"}]})}
        self.assertEqual(mods["fea"]["state"], "broken")

    def test_agents_are_only_what_the_detectors_found(self):
        rows = [{"id": "claude", "label": "Claude Code", "group": "ai", "status": "ok", "version": "2.1"},
                {"id": "claude.signin", "label": "Sign in", "group": "ai", "status": "ok"},
                {"id": "cursor", "label": "Cursor", "group": "agents", "status": "missing", "version": ""}]
        a = {x["id"]: x for x in inventory.agents(rows)}
        self.assertEqual(a["claude"], {"id": "claude", "label": "Claude Code", "found": True, "version": "2.1",
                                       "signed_in": True})
        self.assertFalse(a["cursor"]["found"])
        self.assertNotIn("model", json.dumps(a))                         # no model ids are made up here

    def test_cached_then_refreshed_and_no_network(self):
        rows = self.rows()
        with mock.patch.object(inventory, "machine", return_value={"os": "T", "disk_free_bytes": 1}) as mm, \
                mock.patch.object(inventory, "printers", return_value={"count": 0}):
            a = inventory.get(self.cfg, rows=rows)
            b = inventory.get(self.cfg, rows=rows)
            c = inventory.get(self.cfg, refresh=True, rows=rows)
        self.assertFalse(a["cached"])
        self.assertTrue(b["cached"])
        self.assertFalse(c["cached"])
        self.assertEqual(mm.call_count, 2)
        inventory.invalidate(self.cfg)
        self.assertFalse((apps.root(self.cfg) / inventory.FILE).exists())

    def test_the_machine_says_what_it_found(self):
        m = inventory.machine(self.cfg)
        for k in ("os", "os_version", "arch", "platform", "ram_bytes", "gpu", "metal", "cuda", "disk_free_bytes",
                  "writable"):
            self.assertIn(k, m)
        self.assertTrue(m["writable"])
        self.assertGreater(m["disk_free_bytes"], 0)


# ---- the plan ----------------------------------------------------------------------------------------------------

class Plan(Base):
    def compute(self, rows=None, **cfg_over):
        for k, v in cfg_over.items():
            sect, key = k.split(".")
            self.cfg.setdefault(sect, {})[key] = v
        inv = {"modules": [], "printers": {"brands": []}}
        return plan.compute(self.cfg, rows or self.rows(), inv)

    def test_have_need_optional_with_size_time_and_why(self):
        p = self.compute()
        have = {i["id"] for i in p["have"]}
        self.assertTrue({"kernel", "parts"} <= have)
        self.assertEqual(p["need"], [])                                  # a 3D-model person needs nothing more
        opt = {i["id"]: i for i in p["optional"]}
        self.assertIn("fea", opt)
        self.assertGreater(opt["fea"]["size_bytes"], 0)
        self.assertGreater(opt["fea"]["seconds"], 0)
        self.assertTrue(opt["fea"]["why"])
        self.assertFalse(p["speed"]["measured"])                         # the time is said to be assumed

    def test_printing_with_a_bambu_printer_needs_the_bambu_slicer(self):
        self.project("p1", purpose="print", printer={"kind": "bambu", "machine": "Bambu Lab X1 Carbon"})
        p = self.compute(**{"general.capabilities": ["core", "parts", "print"]})
        need = {i["id"]: i for i in p["need"]}
        self.assertIn("slicer.bambu", need)
        self.assertNotIn("slicer.orca", need)
        self.assertIn("Bambu", need["slicer.bambu"]["why"])
        self.assertIn("slicer.bambu", p["run"])

    def test_printing_without_a_brand_gets_the_slicer_for_most_printers(self):
        p = self.compute(**{"general.capabilities": ["core", "parts", "print"]})
        self.assertEqual([i["id"] for i in p["need"]], ["slicer.orca"])
        p = self.compute(**{"general.capabilities": ["core", "parts", "print"], "setup.printer_brand": "bambu"})
        self.assertEqual([i["id"] for i in p["need"]], ["slicer.bambu"])

    def test_boards_assemblies_and_studies_from_the_designs(self):
        self.project("board1", board={"file": "b.kicad_pcb"})
        d = self.project("strong")
        (d / "artifacts" / "studies" / "strength.s1").mkdir(parents=True)
        src = Path(self.cfg["data"]["dir"]) / ".sources"
        src.mkdir(parents=True)
        (src / "abc.py").write_text("class D:\n    def assembly(self):\n        pass\n", encoding="utf-8")
        self.project("asm", recipe="src:abc")
        use = plan.usage(self.cfg)
        self.assertEqual((use["boards"], use["assemblies"], use["studies"]), (1, 1, {"strength": 1}))
        p = self.compute()
        need = {i["id"] for i in p["need"]}
        self.assertTrue({"kicad", "fea"} <= need)
        self.assertIn("freerouting", {i["id"] for i in p["optional"]})

    def test_a_non_commercial_module_is_never_in_the_one_click_run(self):
        with mock.patch.object(plan, "_wants", return_value={"recon.learned": ("need", "x"), "fea": ("need", "y")}):
            p = self.compute()
        self.assertEqual(p["run"], ["fea"])
        self.assertEqual(p["licence_first"], ["recon.learned"])

    def test_broken_and_outdated_are_needed_again(self):
        rows = self.rows(fea={"status": "ok", "module": {"label": "Strength module", "kind": "env", "state": "update",
                                                         "size_bytes": 1}})
        with mock.patch.object(plan, "_wants", return_value={"fea": ("need", "Strength")}):
            p = plan.compute(self.cfg, rows, {"modules": [], "printers": {}})
        self.assertEqual(p["need"][0]["state"], "update")
        self.assertIn("newer copy", p["need"][0]["why"])

    def test_brand_of_names(self):
        self.assertEqual(plan.brand_of("Bambu Lab P1S 0.4 nozzle"), "bambu")
        self.assertEqual(plan.brand_of("Original Prusa MK4S"), "prusa")
        self.assertEqual(plan.brand_of("Creality Ender-3 V3"), "orca")
        self.assertEqual(plan.brand_of("My printer"), "")
        self.assertEqual(plan.slicer_for("orca"), "slicer.orca")

    def test_the_measured_speed_is_used(self):
        plan.record_speed(self.cfg, 50_000_000, 2.0)
        bps, measured = plan.speed(self.cfg)
        self.assertTrue(measured)
        self.assertAlmostEqual(bps, 25e6)


class DiskCheck(Base):
    def test_too_little_room_is_refused_with_numbers(self):
        with mock.patch.object(inventory, "disk", return_value=(1_000_000_000, 10**12)):
            d = plan.disk_check(self.cfg, [{"size_bytes": 2_000_000_000, "kind": "env"}])
        self.assertFalse(d["ok"])
        self.assertIn("6.5 GB", d["message"])
        self.assertIn("1.0 GB is free", d["message"])

    def test_enough_room_and_nothing_to_download(self):
        with mock.patch.object(inventory, "disk", return_value=(100 * 10**9, 10**12)):
            self.assertTrue(plan.disk_check(self.cfg, [{"size_bytes": 10**9, "kind": "app"}])["ok"])
        self.assertTrue(plan.disk_check(self.cfg, [])["ok"])
        self.assertEqual(plan.disk_check(self.cfg, [])["need_bytes"], 0)


# ---- downloads ahead ---------------------------------------------------------------------------------------------

class Prefetch(Base):
    def test_parallel_then_the_install_reads_the_seed(self):
        self.app()
        seen = {}
        got = prefetch.run(["game.coacd", "slicer.orca"], self.cfg,
                           report=lambda sid, d, t: seen.__setitem__(sid, (d, t)))
        self.assertEqual(got["errors"], {})
        self.assertEqual({k: v[0] == v[1] for k, v in seen.items()}, {"game.coacd": True, "slicer.orca": True})
        dl = prefetch.folder(self.cfg, self.lk["tag"])
        self.assertTrue(any(dl.iterdir()))
        # the mirror is gone now: the install still works from the files fetched ahead
        shutil.rmtree(self.m["dir"])
        msg = apps.install("slicer.orca", self.cfg, IO())
        self.assertIn("is ready", msg)
        prefetch.clean(self.cfg, ["slicer.orca"])
        self.assertFalse(any(n.name.startswith("slicer-orca") for n in dl.iterdir()) if dl.exists() else False)

    def test_a_dropped_download_resumes_where_it_stopped(self):
        e = self.app()
        dest = self.tmp / "dl"
        dest.mkdir()
        full = (self.m["dir"] / e["name"]).read_bytes()
        (dest / (e["name"] + ".part")).write_bytes(full[:1000])       # what an earlier attempt got
        opened = []
        real = mirror._open

        def spy(url, offset=0):
            opened.append(offset)
            return real(url, offset)
        with mock.patch.object(mirror, "_open", spy):
            p = mirror.fetch(e, dest, self.lk["tag"], IO(), self.lk, resume=True)
        self.assertEqual(opened, [1000])
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), e["sha256"])

    def test_a_cancel_keeps_the_part_for_next_time(self):
        e = self.app()
        dest = self.tmp / "dl"
        io = IO()
        io.stop = True
        with self.assertRaises(mirror.MirrorError):
            mirror.fetch(e, dest, self.lk["tag"], io, self.lk, resume=True)
        self.assertTrue((dest / (e["name"] + ".part")).exists())
        with self.assertRaises(mirror.MirrorError):
            mirror.fetch(e, self.tmp / "dl2", self.lk["tag"], io, self.lk)     # not resumable: nothing left
        self.assertFalse((self.tmp / "dl2" / (e["name"] + ".part")).exists())

    def test_a_wrong_part_is_never_kept(self):
        e = self.app()
        (self.m["dir"] / e["name"]).write_bytes(b"not the file")
        got = prefetch.run(["slicer.orca"], self.cfg)
        self.assertIn("slicer.orca", got["errors"])
        dl = prefetch.folder(self.cfg, self.lk["tag"])
        self.assertFalse((dl / e["name"]).exists())


# ---- offline bundles ----------------------------------------------------------------------------------------------

class OfflineBundle(Base):
    def test_round_trip_then_installs_without_the_mirror(self):
        self.app()
        out = self.tmp / "usb" / "modules.zip"
        made = offline.make(out, ["slicer.orca", "game.coacd"], None, self.cfg)
        self.assertEqual(made["files"], 5)                                 # the program, two wheels, Python, uv
        info = offline.read(out.parent)                                    # a folder (a USB drive) finds the zip
        self.assertEqual(info["tag"], self.lk["tag"])
        res = offline.install(out.parent, self.cfg)
        self.assertEqual(res["imported"], made["files"])
        shutil.rmtree(self.m["dir"])                                       # offline from here on
        self.assertIn("is ready", apps.install("slicer.orca", self.cfg, IO()))
        self.assertGreater(offline.stored(self.cfg)["files"], 0)
        offline.forget(self.cfg)
        self.assertEqual(offline.stored(self.cfg)["files"], 0)

    def test_one_wrong_hash_refuses_the_whole_bundle(self):
        e = self.app()
        out = self.tmp / "b.zip"
        offline.make(out, ["slicer.orca"], None, self.cfg)
        bad = self.tmp / "bad.zip"
        with zipfile.ZipFile(out) as zin, zipfile.ZipFile(bad, "w") as zout:
            for it in zin.infolist():
                data = zin.read(it)
                if it.filename == "files/" + e["name"]:
                    data = data[:-1] + bytes([data[-1] ^ 1])
                zout.writestr(it, data)
        with self.assertRaises(offline.BundleError) as c:
            offline.install(bad, self.cfg)
        self.assertIn("refused", str(c.exception))
        self.assertEqual(offline.stored(self.cfg)["files"], 0)            # nothing kept

    def test_a_file_the_lock_does_not_name_is_refused(self):
        self.app()
        out = self.tmp / "b.zip"
        offline.make(out, ["slicer.orca"], None, self.cfg)
        with zipfile.ZipFile(out, "a") as z:
            z.writestr("files/evil.sh", b"rm -rf /")
        with self.assertRaises(offline.BundleError) as c:
            offline.install(out, self.cfg)
        self.assertIn("does not name it", str(c.exception))

    def test_bundle_for_another_platform(self):
        other = next(p for p in lock.PLATFORMS if p != lock.platform_key())
        with self.assertRaises(offline.BundleError):
            offline.make(self.tmp / "x.zip", ["game.coacd"], other, self.cfg)   # the fixture has no build there


# ---- the health check ---------------------------------------------------------------------------------------------

@unittest.skipUnless(POSIX, "the stand-in program is a shell script")
class Doctor(Base):
    def test_a_changed_file_is_broken_and_repair_reinstalls_it(self):
        self.app()
        apps.install("slicer.orca", self.cfg, IO())
        h = doctor.run(self.cfg)
        self.assertTrue(h["ok"], h)
        got = apps.installed("slicer.orca", self.cfg)
        Path(got["folder"], "Prog", "readme.txt").write_bytes(b"tampered")
        h = doctor.run(self.cfg)
        self.assertFalse(h["ok"])
        self.assertEqual(h["repairable"], ["slicer.orca"])
        self.assertIn("changed", h["broken"][0]["why"])
        inst = installer.Installer(self.cfg)
        job = inst.repair(h["repairable"], start=False)
        with mock.patch.object(installer, "survey", return_value=[]):
            job.run()
        self.assertEqual(job.state, "done", job.public()["log"])
        self.assertTrue(doctor.run(self.cfg)["ok"])

    def test_a_program_that_does_not_start_is_broken(self):
        self.app()
        apps.install("slicer.orca", self.cfg, IO())
        exe = Path(apps.installed("slicer.orca", self.cfg)["exe"])
        exe.write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
        doctor.write_manifest(exe.parent.parent)                           # the files match; it just fails
        h = doctor.run(self.cfg)
        self.assertEqual([b["id"] for b in h["broken"]], ["slicer.orca"])
        self.assertIn("did not start", h["broken"][0]["why"])

    def test_a_folder_installed_before_manifests_is_a_baseline(self):
        d = self.tmp / "f"
        d.mkdir()
        (d / "a").write_text("1", encoding="utf-8")
        v = doctor.verify_folder(d)
        self.assertTrue(v["ok"] and v["baseline"])
        (d / "a").write_text("2", encoding="utf-8")
        self.assertEqual(doctor.verify_folder(d)["changed"], ["a"])

    def test_the_data_folder_and_due(self):
        h = doctor.run(self.cfg, smoke_tests=False)
        self.assertTrue(h["folder"]["writable"])
        self.assertFalse(doctor.due(self.cfg) and os.environ.get("FORM_NO_DOCTOR") != "1")
        with self.assertRaises(installer.InstallError):                    # not ours: never repaired
            installer.Installer(self.cfg).repair(["blender"])


# ---- company networks ----------------------------------------------------------------------------------------------

class Network(Base):
    def test_proxy_from_the_environment_and_no_proxy(self):
        with mock.patch.dict(os.environ, {"HTTPS_PROXY": "http://proxy.corp:3128", "NO_PROXY": ".corp.example,localhost"}):
            px = net.proxies({})
        self.assertEqual((px["https"], px["source"]), ("http://proxy.corp:3128", "environment"))
        self.assertTrue(net.bypass("git.corp.example", px["no_proxy"]))
        self.assertTrue(net.bypass("corp.example", px["no_proxy"]))
        self.assertFalse(net.bypass("github.com", px["no_proxy"]))
        self.assertTrue(net.bypass("127.0.0.1:8080", ""))

    def test_settings_win_and_the_password_is_never_shown(self):
        cfg = {"network": {"proxy": "http://me:secret@proxy:8080", "no_proxy": "*"}}
        with mock.patch.dict(os.environ, {"HTTPS_PROXY": "http://other:1"}):
            self.assertEqual(net.proxies(cfg)["source"], "settings")
        d = net.describe(cfg)
        self.assertNotIn("secret", json.dumps(d))
        self.assertIn("***", d["proxy"]["url"])

    def test_the_opener_uses_the_proxy_unless_bypassed(self):
        cfg = {"network": {"proxy": "http://proxy:8080", "no_proxy": "internal.example"}}
        o = net.opener("https://github.com/x", cfg)
        ph = next(h for h in o.handlers if h.__class__.__name__ == "ProxyHandler")
        self.assertEqual(ph.proxies.get("https"), "http://proxy:8080")
        o = net.opener("https://internal.example/x", cfg)
        # direct: no handler carries a proxy (an empty ProxyHandler adds no proxy methods; the default is not added)
        self.assertFalse([h for h in o.handlers if getattr(h, "proxies", None)])

    def test_a_company_ca_file_is_trusted_in_addition(self):
        import certifi
        ca = self.tmp / "corp.pem"
        shutil.copy(certifi.where(), ca)
        net.reset()
        self.assertEqual(net.custom_ca({"network": {"ca_file": str(ca)}}), str(ca))
        ctx = net.ssl_context({"network": {"ca_file": str(ca)}})
        self.assertIsInstance(ctx, ssl.SSLContext)
        self.assertIn("corp.pem", net.describe({"network": {"ca_file": str(ca)}})["trust"]["text"])
        self.assertTrue(net.describe({"network": {"ca_file": str(self.tmp / 'nope.pem')}})["problems"])
        net.reset()

    def test_tls_interception_says_what_to_do(self):
        e = urllib.error.URLError(ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] self signed "
                                                                   "certificate in certificate chain"))
        self.assertTrue(net.is_tls_failure(e))
        msg = net.plain_error(e, "github.com")
        self.assertIn("replaces HTTPS certificates", msg)
        self.assertIn("Settings › Updates & network", msg)

    def test_the_mirror_reports_a_tls_failure_in_those_words(self):
        os.environ.pop("FORM_MODULES_MIRROR")

        def tls(req, timeout=None, **kw):
            raise urllib.error.URLError(ssl.SSLCertVerificationError(1, "CERTIFICATE_VERIFY_FAILED"))
        with mock.patch("urllib.request.urlopen", tls):
            with self.assertRaises(mirror.MirrorError) as c:
                mirror.fetch(self.lk["files"][0], self.tmp / "x", self.lk["tag"])
        self.assertIn("add your company's CA", str(c.exception).replace("Add", "add"))


# ---- updates -------------------------------------------------------------------------------------------------------

def rel(tag, pre=False, body="", assets=()):
    return {"tag_name": tag, "prerelease": pre, "draft": False, "body": body, "name": tag, "html_url": "u",
            "assets": [{"name": a, "browser_download_url": "file:///" + a, "size": 1} for a in assets]}


class Channels(unittest.TestCase):
    def test_one_release_line_whatever_the_old_setting(self):
        rs = [rel("v1.2.0"), rel("v1.3.0-preview.1", pre=True), rel("v1.3.0-dev.4", pre=True), rel("v1.1.0"),
              rel("v1.4.0-dev.1")]                                   # a suffixed tag, even unflagged, is never offered
        for chan in ("stable", "preview", "dev"):
            self.assertEqual(updates.pick(rs, chan)["tag_name"], "v1.2.0", chan)
            self.assertEqual(updates.channel({"updates": {"channel": chan}}), "stable")
        self.assertEqual(updates.channel({"updates": {"channel": "nightly"}}), "stable")


class Rollout(unittest.TestCase):
    def test_stable_bucket_and_percentage(self):
        with tempfile.TemporaryDirectory() as d:
            b1 = updates.bucket(d, "1.3.0")
            self.assertEqual(b1, updates.bucket(d, "1.3.0"))               # stable for a release
            self.assertTrue(0 <= b1 < 100)
            self.assertEqual(updates.in_rollout(d, "1.3.0", {})[0], True)  # no rollout field: everyone
            self.assertEqual(updates.in_rollout(d, "1.3.0", {"rollout": 0})[0], False)
            self.assertEqual(updates.in_rollout(d, "1.3.0", {"rollout": 100})[0], True)
            self.assertEqual(updates.in_rollout(d, "1.3.0", {"rollout": b1 + 1})[0], True)
            self.assertEqual(updates.in_rollout(d, "1.3.0", {"rollout": b1})[0], False)
            self.assertEqual(updates.release_meta('notes <!-- form-release: {"rollout": 25} --> more'), {"rollout": 25})

    def test_a_held_release_is_not_offered_and_says_why(self):
        with tempfile.TemporaryDirectory() as d:
            latest = {"version": "99.0.0", "meta": {"rollout": 0}, "assets": [], "notes": ""}
            out = updates._finish({"current": "1.0.0", "data_dir": d}, latest, 1)
            self.assertFalse(out["available"])
            self.assertEqual(out["held"]["rollout"], 0)

    def test_the_id_is_never_in_a_request(self):
        sent = []

        def fake(req, timeout=None, **kw):
            sent.append((req.full_url, dict(req.headers)))
            raise urllib.error.URLError("offline")
        with tempfile.TemporaryDirectory() as d, mock.patch("urllib.request.urlopen", fake), \
                mock.patch.dict(os.environ, {"FORM_NO_UPDATE_CHECK": ""}):
            iid = updates.install_id(d)
            updates.check({"data": {"dir": d}, "updates": {"check": True}}, force=True, data_dir=d)
        self.assertTrue(sent)
        self.assertNotIn(iid, json.dumps(sent))


@unittest.skipUnless(POSIX, "the helper is a shell script here (Windows writes a .cmd)")
class ApplyAndRollback(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {appupdate.TEST_FILES_ENV: "1"})     # the release is served from file://
        p.start()
        self.addCleanup(p.stop)

    def make_release(self):
        app = self.tmp / "release" / "Form Studio"
        app.mkdir(parents=True)
        (app / "form").write_text("new\n", encoding="utf-8")
        arc = self.tmp / "FORM-test.tar.gz"
        subprocess.run(["tar", "-czf", str(arc), "-C", str(app.parent), app.name], check=True)
        sha = hashlib.sha256(arc.read_bytes()).hexdigest()
        sums = self.tmp / "SHA256SUMS"
        sums.write_text(f"{sha}  {arc.name}\n", encoding="utf-8")
        return {"available": True, "latest": "9.9.9", "download": {"name": arc.name, "url": arc.as_uri()},
                "sums_url": sums.as_uri(), "release": {"notes": "x"}}, arc

    def test_download_check_stage_apply_then_roll_back(self):
        # the whole path, from the release to the swap and back (the helper itself: tests/test_appupdate_apply.py)
        info, arc = self.make_release()
        got = appupdate.prepare(self.cfg, info)
        self.assertTrue(Path(got["staged"]).is_dir())
        current = self.tmp / "installed" / "Form Studio"
        current.mkdir(parents=True)
        (current / "form").write_text("old\n", encoding="utf-8")
        d = Path(self.cfg["data"]["dir"]) / ".updates"

        def swap(fn):
            p = subprocess.Popen(["true"])                                 # the app: a process that has ended
            p.wait()
            with mock.patch.object(appupdate, "current_location", return_value=current), \
                    mock.patch.object(sys, "executable", str(current / "form")):
                out = fn(self.cfg, start=False, pid=p.pid)
            r = subprocess.run(["/bin/sh", out["script"]], env=appupdate.helper_env(), cwd=str(d), timeout=60,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (d / appupdate.LOG).read_text(encoding="utf-8"))
            return out
        with mock.patch.object(appupdate, "current_location", return_value=current):
            with self.assertRaises(appupdate.UpdateError):
                appupdate.apply(self.cfg, busy="a design is building")             # never mid-job
        swap(appupdate.apply)
        self.assertEqual((current / "form").read_text(encoding="utf-8"), "new\n")
        here = updates.__version__
        with mock.patch.object(updates, "__version__", "9.9.9"):                     # the new version's first start
            st = appupdate.status(self.cfg)
            self.assertEqual(st["previous"]["version"], here)
            self.assertEqual(st["outcome"]["state"], "ok")
            self.assertIsNone(st["pending"])
            swap(appupdate.rollback)
        self.assertEqual((current / "form").read_text(encoding="utf-8"), "old\n")

    def test_a_wrong_hash_or_no_sums_is_refused(self):
        info, arc = self.make_release()
        (self.tmp / "SHA256SUMS").write_text("0" * 64 + f"  {arc.name}\n", encoding="utf-8")
        with self.assertRaises(appupdate.UpdateError) as c:
            appupdate.prepare(self.cfg, info)
        self.assertIn("SHA-256", str(c.exception))
        with self.assertRaises(appupdate.UpdateError):
            appupdate.prepare(self.cfg, {**info, "sums_url": ""})

    def test_a_signature_that_is_there_must_verify(self):
        self.assertTrue(appupdate.acceptable({"signed": False}))
        self.assertTrue(appupdate.acceptable({"signed": True, "valid": True}))
        self.assertFalse(appupdate.acceptable({"signed": True, "valid": False}))

    def test_a_signed_copy_never_takes_an_unsigned_update(self):
        signed = {"signed": True, "valid": True, "kind": "developer-id"}
        self.assertFalse(appupdate.acceptable({"signed": False}, running=signed))
        self.assertTrue(appupdate.acceptable({"signed": True, "valid": True}, running=signed))
        self.assertTrue(appupdate.acceptable({"signed": False}, running={"signed": False, "valid": False}))  # ad hoc
        self.assertTrue(appupdate.acceptable({"signed": False}, running={"signed": True, "valid": False}))
        info, _arc = self.make_release()
        with mock.patch.object(appupdate, "running_signature", return_value=signed):
            with self.assertRaises(appupdate.UpdateError) as c:
                appupdate.prepare(self.cfg, info)
        self.assertIn("signed and the update is not", str(c.exception))
        self.assertFalse((Path(self.cfg["data"]["dir"]) / ".updates" / "pending.json").exists())

    def test_downloads_come_only_from_the_release_hosts(self):
        ok = ("https://github.com/kaizensx/form-studio/releases/download/v1.0.0/FORM-macos-arm64.zip",
              "https://objects.githubusercontent.com/github-production-release-asset/1/2?x=y",
              "https://release-assets.githubusercontent.com/github-production-release-asset/1/2")
        bad = ("http://github.com/kaizensx/form-studio/releases/download/v1.0.0/x.zip",
               "https://github.com/kaizensx/other/releases/download/v1.0.0/x.zip",
               "https://github.com/kaizensx/form-studio/archive/x.zip",
               "https://evil.example/kaizensx/form-studio/releases/x.zip",
               "https://github.com.evil.example/kaizensx/form-studio/releases/x.zip",
               "https://user@github.com/kaizensx/form-studio/releases/x.zip",
               "https://objects.githubusercontent.com:8443/x", "ftp://objects.githubusercontent.com/x", "")
        for u in ok:
            self.assertTrue(appupdate.allowed_url(u), u)
        for u in bad:
            self.assertFalse(appupdate.allowed_url(u), u)
        self.assertTrue(appupdate.allowed_url("file:///tmp/x"))                         # this class sets the test env
        with mock.patch.dict(os.environ, {appupdate.TEST_FILES_ENV: ""}):
            self.assertFalse(appupdate.allowed_url("file:///tmp/x"))
            with self.assertRaises(appupdate.UpdateError):
                appupdate.prepare(self.cfg, self.make_release()[0])
        with self.assertRaises(appupdate.UpdateError):                                  # refused before any request
            appupdate._open("https://evil.example/x")

    def test_a_redirect_outside_the_release_hosts_is_refused(self):
        class R:
            status, closed = 200, False

            def geturl(self):
                return "https://evil.example/x.zip"

            def close(self):
                R.closed = True
        with mock.patch.object(net, "urlopen", return_value=R()):
            with self.assertRaises(appupdate.UpdateError) as c:
                appupdate._open("https://github.com/kaizensx/form-studio/releases/download/v1.0.0/x.zip")
        self.assertIn("redirected", str(c.exception))
        self.assertTrue(R.closed)

    def test_state_left_by_another_version_is_cleared(self):
        info, _arc = self.make_release()
        got = appupdate.prepare(self.cfg, info)
        d = Path(self.cfg["data"]["dir"]) / ".updates"
        self.assertTrue((d / "pending.json").exists())
        # two versions that are not the one running, whatever it is (the app's own version moves at every release)
        older, newer = [v for v in ("0.0.1", "0.0.2", "0.0.3") if v != updates.__version__][:2]
        (d / "previous.json").write_text(json.dumps({"version": older, "folder": str(self.tmp),
                                                     "replaced_by": newer}), encoding="utf-8")
        self.assertIsNotNone(appupdate.status(self.cfg)["pending"])                    # made by this version: kept
        self.assertIsNone(appupdate.status(self.cfg)["previous"])                       # newer is not running: cleared
        self.assertFalse((d / "previous.json").exists())
        with mock.patch.object(updates, "__version__", "0.0.1"):                       # replaced by hand since
            self.assertEqual(appupdate.reconcile(self.cfg), ["pending"])
            self.assertIsNone(appupdate.status(self.cfg)["pending"])
        self.assertFalse((d / "pending.json").exists())
        self.assertFalse(Path(got["staged"]).exists())
        # a pending update for the version that is already running is stale too
        with mock.patch.object(updates, "__version__", "9.9.9"):
            appupdate.prepare(self.cfg, info)                                           # 9.9.9 made it, for 9.9.9
            self.assertEqual(appupdate.reconcile(self.cfg), ["pending"])

    def test_windows_helper_waits_swaps_and_restores_on_failure(self):
        s = appupdate.win_swap_script()
        self.assertIn('tasklist /FI "PID eq %FU_PID%"', s)
        self.assertIn('move "%FU_APP%" "%FU_OLD%"', s)
        self.assertIn('move "%FU_OLD%" "%FU_APP%"', s)


# ---- module updates ------------------------------------------------------------------------------------------------

class ModuleUpdates(Base):
    def index(self, entries):
        p = self.tmp / "index.json"
        p.write_text(json.dumps({"schema": 1, "locks": entries}), encoding="utf-8")
        os.environ["FORM_MODULES_INDEX"] = p.as_uri()

    def newer_lock(self, tag, version):
        lk2 = json.loads(json.dumps(self.lk))
        lk2["tag"] = tag
        root2 = self.tmp / tag
        (root2 / "mirror").mkdir(parents=True)
        payload = modules_fixture.zip_of({"Prog/orca-slicer": EXE.encode()}, {"Prog/orca-slicer": 0o755})
        modules_fixture.add_app(root2, lk2, "slicer.orca", payload, "zip", ["*/orca-slicer"], version=version)
        raw = (root2 / "lock.json").read_bytes()
        return {"tag": tag, "sha256": hashlib.sha256(raw).hexdigest(), "url": (root2 / "lock.json").as_uri()}

    def tearDown(self):
        os.environ.pop("FORM_MODULES_INDEX", None)
        super().tearDown()

    def test_an_old_app_is_still_served_its_lock(self):
        idx = {"locks": [{"tag": "modules-1.0.0", "app": ">=1.0.0,<1.1.0"},
                         {"tag": "modules-1.1.0", "app": ">=1.1.0,<1.3.0"},
                         {"tag": "modules-1.2.0", "app": ">=1.2.0,<1.4.0"}]}
        self.assertEqual(lockindex.choose(idx, "1.0.3")["tag"], "modules-1.0.0")
        self.assertEqual(lockindex.choose(idx, "1.1.0")["tag"], "modules-1.1.0")
        self.assertEqual(lockindex.choose(idx, "1.2.0-dev")["tag"], "modules-1.2.0")
        self.assertIsNone(lockindex.choose(idx, "0.9.0"))

    def test_a_program_moves_only_when_compat_says_it_works(self):
        self.app(version="2.5.1")
        e = self.newer_lock("modules-test2", "2.6.0")
        self.index([{**e, "app": ">=0.0.1"}])
        c = lockindex.check(self.cfg, force=True)
        ch = {x["id"]: x for x in c["changes"]}
        self.assertEqual((ch["slicer.orca"]["from"], ch["slicer.orca"]["to"]), ("2.5.1", "2.6.0"))
        self.assertFalse(ch["slicer.orca"]["allowed"])                    # untested: stays where it is
        self.assertIsNone(lockindex.accept(self.cfg)["accepted"])
        with mock.patch.object(verdicts, "verdict", return_value="works"):
            out = lockindex.accept(self.cfg)
        self.assertEqual(out["accepted"]["ids"], ["slicer.orca"])
        self.assertEqual(lock.app_version("slicer.orca"), "2.6.0")
        self.assertEqual(lock.app_version("slicer.orca", None, lock.read_bundled()), "2.5.1")   # shipped stays
        entry = next(f for f in lock.load()["files"] if f["name"].startswith("slicer-orca-2.6.0"))
        self.assertEqual(entry.get("tag"), "modules-test2")                # fetched from the tag it lives under
        # another app version on this data folder goes back to its own shipped lock
        with mock.patch("form.__version__", "0.0.9"):
            lockindex.activate(self.cfg)
        self.assertIsNone(lock.ACCEPTED)
        lockindex.activate(self.cfg)
        lockindex.revert(self.cfg)
        self.assertEqual(lock.app_version("slicer.orca"), "2.5.1")

    def test_the_version_the_shipped_lock_pins_is_kept_beside_the_new_one(self):
        self.app(version="2.5.1")
        apps.install("slicer.orca", self.cfg, IO())
        e = self.newer_lock("modules-test2", "2.6.0")
        self.index([{**e, "app": ">=0.0.1"}])
        with mock.patch.object(verdicts, "verdict", return_value="works"):
            lockindex.accept(self.cfg)
        os.environ["FORM_MODULES_MIRROR"] = (self.tmp / "modules-test2" / "mirror").as_uri() + "/"
        apps.install("slicer.orca", self.cfg, IO())
        kids = sorted(d.name for d in apps.app_dir("slicer.orca", self.cfg).iterdir() if not d.name.startswith("."))
        self.assertEqual(kids, ["2.5.1", "2.6.0"])

    def test_offline_index_changes_nothing(self):
        os.environ["FORM_MODULES_INDEX"] = (self.tmp / "missing.json").as_uri()
        c = lockindex.check(self.cfg, force=True)
        self.assertIsNone(c["offered"])
        self.assertEqual(c["changes"], [])


class Advisories(Base):
    def test_osv_lookup_from_the_installed_pins_with_an_action(self):
        from form.modules import advisories, envs
        sent = []

        def post(url, body):
            sent.append(json.loads(body))
            return json.dumps({"results": [{"vulns": [{"id": "GHSA-x"}]}, {}]}).encode()

        def get(url):
            return json.dumps({"id": "GHSA-x", "summary": "bad", "affected": [{"ranges": [{"events": [
                {"introduced": "0"}, {"fixed": "1.1"}]}]}]}).encode()
        with mock.patch.object(envs, "python", return_value=Path(sys.executable)):
            out = advisories.check(self.cfg, force=True, app_update={"available": False}, post=post, get=get)
        names = [q["package"]["name"] for q in sent[0]["queries"]]
        self.assertTrue(all(n.startswith("stand-in-game-coacd") for n in names))
        self.assertNotIn(str(self.tmp), json.dumps(sent))                   # no paths, nothing about this computer
        self.assertEqual(out["items"][0]["fixed"], ["1.1"])
        self.assertEqual(out["items"][0]["action"], "wait")
        with mock.patch.object(envs, "python", return_value=Path(sys.executable)):
            again = advisories.check(self.cfg, app_update={"available": True, "latest": "9"}, post=post, get=get)
        self.assertTrue(again["cached"])
        self.assertEqual(again["items"][0]["action"], "update")


class NoConsole(unittest.TestCase):
    def test_subprocesses_of_the_setup_hide_their_window_on_windows(self):
        for mod in (inventory, doctor):
            src = Path(mod.__file__).read_text(encoding="utf-8")
            self.assertIn("CREATE_NO_WINDOW", src, mod.__name__)


if __name__ == "__main__":
    unittest.main()
