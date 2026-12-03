"""A stand-in for an agent CLI that takes its prompt on stdin, for tests. Speaks Claude Code's stream-json.

    stdin_agent.py <record.json> [noread]

Reads stdin to its end (unless "noread": then it answers without reading it, as a CLI that ignores stdin would),
records its argv and what it read in <record.json>, and replies with the number of characters it received.
"""
import json
import sys


def out(obj):
    print(json.dumps(obj), flush=True)


record = sys.argv[1]
text = "" if sys.argv[2:3] == ["noread"] else sys.stdin.read()
with open(record, "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv, "stdin": text}, f, ensure_ascii=False)
out({"type": "system", "subtype": "init", "session_id": "stdin-1", "model": "stdin-model"})
out({"type": "assistant", "message": {"content": [{"type": "text", "text": f"Received {len(text)} characters."}]}})
out({"type": "result", "total_cost_usd": 0.0, "num_turns": 1, "session_id": "stdin-1"})
