"""A stand-in for an agent CLI, for tests. Speaks Claude Code's stream-json. No model, no network.

    fake_agent.py <data_dir> <session-or-"-"> <model> <message-or-"-">

With "-" as the message it is read from stdin, the way the real CLIs get it (form/agents/base.py Run.stdin): on
Windows a long message on the command line is refused before the agent starts.

Behaviour is chosen by words in the message: "slow" waits until terminated; "make" creates a project folder and
reports it from a create_project tool; "render" reports a render PNG; "outline" answers in Markdown (lists, code, a table); "boom" exits 1;
"notsignedin" ends the way Claude Code does when it is not signed in.
"plan card ... build" builds the plan once it is approved: create_design (the plan's first step), add_feature for
"upright" (it goes through) and for "gussets" (it fails), FAKE_PLAN_PAUSE seconds apart (default 0.7); the plan's
fourth step names no feature and no call serves it. "flaky" (in the first line) reports a get_project call on the
first design as failed, whatever the design is: run again by itself, the real tool answers.
"stream" (in the first line) writes a reply a few words at a time, the way a model streams it: paragraphs, a list and
a code block over about four seconds (FAKE_STREAM_PAUSE, seconds between chunks, default 0.12), then ends. A session id that starts with
"gone" is refused the way a CLI refuses a session it no longer has. "ask" asks a question the way Form Studio's ask_user
tool does (the same files, form/ask.py; the word "ask" in the first line; "approve" makes it an approval card, "words" a question without choices) and
waits for the answer; "suggest" offers follow-ups through suggest_replies.

Home's start flow (form/start.py, form/concepts.py), by words in the FIRST line of the message:
  "concepts"  builds a real concept group of three tiny designs (Block, Disc, Bracket) with form.concepts.create, reports
              it as a propose_concepts tool call, and adds the line "Concepts: A Block, B Disc, C Bracket".
              The designs get the purpose of the message's "Purpose:" line. With "look" in that line too, it then
              looks at concept B the way render does (a "look" in the activity log, a moment later). With "late" in
              that line, the first call builds only Block (its second concept fails) and a second call 3 s later,
              without the group, adds Disc and Bracket to the same group.
  "measure"   asks a measurement question (kind "measure", the files of form/ask.py) about the newest project's first
              parameter: where "Across the widest part, side to side", tolerance 0.1 mm, diagram box/x, current = its value.
              After the answer the reply has "You measured: <value> mm with <method>" (value as %g), or
              "You measured: nothing (<reason>)" when the question closed unanswered.
  "Replace a broken part: <name>."  (form/replace.py) creates a tiny Block design named <name> (create_design), adds
              "Replacement: <name>", then asks the measurement question above about it.
  "statue"    plays a scan turned into CAD the hard way (the shape of a real run): mesh_preflight, design_guide, two
              reconstruct calls that fail, a long ask_user question with four choices (it waits for the answer), more
              guides, four create_design calls that fail, then a closing line. No design is made. FAKE_STATUE_PAUSE
              (seconds, default 0.4) is the wait between steps.
The end-of-run gate (form/chat.py, form/verdict.py), by words in the FIRST line:
  "failcheck"  reports a get_project result whose checks FAIL (Thinnest wall: 0.00 mm) for project "wall-test" and
               ends with "Designed." (FAIL not reported). With "ack" it says the wall check fails instead. With
               "stubborn" the project is "wall-stubborn" and every reply, the gate's continuation too, ignores it.
               With "answer" the reply is a real answer (what was made, its numbers) that leaves the FAIL out.
               With "buttons" the reply calls suggest_replies and ends on "I've added buttons below." only.
               The gate's continuation (a message naming "wall-test") gets "The Thinnest wall check FAILS at 0.00 mm."
A network drop (form/chat.py waits for the network, then resumes), by words in the FIRST line:
  "netdrop"   two calls (design_guide, then edit_design that answers "head": 3), then the network goes: Claude Code's
              synthetic assistant text "API Error: Can't reach the API server (ENOTFOUND)" (model "<synthetic>") and a
              result with is_error and the same words; exit 1. "netdrop early" drops before any call. The drop happens
              once per data folder (.fake-netdrop marks it), so the run Form Studio resumes goes through.
  A message that starts "Continue from where you stopped. Last completed step:" answers "Resumed: <that sentence>"
  and ends; with the session it was given.
Cost: total_cost_usd is the session's running total, as Claude Code reports it for a resumed session.
Always, from the prompt Form Studio builds:
  "Attached files:" present   -> a line "I received: <name> (<kind>), ..." (file names without the 6-hex id and dash)
  the sketch heading present  -> a line "Sketch: <n> primitives" per sketch, counted from the inlined JSON
  a line starting "Purpose:"  -> that line, verbatim
Extra lines follow "You said: <first line>" in that order, each after a blank line.
"""
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path


def out(obj):
    print(json.dumps(obj), flush=True)


def session_total(data: Path, sid: str, spent: float) -> float:
    """The session's running total after this run (Claude Code restores it when a run resumes the session)."""
    f = data / ".fake-sessions" / (re.sub(r"[^A-Za-z0-9_-]", "_", sid) + ".json")
    f.parent.mkdir(parents=True, exist_ok=True)
    try:
        before = json.loads(f.read_text(encoding="utf-8"))["total"]
    except (OSError, ValueError, KeyError):
        before = 0.0
    total = round(before + spent, 6)
    f.write_text(json.dumps({"total": total}), encoding="utf-8")
    return total


FAIL_DIGEST = {"verdict": "FAIL", "blocking": ["Thinnest wall: 0.00 mm [computed]"], "project": "wall-test", "head": 1,
               "checks": ["PASS  One valid solid: 1 solid  [computed]", "FAIL  Thinnest wall: 0.00 mm  [computed]"]}


