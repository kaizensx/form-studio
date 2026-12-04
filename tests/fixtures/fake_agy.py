"""A stand-in for Antigravity CLI (agy) in stream-json mode, for tests.

    fake_agy.py <record.json> <mode> [agy flags...]

Reads NDJSON user events from stdin until it closes (as `agy --input-format stream-json` does), records its argv and
the events in <record.json>, and answers in agy's stream-json shape (event key "event", payload under the same key).
Modes: "reply" (text, one Form Studio tool call through call_mcp_tool, more text, result), "hang" (the reply, then
no result and no exit: agy#318), "apierror" (the account error agy 1.5.23 printed on a live run).
"""
import json
import sys
import time


def out(obj):
    print(json.dumps(obj), flush=True)


record, mode = sys.argv[1], sys.argv[2]
events = [json.loads(line) for line in sys.stdin if line.strip()]
with open(record, "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv, "events": events}, f, ensure_ascii=False)
cid = "11111111-2222-3333-4444-555555555555"
args = sys.argv[3:]
model = args[args.index("--model") + 1] if "--model" in args else None
init = {"cwd": ".", "tools": ["call_mcp_tool", "view_file"], "permission_mode": "request-review"}
if model:
    init["model"] = model
out({"event": "init", "conversation_id": cid, "init": init})


def step(i, state, stype, **kw):
    out({"event": "step_update", "step_update": dict({"conversation_id": cid, "step_index": i, "state": state,
                                                      "step_type": stype}, **kw)})


step(0, "DONE", "user_input")
if mode == "apierror":
    step(1, "DONE", "error_message")
    msg = ("Agent Platform API has not been used in project example-project before or it is disabled. Enable it by "
           "visiting https://console.developers.google.com/apis/api/aiplatform.googleapis.com/overview?project=example-project "
           "then retry.")
    print("error: " + msg, file=sys.stderr, flush=True)
    out({"event": "result", "result": {"conversation_id": cid, "status": "ERROR", "response": "", "error": msg,
                                       "duration_seconds": 0, "num_turns": 1, "finished_reason": "error"}})
    sys.exit(3)
step(1, "ACTIVE", "agent_response", text_delta="Got ")
step(1, "ACTIVE", "agent_response", text_delta=f"{sum(len(e['message']['content']) for e in events)} characters.")
step(1, "DONE", "agent_response")
call = {"server_name": "form", "tool_name": "render", "arguments": {"project": "box", "view": "iso"}}
step(2, "ACTIVE", "tool", tool_name="call_mcp_tool", tool_info={"name": "call_mcp_tool", "parameters": call})
step(2, "DONE", "tool", tool_name="call_mcp_tool",
     tool_info={"name": "call_mcp_tool", "parameters": call, "output": "Rendered box (iso)."})
step(3, "ACTIVE", "agent_response", text_delta='Done: the box is rendered from the iso view, 40 x 30 x 20 mm at r01, and nothing is left open.')
step(3, "DONE", "agent_response")
if mode == "hang":
    time.sleep(600)
out({"event": "result", "result": {"conversation_id": cid, "status": "SUCCESS", "response": 'Done: the box is rendered from the iso view, 40 x 30 x 20 mm at r01, and nothing is left open.', "duration_seconds": 1.2,
                                   "num_turns": 1, "usage": {"input_tokens": 120, "output_tokens": 30, "thinking_tokens": 5,
                                                             "cache_read_tokens": 0, "total_tokens": 155}}})
