"""MCP tools for project knowledge (wave P, form/knowledge.py): read and add to what is known about a design, and
search everything on this computer. Registered by form/mcp_server.build()."""
from __future__ import annotations

from mcp.server.mcpserver import Context

from .studio import StudioError


def _wrap(fn):
    from .knowledge import KnowledgeError

    def go(*a, **kw):
        try:
            return fn(*a, **kw)
        except KnowledgeError as e:
            raise StudioError(str(e), e.hint) from None
    return go


def register_tools(mcp, studio, _run, RO, RW, _origin) -> None:
    from . import knowledge

    @mcp.tool(annotations=RW)
    async def project_knowledge(project: str, action: str = "read", text: str = "", kind: str = "note",
                                evidence: str = "", source: dict | None = None, note_id: str = "", answer: str = "",
                                template: str = "", file: str = "", doc: str = "", ctx: Context = None) -> dict:
        """Read or add to a design's knowledge: notes, decisions, open questions and references kept with the design
        across conversations, files attached to it and documents made from templates.
        action: "read" (default; the overview: brief and requirements, decisions with their source line, including
        the questions the person answered in conversations, open questions, notes, files by kind, documents with FMEA
        coverage, the family), "add" (text, kind note|decision|question|reference, evidence, source), "answer"
        (note_id, answer: closes an open question), "remove" (note_id), "attach" (file: a path the person gave),
        "template" (template requirements|prd|fmea|review: a Markdown document filled from the brief, checks and
        decisions), "doc" (doc: a document's slug, returns its text).
        Evidence: "specified" needs a source someone can check ({"type": "person"|"document"|"link"|"standard"|
        "conversation", "ref": ..., "quote": ...}); otherwise "assumed". Never "measured": only the person records
        a measurement (ask with ask_measurement). Record a decision when the person settles something, with their
        words as the quote, so the next conversation knows it."""
        st = studio()
        by = _origin(ctx)
        a = (action or "read").strip().lower()

        def go():
            if a == "read":
                ov = knowledge.overview(st, project)
                ov.pop("checks", None)
                return ov
            if a == "add":
                return {"added": knowledge.add(st, project, text, kind, evidence, source, by)}
            if a == "answer":
                return {"answered": knowledge.update(st, project, note_id, by, answer=answer)}
            if a == "remove":
                return knowledge.remove(st, project, note_id, by)
            if a == "attach":
                return {"attached": knowledge.attach(st, project, file, text, by)}
            if a == "template":
                return knowledge.make_doc(st, project, template, by)
            if a == "doc":
                return {"slug": doc, "text": knowledge.doc_text(st, project, doc)}
            raise StudioError(f"Unknown action “{action}”.", "Use read, add, answer, remove, attach, template or doc.")
        res = await _run(_wrap(go))
        if a != "read" and a != "doc":
            try:
                st.activity(project, "knowledge", f"Knowledge: {a} " + (text or template or file or note_id)[:120], by=by)
            except Exception:                        # noqa: BLE001 - the activity line is a courtesy
                pass
        return res

    @mcp.tool(annotations=RO)
    async def search_projects(query: str, limit: int = 20) -> dict:
        """Search everything on this computer: designs by name and by what they are (a description written from the
        brief, building block, features, size, colours and purpose: "red bracket", "case for a board"), their
        features and parameters, knowledge notes, documents, attached files and conversations. Nothing is sent
        anywhere. Returns ranked results, each with its group and the project it belongs to."""
        st = studio()
        return await _run(_wrap(knowledge.search), st, query, max(1, min(int(limit or 20), 60)))