def failcheck(data: Path, message: str, sid: str) -> int:
    first = message.splitlines()[0]
    gate = message.startswith("Form Studio check before this reply ends")
    stubborn = "stubborn" in first or "wall-stubborn" in message
    if not gate or stubborn:
        d = dict(FAIL_DIGEST, project="wall-stubborn" if stubborn else "wall-test")
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "g1", "name": "mcp__form__get_project",
                                                           "input": {"project": d["project"]}}]}})
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "g1", "content": [
            {"type": "text", "text": json.dumps(d)}]}]}})
    if gate and not stubborn:
        reply = "The Thinnest wall check FAILS at 0.00 mm: the wall is missing where the arm meets the clamp."
    elif re.search(r"\back\b", first):
        reply = "Made it, but the wall check fails: 0.00 mm at the clamp."
    elif re.search(r"\banswer\b", first):
        reply = ("Made the shower holder: a 60 mm clamp with two arms 8 mm thick, revision r02, exported as STEP "
                 "and STL.")
    elif re.search(r"\bbuttons\b", first):
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "s1",
                                                           "name": "mcp__form__suggest_replies",
                                                           "input": {"options": ["Thicken the wall"]}}]}})
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "s1", "content": [
            {"type": "text", "text": json.dumps({"shown": ["Thicken the wall"]})}]}]}})
        reply = "I've added buttons below."
    else:
        reply = "Designed."
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}})
    out({"type": "result", "total_cost_usd": session_total(data, sid, 0.4), "num_turns": 2, "session_id": sid})
    return 0


def netdrop(data: Path, first: str, sid: str) -> int:
    mark = data / ".fake-netdrop"
    if not mark.exists():
        mark.write_text("1", encoding="utf-8")
        if "early" not in first:
            for i, (name, text) in enumerate((("design_guide", "guide text"),
                                              ("edit_design", '{\n "head": 3,\n "changed": []\n}'))):
                tid = f"toolu_net{i}"
                out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid,
                                                                    "name": "mcp__form__" + name, "input": {}}]}})
                out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid,
                                                              "content": [{"type": "text", "text": text}]}]}})
        err = "API Error: Can't reach the API server — check your internet or DNS (ENOTFOUND)"
        out({"type": "assistant", "message": {"model": "<synthetic>", "content": [{"type": "text", "text": err}]}})
        out({"type": "result", "is_error": True, "result": err, "total_cost_usd": session_total(data, sid, 0.02),
             "num_turns": 2, "session_id": sid})
        return 1
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": "Sent again: " + first}]}})
    out({"type": "result", "is_error": False, "total_cost_usd": session_total(data, sid, 0.01), "num_turns": 1,
         "session_id": sid})
    return 0


