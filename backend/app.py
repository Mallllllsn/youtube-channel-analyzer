"""FastAPI app — YouTube Channel Analyzer by Toro (v2).

Run:  uvicorn backend.app:app --host 0.0.0.0 --port 8000
Then open http://localhost:8000
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .analyzer import history
from .analyzer.csv_engine import analyze_csv_bytes
from .analyzer.pdf_report import audit_pdf
from .analyzer.public_engine import competitor_audit, public_audit

ROOT = Path(__file__).resolve().parents[1]
app = FastAPI(title="YouTube Channel Analyzer by Toro", version="2.0.0")


class PublicRequest(BaseModel):
    channel: str
    lang: str = "hi"
    videos: int = 30
    save: bool = False
    tz: str = "Asia/Kolkata"


class CompetitorRequest(BaseModel):
    channels: list[str]
    lang: str = "hi"
    videos: int = 20
    tz: str = "Asia/Kolkata"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "app": "youtube-channel-analyzer",
            "version": "2.0.0", "brand": "Toro"}


@app.post("/api/public-audit")
def api_public_audit(req: PublicRequest) -> dict:
    if not req.channel.strip():
        raise HTTPException(400, "channel is required")
    try:
        result = public_audit(req.channel, lang=req.lang,
                              limit=max(5, min(req.videos, 50)), tz=req.tz)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if req.save:
        result["saved_id"] = history.save_audit(
            "public_audit", result.get("channel_name") or req.channel, result)
    return result


@app.post("/api/csv-audit")
async def api_csv_audit(file: UploadFile = File(...), lang: str = Form("hi"),
                        save: bool = Form(False)) -> dict:
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(400, "Please upload a .csv file")
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(400, "CSV too large (max 10 MB)")
    try:
        result = analyze_csv_bytes(raw, filename=file.filename or "upload.csv",
                                   lang=lang)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if save:
        result["saved_id"] = history.save_audit(
            "csv_audit", file.filename or "upload.csv", result)
    return result


@app.post("/api/competitor")
def api_competitor(req: CompetitorRequest) -> dict:
    try:
        return competitor_audit(req.channels, lang=req.lang,
                                limit=max(5, min(req.videos, 30)), tz=req.tz)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/sample-csv")
def api_sample_csv() -> FileResponse:
    """Download a ready-made sample Studio CSV to try the CSV audit."""
    sample = ROOT / "examples" / "sample-studio-report.csv"
    if not sample.exists():
        raise HTTPException(404, "sample CSV not found")
    return FileResponse(sample, media_type="text/csv",
                        filename="sample-studio-report.csv")


@app.get("/api/history")
def api_history() -> dict:
    return {"items": history.list_audits()}


@app.get("/api/history/{audit_id}")
def api_history_one(audit_id: int) -> dict:
    payload = history.get_audit(audit_id)
    if payload is None:
        raise HTTPException(404, "saved audit not found")
    return payload


@app.get("/api/history/{audit_id}/pdf")
def api_history_pdf(audit_id: int) -> Response:
    payload = history.get_audit(audit_id)
    if payload is None:
        raise HTTPException(404, "saved audit not found")
    return Response(audit_pdf(payload), media_type="application/pdf",
                    headers={"Content-Disposition":
                             f'attachment; filename="audit-{audit_id}.pdf"'})


@app.post("/api/pdf")
def api_pdf(payload: dict) -> Response:
    return Response(audit_pdf(payload), media_type="application/pdf",
                    headers={"Content-Disposition":
                             'attachment; filename="audit.pdf"'})


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "frontend" / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "frontend" / "static"),
          name="static")
