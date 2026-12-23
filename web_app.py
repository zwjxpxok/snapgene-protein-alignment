"""FastAPI web server for SnapGene Protein Alignment."""
from __future__ import annotations

import argparse
import io
import re
import shutil
import tempfile
import threading
import time
import uuid
import webbrowser
import zipfile
from pathlib import Path
from typing import Optional

import Bio
import numpy as np
import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from align import B62, detect_chinese_font, parse_fasta_text, run_alignment

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
JOBS_ROOT = Path(tempfile.gettempdir()) / "snapgene_protein_alignment_web_jobs"
JOBS_ROOT.mkdir(parents=True, exist_ok=True)

ALLOWED_FILES = {"report.pdf", "global.aln", "muscle.aln", "global.praln", "results.json"}
MAX_JOBS = 24
_jobs_lock = threading.Lock()
_job_registry: dict[str, Path] = {}

app = FastAPI(title="Protein Pairwise Alignment Studio", version="1.0.0")
if WEB_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


def _prune_old_jobs() -> None:
    with _jobs_lock:
        if len(_job_registry) <= MAX_JOBS:
            return
        excess = len(_job_registry) - MAX_JOBS
        for old_id in list(_job_registry.keys())[:excess]:
            old_dir = _job_registry.pop(old_id, None)
            if old_dir and old_dir.exists():
                shutil.rmtree(old_dir, ignore_errors=True)


def _normalize_fasta_input(raw_text: str, default_name: str, source: str) -> tuple[str, str]:
    text = raw_text.strip()
    if not text:
        raise ValueError(f"{source}: 序列为空")
    if not text.startswith(">"):
        text = f">{default_name}\n{text}"
    return parse_fasta_text(text, source=source)


def _parse_sites(raw: str) -> list[int]:
    cleaned = raw.strip()
    if not cleaned:
        return []
    tokens = [t for t in re.split(r"[\s,;，；]+", cleaned) if t]
    sites: list[int] = []
    for tok in tokens:
        if not tok.isdigit() or int(tok) <= 0:
            raise ValueError(f"无效的位点编号: {tok}（请输入正整数）")
        val = int(tok)
        if val not in sites:
            sites.append(val)
    return sites


def _build_alignment_payload(pair: tuple[str, str]) -> dict:
    a, b = pair
    scores: list[Optional[int]] = []
    kinds: list[str] = []
    for x, y in zip(a, b):
        if "-" in (x, y):
            scores.append(None)
            kinds.append("gap")
        elif x == y:
            scores.append(int(B62[x, y]))
            kinds.append("identical")
        elif B62[x, y] > 0:
            scores.append(int(B62[x, y]))
            kinds.append("similar")
        else:
            scores.append(int(B62[x, y]))
            kinds.append("mismatch")
    return {"a": a, "b": b, "scores": scores, "kinds": kinds}