def main():
    data, session, model, message = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    if message == "-":
        message = sys.stdin.buffer.read().decode("utf-8")
    if session.startswith("gone"):
        print("No conversation found with session ID: " + session, file=sys.stderr)
        return 1
    sid = session if session != "-" else "sess-" + uuid.uuid4().hex[:8]
    out({"type": "system", "subtype": "init", "session_id": sid, "model": "fake-" + model + "-1"})
    if "boom" in message:
        print("the fake agent fell over", file=sys.stderr)
        return 1
    if "notsignedin" in message:          # Claude Code 2.1.312 never signed in: its result event says so, exit 1
        out({"type": "result", "subtype": "success", "is_error": True, "result": "Not logged in · Please run /login",
             "session_id": sid, "total_cost_usd": 0})
        return 1
    if re.search(r"\bthink quietly\b", message):    # a model that thinks long before its first word (no output)
        time.sleep(float(os.environ.get("FORM_FAKE_QUIET_S", "12")))
        out({"type": "assistant", "message": {"content": [{"type": "text", "text": "Thought it through quietly."}]}})
        out({"type": "result", "is_error": False, "total_cost_usd": 0.01, "num_turns": 1, "session_id": sid})
        return 0
    if "slow" in message:
        out({"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "text"}}})
        out({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Working"}}})
        time.sleep(60)
        return 0
    first0 = message.splitlines()[0] if message.strip() else ""
    if message.startswith("Continue from where you stopped. Last completed step:"):
        rest = message[len("Continue from where you stopped."):].strip().split(". ")[0]
        out({"type": "assistant", "message": {"content": [{"type": "text", "text": "Resumed: " + rest}]}})
        out({"type": "result", "is_error": False, "total_cost_usd": session_total(data, sid, 0.01), "num_turns": 1,
             "session_id": sid})
        return 0
    if re.search(r"\bnetdrop\b", first0):
        return netdrop(data, first0, sid)
    if re.search(r"\bstream\b", first0):
        return stream(data, sid)
    if re.search(r"\bfailcheck\b", first0) or message.startswith("Form Studio check before this reply ends"):
        return failcheck(data, message, sid)
    if re.search(r"\bstatue\b", first0):
        return statue(data, message, sid)
    if re.search(r"\beditable\b", first0):
        return editable(data, message, sid)
    if re.search(r"\bstages\b", first0):
        return stages(data, message, sid)
    if re.search(r"\bgame crate\b", first0):
        return game_crate(data, message, sid)
    if "make" in message:
        pid = "made-" + uuid.uuid4().hex[:6]
        (data / pid).mkdir(parents=True)
        (data / pid / "project.json").write_text("{}", encoding="utf-8")
        link(data, pid, "create_project")
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "mcp__form__create_project",
                                                           "input": {"name": "Made", "recipe": "hook"}}]}})
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1",
                                                      "content": [{"type": "text", "text": json.dumps({"project": {"id": pid}})}]}]}})
    if "render" in message:
        pid = next((d.name for d in sorted(data.iterdir()) if (d / "project.json").exists()), "p")
        f = data / pid / "artifacts" / "renders" / "abc-sheet-all-v1.png"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"       # a valid 1 × 1 image
                      b"\x00\x00\x00\x0cIDATx\x9ccHhX\x00\x00\x02\xc4\x01\x81HR\x04\xc4\x00\x00\x00\x00IEND\xaeB`\x82")
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t2", "name": "mcp__form__render",
                                                           "input": {"project": pid, "view": "sheet"}}]}})
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t2", "content": [
            {"type": "image", "source": {}}, {"type": "text", "text": f"Part - r01. Rendered from the kernel tessellation. File: {f}"}]}]}})
    answered = ""
    pending_build = False
    first = message.splitlines()[0] if message.strip() else ""
    if re.search(r"\bflaky\b", first):
        pid = next((d.name for d in sorted(data.iterdir()) if (d / "project.json").exists()), "none")
        tool("flaky-" + uuid.uuid4().hex[:8], "get_project", {"project": pid},
             "Error executing tool get_project: The engine did not answer in time.", ok=False)
    cited = re.search(r"\bcite\b", first)
    if cited:
        for tid, name, inp, res, ok in CITE_LOG:
            tool(tid, name, inp, res, ok)
    planned = re.search(r"\bplan card\b", first)
    if planned:
        tool("p1", "plan_design", {"brief": "b1", "features": ["base", "upright", "gussets"]},
             {"plan": {"route": "prismatic"}, "route": "prismatic", "steps": PLAN_STEPS})
    if re.search(r"\bask\b", first) or (planned and "quiet" not in first):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from form import ask
        if planned:
            q = ask.question("Build this plan?", ["Approve", "Skip the plan"], kind="confirm",
                             why="Four steps; nothing is built until you answer.")
        elif "approve" in message:
            q = ask.question("Replace the current design with this one?", ["Replace it", "Keep the current one"], kind="confirm",
                             why="The current revision stays in the history either way.")
        elif "words" in message:
            q = ask.question("What does the phone measure across, in mm?", why="It sets the cradle width.")
        else:
            q = ask.question("How thick is the phone with its case?", ["9 mm", "11 mm", "13 mm"],
                             why="It sets the slot width; a wrong guess makes it loose or tight.")
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t3", "name": "mcp__form__ask_user",
                                                           "input": {"question": q["question"], "choices": q["choices"]}}]}})
        folder = os.environ.get(ask.ENV_DIR)
        if not folder:
            res = ask.unreachable(q)
        else:
            qid = ask.post(Path(folder), q, 120)
            t0 = time.time()
            while True:
                st, extra = ask.state(Path(folder), qid)
                if st != "open":
                    break
                if time.time() - t0 > 120:
                    ask.close(Path(folder), qid, "timeout")
                time.sleep(0.1)
            res = ask.result(q, st, extra)
        answered = res.get("answer") or "no answer"
        if planned and re.search(r"\bbuild\b", first) and answered == "Approve":
            pending_build = True
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t3",
                                                      "content": [{"type": "text", "text": json.dumps(res)}]}]}})
    if pending_build:
        build_plan()
    extra = []
    if re.search(r"\bconcepts\b", first):
        extra.append(concepts(data, message))
    if first.startswith("Replace a broken part"):
        extra.append(replacement(data, message))
        extra.append(measure(data))
    elif re.search(r"\bmeasure\b", first):
        extra.append(measure(data))
    if re.search(r"\bsuggest\b", first):
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t4", "name": "mcp__form__suggest_replies",
                                                           "input": {"options": ["Make the walls 2 mm", "Show me the bottom"]}}]}})
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t4", "content": [
            {"type": "text", "text": json.dumps({"shown": ["Make the walls 2 mm", "Show me the bottom"], "note": ""})}]}]}})
    out({"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "text"}}})
    out({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "You said: "}}})
    out({"type": "stream_event", "event": {"type": "content_block_stop"}})
    reply = "You said: " + message.splitlines()[0] + (f"\n\nYou answered: {answered}" if answered else "")
    if cited:
        reply += "\n\n" + CITE_REPLY
    by_hand = re.search(r"^By hand since your last reply.*?(?=\n\n|\Z)", message, re.S | re.M)
    if by_hand:
        reply += "\n\nI read: " + " / ".join(x[2:] for x in by_hand.group(0).splitlines() if x.startswith("- "))
    extra += received(message)
    reply += "".join("\n\n" + x for x in extra if x)
    if "outline" in message:
        reply += ("\n\n1. First step, written long enough that it has to wrap onto a second line in the conversation column\n"
                  "2. Second step\n   - a nested point\n     - and one below it\n\n- a **bold** bullet with `code`\n\n"
                  "```python\nform.run()\n```\n\n| Option | Yield |\n|---|--:|\n| Head | 66 % |\n")
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}})
    out({"type": "result", "total_cost_usd": session_total(data, sid, 0.25), "num_turns": 2, "session_id": sid})
    return 0


STREAM_REPLY = ("The bracket carries its load through the two ribs, so the wall matters less than the fillet at the root. "
                "I would change three things, in this order.\n\n"
                "- **Root fillet**: 3 mm instead of 1.5 mm, where the rib meets the base.\n"
                "- **Slot**: 2 mm longer, so the screw has room to adjust.\n"
                "- **Boss**: half a millimetre clear of the face.\n\n"
                "```python\nwith BuildPart() as bracket:\n    Box(L, W, T)\n    fillet(bracket.edges().filter_by(Axis.Z), radius=root_r)\n```\n\n"
                "None of this is committed yet. Say the word and I will preview the first change, so you can compare it "
                "with the revision you have before anything is kept.")


