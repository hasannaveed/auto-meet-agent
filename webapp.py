"""
Web API — REST backend for the manual-meetings web UI.

Runs as a standalone process, independent of main.py:

    python webapp.py

It reads/writes the same manual_meetings.json file main.py's bot uses
(ManualMeetingStore already reloads from disk before every read, which is
exactly what makes this safe to run as a separate process). The bot still
does all the actual joining/recording/summarizing — this process only
lets you add/list/cancel meetings and read back the generated notes.

In dev, run the Vite frontend separately (`npm run dev` in frontend/) —
its dev server proxies /api to this process. In production, run
`npm run build` once and this process serves the built frontend/dist
directly, so `python webapp.py` alone is enough.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from manual_meetings import ManualMeetingStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("WebApp")

app = FastAPI(title="Auto Class Joiner — Web API")
store = ManualMeetingStore(Path("manual_meetings.json"))


class CreateMeetingRequest(BaseModel):
    title: str
    link: str
    join_at: datetime
    duration_minutes: int = 60


@app.get("/api/meetings")
def list_meetings():
    now = datetime.now()
    return [m.to_dict() for m in store.list_all(now)]


@app.post("/api/meetings", status_code=201)
def create_meeting(req: CreateMeetingRequest):
    if req.join_at < datetime.now():
        raise HTTPException(status_code=400, detail="join_at is in the past")
    try:
        entry = store.add(req.link, req.join_at, title=req.title, duration_minutes=req.duration_minutes)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return entry.to_dict()


@app.delete("/api/meetings/{meeting_id}")
def cancel_meeting(meeting_id: str):
    if not store.remove(meeting_id):
        raise HTTPException(status_code=404, detail="Meeting not found")
    return {"ok": True}


def _read_meeting_file(meeting_id: str, attr: str) -> str:
    store.reload()
    meeting = store.get_by_id(meeting_id)
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")

    file_path = getattr(meeting, attr)
    if not file_path:
        raise HTTPException(status_code=404, detail="Not available yet")

    path = Path(file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File no longer exists")

    return path.read_text(encoding="utf-8")


@app.get("/api/meetings/{meeting_id}/notes")
def get_notes(meeting_id: str):
    return {"notes": _read_meeting_file(meeting_id, "notes_path")}


@app.get("/api/meetings/{meeting_id}/transcript")
def get_transcript(meeting_id: str):
    return {"transcript": _read_meeting_file(meeting_id, "transcript_path")}


# ── Serve the built frontend (after `npm run build` in frontend/), if present ──
_dist = Path(__file__).parent / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
    logger.info(f"Serving built frontend from {_dist}")
else:
    logger.info("frontend/dist not found — run the Vite dev server separately for the UI (npm run dev)")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8787)