def _build_histogram(null_scores: list[float], observed: float, bins: int = 24) -> Optional[dict]:
    if not null_scores:
        return None
    arr = np.asarray(null_scores, dtype=float)
    lo = float(arr.min())
    hi = float(arr.max())
    if hi == lo:
        lo -= 1.0
        hi += 1.0
    counts, edges = np.histogram(arr, bins=min(bins, max(6, len(arr) // 5)))
    return {
        "counts": [int(c) for c in counts],
        "edges": [round(float(e), 2) for e in edges],
        "observed": float(observed),
        "min": float(arr.min()),
        "max": float(arr.max()),
        "mean": round(float(arr.mean()), 2),
        "std": round(float(arr.std()), 2),
    }


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html_path = WEB_DIR / "index.html"
    if not html_path.is_file():
        raise HTTPException(status_code=500, detail="Frontend assets missing")
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/api/info")
def api_info() -> dict:
    detected = detect_chinese_font()
    return {
        "biopython": Bio.__version__,
        "numpy": np.__version__,
        "detected_font": str(detected) if detected else None,
        "has_demo": (ROOT / "demo-a.fasta").is_file() and (ROOT / "demo-b.fasta").is_file(),
    }


@app.get("/api/demo")
def api_demo() -> dict:
    demo_a = ROOT / "demo-a.fasta"
    demo_b = ROOT / "demo-b.fasta"
    if not (demo_a.is_file() and demo_b.is_file()):
        raise HTTPException(status_code=404, detail="Demo FASTA files not found")
    return {
        "text_a": demo_a.read_text(encoding="utf-8"),
        "text_b": demo_b.read_text(encoding="utf-8"),
        "sites": "8, 16, 28",
        "shuffle": 199,
        "seed": 103,
        "note": "示例两条合成蛋白在全长范围内高度保守，仅存在 1 个空位与少量正分替换，用于演示全局比对与位点映射。",
    }


@app.post("/api/align")
async def api_align(
    text_a: str = Form(""),
    text_b: str = Form(""),
    file_a: Optional[UploadFile] = File(None),
    file_b: Optional[UploadFile] = File(None),
    sites: str = Form(""),
    shuffle: int = Form(999),
    seed: int = Form(103),
    note: str = Form(""),
    auto_font: bool = Form(True),
    font_path: str = Form(""),
    muscle_exe: str = Form(""),
    praln_file: Optional[UploadFile] = File(None),
    aligned_file: Optional[UploadFile] = File(None),
) -> dict:
    if shuffle < 0 or shuffle > 10000:
        raise HTTPException(status_code=400, detail="随机打乱次数需在 0 至 10000 之间")
    if seed < 0:
        raise HTTPException(status_code=400, detail="随机种子需为非负整数")
    if praln_file and praln_file.filename and aligned_file and aligned_file.filename:
        raise HTTPException(status_code=400, detail="不能同时上传 SnapGene .praln 和已比对 FASTA")

    try:
        raw_a = (await file_a.read()).decode("utf-8-sig") if (file_a and file_a.filename) else text_a
        raw_b = (await file_b.read()).decode("utf-8-sig") if (file_b and file_b.filename) else text_b
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="FASTA 文件需为 UTF-8 编码文本") from exc

    try:
        parsed_a = _normalize_fasta_input(raw_a, "Protein_A", "参考序列 A")
        parsed_b = _normalize_fasta_input(raw_b, "Protein_B", "待比较序列 B")
        site_list = _parse_sites(sites)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id = uuid.uuid4().hex[:12]
    job_workspace = JOBS_ROOT / job_id
    out_dir = job_workspace / "output"
    job_workspace.mkdir(parents=True, exist_ok=True)

    praln_path: Optional[Path] = None
    aligned_path: Optional[Path] = None
    try:
        if praln_file and praln_file.filename:
            praln_path = job_workspace / "input.praln"
            praln_path.write_bytes(await praln_file.read())
        if aligned_file and aligned_file.filename:
            aligned_path = job_workspace / "aligned.fasta"
            aligned_path.write_bytes(await aligned_file.read())

        resolved_font: Optional[Path] = None
        if font_path.strip():
            resolved_font = Path(font_path.strip())
            if not resolved_font.is_file():
                raise ValueError(f"指定的字体文件不存在: {resolved_font}")
        elif auto_font:
            resolved_font = detect_chinese_font()

        resolved_muscle = Path(muscle_exe.strip()) if muscle_exe.strip() else None

        t0 = time.perf_counter()
        meta, pairs, null_scores = run_alignment(
            parsed_a,
            parsed_b,
            out_dir,
            muscle_exe=resolved_muscle,
            praln=praln_path,
            aligned=aligned_path,
            sites=site_list,
            shuffle=shuffle,
            seed=seed,
            font=resolved_font,
            note=note.strip(),
            return_null_scores=True,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000)
    except Exception as exc:
        shutil.rmtree(job_workspace, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    with _jobs_lock:
        _job_registry[job_id] = out_dir
    _prune_old_jobs()

    files = sorted(f.name for f in out_dir.iterdir() if f.is_file() and f.name in ALLOWED_FILES)
    alignments = {method: _build_alignment_payload(pair) for method, pair in pairs.items()}
    histogram = _build_histogram(null_scores, meta["global_score"]) if null_scores else None

    return {
        "job_id": job_id,
        "elapsed_ms": elapsed_ms,
        "meta": meta,
        "alignments": alignments,
        "histogram": histogram,
        "files": files,
        "font_used": str(resolved_font) if resolved_font else "STSong-Light (CID)",
    }


def _resolve_job_dir(job_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{12}", job_id):
        raise HTTPException(status_code=404, detail="无效的任务编号")
    with _jobs_lock:
        out_dir = _job_registry.get(job_id)
    if not out_dir or not out_dir.is_dir():
        candidate = JOBS_ROOT / job_id / "output"
        if candidate.is_dir():
            out_dir = candidate
        else:
            raise HTTPException(status_code=404, detail="结果已过期或不存在，请重新运行比对")
    return out_dir


@app.get("/api/jobs/{job_id}/files/{filename}")
def download_job_file(job_id: str, filename: str, inline: bool = Query(False)):
    if filename not in ALLOWED_FILES:
        raise HTTPException(status_code=404, detail="不允许访问该文件")
    out_dir = _resolve_job_dir(job_id)
    target = out_dir / filename
    if not target.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    media_map = {
        ".pdf": "application/pdf",
        ".json": "application/json; charset=utf-8",
        ".aln": "text/plain; charset=utf-8",
        ".praln": "application/octet-stream",
    }
    media_type = media_map.get(target.suffix.lower(), "application/octet-stream")
    headers = {}
    if inline:
        headers["Content-Disposition"] = f'inline; filename="{filename}"'
        return FileResponse(target, media_type=media_type, headers=headers)
    return FileResponse(target, media_type=media_type, filename=filename)


@app.get("/api/jobs/{job_id}/bundle.zip")
def download_job_bundle(job_id: str):
    out_dir = _resolve_job_dir(job_id)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(out_dir.iterdir()):
            if f.is_file() and f.name in ALLOWED_FILES:
                zf.write(f, arcname=f.name)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="alignment-{job_id}.zip"'},
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="SnapGene Protein Alignment Web Studio")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}"
    if not args.no_browser:
        threading.Timer(0.9, lambda: webbrowser.open(url)).start()
    print(f"Protein Alignment Web Studio running at {url}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