def stream(data: Path, sid: str) -> int:
    """A reply written a few words at a time."""
    pause = float(os.environ.get("FAKE_STREAM_PAUSE") or 0.12)
    words = re.findall(r"\S+\s*", STREAM_REPLY)
    out({"type": "stream_event", "event": {"type": "content_block_start", "content_block": {"type": "text"}}})
    for i in range(0, len(words), 3):
        out({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "".join(words[i:i + 3])}}})
        time.sleep(pause)
    out({"type": "stream_event", "event": {"type": "content_block_stop"}})
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": STREAM_REPLY}]}})
    out({"type": "result", "total_cost_usd": session_total(data, sid, 0.25), "num_turns": 1, "session_id": sid})
    return 0


def tool(tid: str, name: str, inp: dict, res, ok: bool = True) -> None:
    """One tool call and its result, as Claude Code's stream reports them."""
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "mcp__form__" + name, "input": inp}]}})
    out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": not ok, "content": [
        {"type": "text", "text": res if isinstance(res, str) else json.dumps(res)}]}]}})


# "cite" in the first line: a turn whose reply rests on tool results (form/cite.py reads the Sources from these).
# Three are sources, each with the evidence class its result or its tool gives; design_guide names no class and the
# failed study is no source at all. The reply's numbers 14.2, 19.4 and 276.0 stand in the first two results; 250 in none.
CITE_LOG = [
    ("c1", "strength_study", {"project": "p", "load_n": 250},
     {"study": "Strength, static", "rev": 7, "headline": "Peak stress 14.2 MPa, safety factor 19.4",
      "evidence": "simulated; linear static, discretisation error 2.8 %"}, True),
    ("c2", "standard_part", {"action": "describe", "spec": "material:AL-6061-T6"},
     {"name": "6061-T6 yield, material library", "yield_mpa": 276.0, "evidence": "specified (handbook value)"}, True),
    ("c3", "read_document", {"path": "/tmp/ab12cd-nema-ics16.pdf", "page": 4}, {"pages": 1, "text": "NEMA ICS 16, frame 17"}, True),
    ("c4", "design_guide", {"topic": "core"}, {"text": "The contract for a design written as code."}, True),
    ("c5", "strength_study", {"project": "p", "load_n": 9000}, "Error executing tool strength_study: the mesh did not converge.", False),
]
CITE_REPLY = ("Yes. Peak stress is 14.2 MPa at the root fillet, against a yield of 276.0 MPa: a safety factor of 19.4 "
              "at 250 N.")
PLAN_STEPS = [{"step": 1, "id": "base", "label": "Base plate with two M5 slots for the rail", "call": {"tool": "create_design"}},
              {"step": 2, "id": "upright", "label": "Upright with the NEMA 17 pattern", "call": {"tool": "add_feature"}},
              {"step": 3, "id": "gussets", "label": "Two gussets, then a fillet at the root", "call": {"tool": "add_feature"}},
              "Check strength at 250 N, then machinability"]


def build_plan() -> None:
    """The approved plan, built the way the plan says: the skeleton, then a feature a call (the last one fails)."""
    pause = float(os.environ.get("FAKE_PLAN_PAUSE") or 0.7)
    calls = [("b1", "create_design", {"name": "Motor mount", "source": "class Mount(FeatureDesign): ...", "plan": "b1"}, "{}", True),
             ("b2", "add_feature", {"project": "motor-mount", "kind": "code", "feature": "upright", "code": "def upright(self, v, body): ..."}, "{}", True),
             ("b3", "add_feature", {"project": "motor-mount", "kind": "code", "feature": "gussets", "code": "def gussets(self, v, body): ..."},
              "Error executing tool add_feature: The fillet at the root is larger than the gusset is thick.\nHint: Use a radius under 3 mm.", False)]
    for tid, name, inp, res, ok in calls:
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "mcp__form__" + name, "input": inp}]}})
        time.sleep(pause)
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": not ok,
                                                      "content": [{"type": "text", "text": res}]}]}})
        time.sleep(pause / 3)


STATUE_Q = ("This file is a 3D scan of a statue (807 x 591 x 2211 mm, 554k triangles), not a mechanical part. The automatic "
            "conversion refused it: the mesh has 5 non-manifold edges and 8 open edges, so it does not bound a solid. A "
            "sculpted surface also has no dimensions to turn into parameters (drapery folds and a face are freeform). "
            "What do you want to be able to do with it?")
STATUE_CHOICES = ["Simplified parametric figure rebuilt from cross-sections", "Parametric plinth/base designed around the statue",
                  "Exact solid of the scan (I will repair the mesh first)", "Something else"]
STATUE_ERRORS = [
    "Error executing tool create_design: The design's code failed on line 21 (Figure): AttributeError (type object 'MeshBody' "
    "has no attribute 'load'). The code asks an object for something it does not have (a wrong method name, or a result that "
    "is a different type than expected).",
    "Error executing tool create_design: The shell on line 41 (Figure) could not be built: the wall is thicker than the "
    "smallest inside radius of the body.\nHint: Use a thinner wall, or round the body's tight corners first.",
    "Error executing tool create_design: Could not read statue.stl: The part has 554,416 triangles to draw; Form Studio "
    "draws up to 400,000.\nHint: Export a simplified version of the part.",
    "Error executing tool create_design: The geometry kernel did not answer within 243 s and was restarted. It was building "
    "figure (243 s on it).\nHint: Nothing was saved from that attempt. Your last committed revision is intact.",
]


def statue(data: Path, message: str, sid: str) -> int:
    pause = float(os.environ.get("FAKE_STATUE_PAUSE", "0.4"))
    n = [0]

    def tool(name, args, text, ok=True):
        n[0] += 1
        tid = f"s{n[0]}"
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "mcp__form__" + name, "input": args}]}})
        time.sleep(pause)
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, **({} if ok else {"is_error": True}),
                                                      "content": [{"type": "text", "text": text}]}]}})
        time.sleep(pause / 2)

    scan = "/tmp/statue.stl"
    tool("mesh_preflight", {"path": scan}, json.dumps({"file": "statue.stl", "format": "stl (binary)", "triangles": 554416, "vertices": 277192}))
    tool("design_guide", {"topic": "reference_parts"}, json.dumps({"topic": "reference_parts", "guide": "REFERENCE PARTS: meshes the person gives you"}))
    refused = ("Error executing tool reconstruct: The mesh is not closed (0 open boundaries, 5 non-manifold edges), so it does not "
               "bound a solid.\nHint: Close it in the program that made it, or reconstruct with hole filling on.")
    tool("reconstruct", {"project_or_file": scan, "name": "Statue"}, refused, ok=False)
    tool("reconstruct", {"project_or_file": scan, "name": "Statue", "layer": 1, "tolerance": 0.5}, refused, ok=False)
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from form import ask
    q = ask.question(STATUE_Q, STATUE_CHOICES, why="It decides whether I rebuild a simplified editable form, design editable parts "
                                                   "around the scan, or wait for a repaired mesh.")
    n[0] += 1
    tid = f"s{n[0]}"
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "mcp__form__ask_user",
                                                       "input": {"question": q["question"], "choices": q["choices"]}}]}})
    folder = os.environ.get(ask.ENV_DIR)
    if not folder:
        res = ask.unreachable(q)
    else:
        qid = ask.post(Path(folder), q, 120)
        t0 = time.time()
        while True:
            st, extra = ask.state(Path(folder), qid)
            if st != "open":
                break
            if time.time() - t0 > 120:
                ask.close(Path(folder), qid, "timeout")
            time.sleep(0.1)
        res = ask.result(q, st, extra)
    out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": [{"type": "text", "text": json.dumps(res)}]}]}})
    for topic in ("core", "organic", "hybrid"):
        tool("design_guide", {"topic": topic, "purpose": "model"}, json.dumps({"topic": topic, "guide": "…"}))
    tool("design_examples", {"query": "organic scan sculpted mesh"}, json.dumps({"examples": [{"name": "helmet"}]}))
    for e in STATUE_ERRORS:
        tool("create_design", {"name": "Statue", "purpose": "model", "source": "<41 lines>"}, e, ok=False)
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": "You answered: " + (res.get("answer") or "no answer") +
                                                       "\n\nThe scan could not be turned into a design in this run: four builds failed (listed above)."}]}})
    out({"type": "result", "total_cost_usd": session_total(data, sid, 0.6), "num_turns": 14, "session_id": sid})
    return 0


TINY = {
    "Block": ("Box(v['size'], v['size'] * 0.6, 8, align=A)", "A solid block that sits flat."),
    "Disc": ("Cylinder(v['size'] / 2, 6, align=A)", "A round disc, no corners to catch."),
    "Bracket": ("Box(v['size'], 6, 30, align=A) + Box(v['size'], 24, 6, align=A)", "An L bracket that screws to a wall."),
}


def _source(title: str, expr: str) -> str:
    return (f'"""{title}: a tiny concept for tests."""\n'
            "from build123d import Align, Box, Cylinder\n"
            "from form.recipes.base import Feature, Param, Recipe, Stage\n"
            "A = (Align.CENTER, Align.CENTER, Align.MIN)\n\n\n"
            "class Design(Recipe):\n"
            f"    title, summary = {title!r}, 'A tiny concept.'\n"
            "    params = [Param('size', 'Size', 30, 10, 80, 1, 'mm', 'form', 'body')]\n"
            "    features = [Feature('body', 'Body', 'structure')]\n\n"
            "    def build(self, v):\n"
            f"        return [Stage('body', {expr})]\n")


def link(data: Path, project, tool: str, role: str = "made", group=None):
    """What Form Studio's MCP server does when a tool makes a design: record it in the conversation
    ($FORM_CONVERSATION), the same function the server calls."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from form import conversations
    conversations.made(data, project, role, tool, group=group)


def _attached(message: str) -> list:
    lines = message.splitlines()
    if "Attached files:" not in lines:
        return []
    out = []
    for ln in lines[lines.index("Attached files:") + 1:]:
        if not ln.startswith("- "):
            break
        p = ln[2:].rsplit(" (", 1)[0]
        if p.lower().endswith((".stl", ".obj", ".3mf")):
            out.append(p)
    return out


def editable(data: Path, message: str, sid: str) -> int:
    """"make this editable" with meshes attached, through Form Studio's real MCP tools (in this process, with this
    conversation's $FORM_CONVERSATION). First line words:
      "together"  the new way: one reconstruct(files=[...]) -> one design with one part per mesh;
      otherwise   a replay of what an agent did with the owner's three STLs: design_brief, one reconstruct per file,
                  then create_design without a relation (refused: the conversation has a design in front), again with
                  relation="alternative" and the brief, and once more with the same brief (one brief, several designs).
    "layer N" picks the reconstruction layer (default 0, fast). Ends with a line "Projects: id, id, ..."."""
    import asyncio
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    os.environ["FORM_DATA"] = str(data)
    from form import mcp_server
    first = message.splitlines()[0]
    m = re.search(r"\blayer (\d)\b", first)
    layer = int(m.group(1)) if m else 0
    files = _attached(message)
    srv = mcp_server.build()
    made, notes, n = [], [], [10]

    async def call(name, args):
        n[0] += 1
        tid = f"t{n[0]}"
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "mcp__form__" + name,
                                                           "input": {k: v for k, v in args.items() if k != "source"}}]}})
        try:
            res = await srv.call_tool(name, args)
            sc = getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)
            text = json.dumps(sc.get("result", sc) if isinstance(sc, dict) else sc, default=str) if sc is not None else \
                "".join(getattr(c, "text", "") for c in res.content)
            err = bool(getattr(res, "is_error", False) or getattr(res, "isError", False))
        except Exception as e:                              # ToolError: the agent sees the message
            text, err = str(e), True
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": err,
                                                      "content": [{"type": "text", "text": text}]}]}})
        if err:
            return None, text
        try:
            return json.loads(text), text
        except ValueError:                                  # a result with pictures: the first block is the JSON
            first_block = next((getattr(c, "text", "") for c in res.content if getattr(c, "text", "")), "")
            try:
                return json.loads(first_block), text
            except ValueError:
                return {}, text

    async def run():
        if re.search(r"\btogether\b", first):
            r, _ = await call("reconstruct", {"files": files, "layer": layer, "tolerance": 0.1})
            if r:
                made.append(r["project"])
            return
        b, _ = await call("design_brief", {"name": "Editable parts", "goal": "Rebuild the supplied parts as clean "
                                           "parametric CAD within 0.1 mm.", "purpose": "model"})
        if b:
            await call("plan_design", {"brief": b["brief"], "risks": ["sections that do not close"],
                                       "features": [{"id": "body", "label": "Body", "how": "extrude the outline"},
                                                    {"id": "pocket", "label": "Pocket", "how": "cut the pocket"},
                                                    {"id": "edges", "label": "Edges", "how": "fillet the outside"}]})
        for f in files:
            r, _ = await call("reconstruct", {"project_or_file": f, "layer": layer, "tolerance": 0.1,
                                              "name": Path(f).stem[7:] + " editable"})
            if r:
                made.append(r["project"])
        src = _source("Block", TINY["Block"][0])
        args = {"name": "Parametric part", "source": src, "run": False, "purpose": "model"}
        r, text = await call("create_design", args)
        notes.append("Refused without a relation: " + ("yes" if r is None and "relation" in text else "no"))
        for name in ("Parametric part", "Parametric part two"):     # one brief serves both
            r, text = await call("create_design", {**args, "name": name, "relation": "alternative",
                                                   "plan": b["brief"] if b else ""})
            hit = re.search(r'"project"\s*:\s*"([a-z0-9-]+)"', text) if r is not None else None
            if hit:
                made.append(hit.group(1))
            else:
                notes.append(f"create_design {name} failed: {text[:300]}")

    try:
        asyncio.run(run())
    finally:
        try:
            mcp_server.studio().kernel.shutdown()
        except Exception:
            pass
    reply = "You said: " + first + "\n\nProjects: " + ", ".join(made) + "".join("\n\n" + x for x in notes)
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}})
    out({"type": "result", "total_cost_usd": 0.0, "num_turns": 1, "session_id": sid})
    return 0


# A FeatureDesign whose features take a moment each, so its stages stream out one by one while it builds; the third
# (a fillet wider than the part) fails and is left out with its diagnosis, and the fourth still builds.
STAGED = '''"""A block built in stages, for the streaming journey."""
import time

from build123d import Axis, Box, Cylinder, Pos, fillet
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Staged block"
    params = [Param("w", "Width", 60, 30, 90, 1, "mm", "form", "body")]

    @feature("Body")
    def body(self, v, body):
        time.sleep(PAUSE)
        return Box(v["w"], v["w"] * 0.6, 12)

    @feature("Bore", role="interface")
    def bore(self, v, body):
        time.sleep(PAUSE)
        return body - Cylinder(7, 40)

    @feature("Rounded top")
    def rounded_top(self, v, body):
        time.sleep(PAUSE)
        return fillet(body.edges().group_by(Axis.Z)[-1], radius=40)

    @feature("Tower")
    def tower(self, v, body):
        time.sleep(PAUSE)
        return body + Pos(v["w"] * 0.3, 0, 16) * Box(14, 14, 22)
'''


def stages(data: Path, message: str, sid: str) -> int:
    """"stages": create_design through Form Studio's real MCP tool (in this process, with this conversation's
    $FORM_CONVERSATION), with STAGED: every stage is written as a draft and logged while it builds (form/studio.py
    _draft_sink), so the app can draw it before the project is saved. "pause N" sets the seconds per feature.
    "briefed" writes a brief (a stated size, a wall, a thread) and a plan first, through the real design_brief and
    plan_design tools, a pause apart."""
    import asyncio
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    os.environ["FORM_DATA"] = str(data)
    from form import mcp_server
    first = message.splitlines()[0]
    m = re.search(r"\bpause ([0-9.]+)\b", first)
    src = STAGED.replace("PAUSE", m.group(1) if m else "1.2")
    srv = mcp_server.build()
    args = {"name": "Staged block", "source": src, "run": False, "purpose": "model"}
    if re.search(r"\banother\b", first):          # a second design of the same conversation, beside the first
        # another width, so no feature loads from the first one's checkpoints: every stage builds (and streams) again
        args.update(name="Staged block two", relation="alternative",
                    source=src.replace('Param("w", "Width", 60,', 'Param("w", "Width", 66,'))
    if re.search(r"\bbriefed\b", first):          # the brief and the plan first, through the real tools, a moment apart
        wait = float(m.group(1)) if m else 1.2

        async def before():
            brief = ""
            for tid, name in (("t18", "design_brief"), ("t19", "plan_design")):
                a = ({"name": "Staged block", "goal": "A mounting block 60 x 36 x 34 mm with a Ø14 bore.",
                      "requirements": ["2.4 mm wall", "M6 thread for the clamp screw"], "purpose": "model"} if name == "design_brief"
                     else {"brief": brief, "risks": ["a fillet wider than the body"],
                           "features": [{"id": "body", "label": "Body", "how": "a box"}, {"id": "bore", "label": "Bore", "how": "cut a cylinder"},
                                        {"id": "tower", "label": "Tower", "how": "add a box"}]})
                out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "mcp__form__" + name, "input": a}]}})
                time.sleep(wait / 2)
                try:
                    res = await srv.call_tool(name, a)
                    sc = getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)
                    text = json.dumps(sc.get("result", sc) if isinstance(sc, dict) else sc, default=str) if sc is not None else \
                        "".join(getattr(c, "text", "") for c in res.content)
                    err = bool(getattr(res, "is_error", False) or getattr(res, "isError", False))
                except Exception as e:
                    text, err = str(e), True
                out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": err,
                                                              "content": [{"type": "text", "text": text}]}]}})
                hit = re.search(r'"brief"\s*:\s*"([A-Za-z0-9_-]+)"', text)
                brief = hit.group(1) if hit else brief
                time.sleep(wait)
        asyncio.run(before())
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t20", "name": "mcp__form__create_design",
                                                       "input": {k: v for k, v in args.items() if k != "source"}}]}})

    async def run():
        try:
            res = await srv.call_tool("create_design", args)
            text = "".join(getattr(c, "text", "") for c in res.content if getattr(c, "type", "") == "text")
            return text, bool(getattr(res, "is_error", False) or getattr(res, "isError", False))
        except Exception as e:
            return str(e), True
    try:
        text, err = asyncio.run(run())
    finally:
        try:
            mcp_server.studio().kernel.shutdown()
        except Exception:
            pass
    out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t20", "is_error": err,
                                                  "content": [{"type": "text", "text": text}]}]}})
    hit = re.search(r'"(?:project|id)"\s*:\s*"([A-Za-z0-9_-]+)"', text)
    reply = "You said: " + first + "\n\nProject: " + (hit.group(1) if hit and not err else "none")
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}})
    out({"type": "result", "total_cost_usd": 0.0, "num_turns": 1, "session_id": sid})
    return 0


def game_crate(data: Path, message: str, sid: str) -> int:
    """"game crate": create_design through Form Studio's real MCP tool with a small subdivision cage (a box cage, 3
    quads a side, written by form/game/pipeline.py cage_design_source), with the purpose of the message's "Purpose:"
    line (Home's "Make it for: Game asset" gives "game")."""
    import asyncio
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    os.environ["FORM_DATA"] = str(data)
    import numpy as np
    from form import mcp_server, meshsource
    from form.game import pipeline
    n, lo, hi = 3, np.array([0.0, 0.0, 0.0]), np.array([60.0, 40.0, 36.0])
    V, F, ids = [], [], {}

    def pid(i, j, k):
        if (i, j, k) not in ids:
            ids[(i, j, k)] = len(V)
            V.append(lo + (hi - lo) * np.array([i, j, k]) / n)
        return ids[(i, j, k)]
    for a in range(n):
        for b in range(n):
            F += [[pid(a, b, 0), pid(a, b + 1, 0), pid(a + 1, b + 1, 0), pid(a + 1, b, 0)],
                  [pid(a, b, n), pid(a + 1, b, n), pid(a + 1, b + 1, n), pid(a, b + 1, n)],
                  [pid(a, 0, b), pid(a + 1, 0, b), pid(a + 1, 0, b + 1), pid(a, 0, b + 1)],
                  [pid(a, n, b), pid(a, n, b + 1), pid(a + 1, n, b + 1), pid(a + 1, n, b)],
                  [pid(0, a, b), pid(0, a, b + 1), pid(0, a + 1, b + 1), pid(0, a + 1, b)],
                  [pid(n, a, b), pid(n, a + 1, b), pid(n, a + 1, b + 1), pid(n, a, b + 1)]]
    src = pipeline.cage_design_source(meshsource.cage(np.array(V), F, [], {}), "Game crate")
    args = {"name": "Game crate", "source": src, "run": True}
    if _purpose(message):
        args["purpose"] = _purpose(message)
    srv = mcp_server.build()
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t30", "name": "mcp__form__create_design",
                                                       "input": {k: v for k, v in args.items() if k != "source"}}]}})

    async def run():
        try:
            res = await srv.call_tool("create_design", args)
            text = "".join(getattr(c, "text", "") for c in res.content if getattr(c, "type", "") == "text")
            return text, bool(getattr(res, "is_error", False) or getattr(res, "isError", False))
        except Exception as e:
            return str(e), True
    try:
        text, err = asyncio.run(run())
    finally:
        try:
            mcp_server.studio().kernel.shutdown()
        except Exception:
            pass
    out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t30", "is_error": err,
                                                  "content": [{"type": "text", "text": text}]}]}})
    hit = re.search(r'"(?:project|id)"\s*:\s*"([A-Za-z0-9_-]+)"', text)
    reply = "You said: " + message.splitlines()[0] + "\n\nProject: " + (hit.group(1) if hit and not err else "none")
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}})
    out({"type": "result", "total_cost_usd": 0.0, "num_turns": 1, "session_id": sid})
    return 0


def _purpose(message: str):
    line = next((ln for ln in message.splitlines() if ln.startswith("Purpose:")), "")
    return "game" if "game asset" in line else "model" if "just a 3D model" in line else "print" if "3D printing" in line else None


def concepts(data: Path, message: str) -> str:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    os.environ.setdefault("FORM_DATA", str(data))
    from form import concepts as concepts_mod
    from form import config
    from form.studio import Studio
    st = Studio(config.load())
    items = [{"title": t, "rationale": why, "source": _source(t, expr)} for t, (expr, why) in TINY.items()]
    # "late" in the first line: the owner's case. Only one concept of the first call builds; the other two come from a
    # second call a few seconds later that does not name the group (it joins the open one: one picker)
    late = bool(re.search(r"\blate\b", message.splitlines()[0]))
    broken = {"title": "Knurl", "source": "from form.recipes.base import Recipe\n\nclass Design(Recipe):\n"
                                         "    title = 'x'\n    def build(self, v):\n        raise RuntimeError('no')\n"}
    calls = [items[:1] + [broken], items[1:]] if late else [items]
    cid = os.environ.get("FORM_CONVERSATION") or None
    try:
        for n, batch in enumerate(calls):
            if n:
                time.sleep(3.0)
            tid = f"t5{n}"
            out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "mcp__form__propose_concepts",
                                                               "input": {"name": "Desk hook", "concepts": [{"title": i["title"]} for i in batch]}}]}})
            board = concepts_mod.create(st, "Desk hook", batch, "A hook for the desk.", purpose=_purpose(message), by="fake",
                                        conversation=cid)
            link(data, None, "propose_concepts", role="concept", group=board["id"])
            for m in board["members"]:
                link(data, m["project"], "propose_concepts", role="concept", group=board["id"])
            out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid,
                                                          "content": [{"type": "text", "text": json.dumps(board, default=str)}]}]}})
    finally:
        st.kernel.shutdown()
    if re.search(r"\blook\b", message.splitlines()[0]) and len(board["members"]) > 1:
        time.sleep(2.5)                  # the agent renders a concept a moment after proposing them (the owner's case)
        b = board["members"][1]["project"]
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t8", "name": "mcp__form__render",
                                                           "input": {"project": b, "view": "iso"}}]}})
        st.activity(b, "look", "Looking at the iso view", by="fake", view="iso")      # what render's act() writes
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t8",
                                                      "content": [{"type": "text", "text": "Rendered concept B."}]}]}})
        time.sleep(1.5)
    return "Concepts: " + ", ".join(f"{m['letter']} {m['title']}" for m in board["members"])


def replacement(data: Path, message: str) -> str:
    """Replace a broken part (form/replace.py): a tiny block design, reported as create_design, with a commit in the
    activity log so the app follows it; then measure() asks for its size."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    os.environ.setdefault("FORM_DATA", str(data))
    from form import config
    from form.studio import Studio
    name = message.splitlines()[0].split(":", 1)[1].strip().rstrip(".") or "Replacement"
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t7", "name": "mcp__form__create_design",
                                                       "input": {"name": name}}]}})
    st = Studio(config.load())
    try:
        p = st.create_design(name, _source("Block", TINY["Block"][0]), purpose=_purpose(message))
        st.activity(p["id"], "commit", f"Created {name} (r01)", by="fake")
    finally:
        st.kernel.shutdown()
    link(data, p["id"], "create_design")
    out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t7",
                                                  "content": [{"type": "text", "text": json.dumps({"project": {"id": p["id"]}})}]}]}})
    return f"Replacement: {name}"


def measure(data: Path) -> str:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from form import ask
    projects = []
    for d in data.iterdir():
        try:
            p = json.loads((d / "project.json").read_text(encoding="utf-8"))
            projects.append((p.get("created", 0), p))
        except (OSError, ValueError):
            continue
    if not projects:
        return "You measured: nothing (no project)"
    p = max(projects, key=lambda t: t[0])[1]
    head = next(r for r in p["revisions"] if r["n"] == p["head"])
    param, value = next(iter(head["values"].items()))
    q = ask.measure_question(f"How wide is it ({param})?", p["id"], param, where="Across the widest part, side to side",
                             tolerance_mm=0.1, diagram={"shape": "box", "axis": "x"}, current=value,
                             why="It sets the size of the design.")
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t6", "name": "mcp__form__ask_measurement",
                                                       "input": {"project": p["id"], "param": param, "question": q["question"]}}]}})
    folder = os.environ.get(ask.ENV_DIR)
    if not folder:
        res = ask.unreachable(q)
    else:
        qid = ask.post(Path(folder), q, 120)
        t0 = time.time()
        while True:
            st, extra = ask.state(Path(folder), qid)
            if st != "open":
                break
            if time.time() - t0 > 120:
                ask.close(Path(folder), qid, "timeout")
            time.sleep(0.1)
        res = ask.measure_result(q, st, extra)
    out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t6",
                                                  "content": [{"type": "text", "text": json.dumps(res)}]}]}})
    if res.get("answered") and res.get("value") is not None:
        return f"You measured: {res['value']:g} mm with {res.get('method')}"
    return f"You measured: nothing ({res.get('reason', 'no number')})"


SKETCH_HEADING = "Sketch drawn in Form Studio (structured geometry, mm, y up):"


def received(message: str) -> list:
    lines, out_ = message.splitlines(), []
    if "Attached files:" in message:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from form.conversations import kind_of
        i = lines.index("Attached files:")
        names = []
        for ln in lines[i + 1:]:
            if not ln.startswith("- "):
                break
            path = ln[2:].rsplit(" (", 1)[0]
            name = Path(path).name[7:]
            names.append(f"{name} ({kind_of(name)})")
        out_.append("I received: " + ", ".join(names))
    for i, ln in enumerate(lines):
        if ln.startswith(SKETCH_HEADING) and i + 1 < len(lines):
            try:
                s = json.loads(lines[i + 1])
                n = s.get("primitives_total", len(s.get("primitives", [])))
            except ValueError:
                n = "unreadable"
            out_.append(f"Sketch: {n} primitives")
    out_ += [ln for ln in lines if ln.startswith("Purpose:")]
    return out_


if __name__ == "__main__":
    sys.exit(main())
