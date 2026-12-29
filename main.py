import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from mangum import Mangum
from pdf2docx import Converter
from starlette.background import BackgroundTask

app = FastAPI(title="PDF Tools Backend")

# Restrict origins to your Cloudflare Pages domain in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Replace with ["https://yourdomain.com"] later
    allow_credentials=False,
    allow_methods=["POST", "GET", "OPTIONS"],
    allow_headers=["*"],
)


def cleanup(path: str):
    """Delete temporary directory after the file finishes downloading."""
    shutil.rmtree(path, ignore_errors=True)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/word-to-pdf")
async def word_to_pdf(file: UploadFile = File(...)):
    if not file.filename.lower().endswith((".docx", ".doc")):
        raise HTTPException(status_code=400, detail="Please upload a .docx or .doc file.")

    tmpdir = tempfile.mkdtemp()
    in_path = os.path.join(tmpdir, Path(file.filename).name)
    out_name = Path(file.filename).stem + ".pdf"
    out_path = os.path.join(tmpdir, out_name)

    try:
        with open(in_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        # LibreOffice Headless conversion (exact fonts + tables + colors + logos)
        cmd = [
            "soffice",
            "--headless",
            "--norestore",
            "--convert-to",
            "pdf",
            "--outdir",
            tmpdir,
            in_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0 or not os.path.exists(out_path):
            raise HTTPException(status_code=500, detail=f"Conversion failed: {result.stderr}")

        return FileResponse(
            out_path,
            media_type="application/pdf",
            filename=out_name,
            background=BackgroundTask(cleanup, tmpdir),
        )
    except HTTPException:
        cleanup(tmpdir)
        raise
    except Exception as e:
        cleanup(tmpdir)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/pdf-to-word")
async def pdf_to_word(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a .pdf file.")

    tmpdir = tempfile.mkdtemp()
    in_path = os.path.join(tmpdir, Path(file.filename).name)
    out_name = Path(file.filename).stem + ".docx"
    out_path = os.path.join(tmpdir, out_name)

    try:
        with open(in_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        # pdf2docx preserves paragraphs, tables, borders, and images
        cv = Converter(in_path)
        cv.convert(out_path, start=0, end=None)
        cv.close()

        if not os.path.exists(out_path):
            raise HTTPException(status_code=500, detail="PDF to Word conversion failed.")

        return FileResponse(
            out_path,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=out_name,
            background=BackgroundTask(cleanup, tmpdir),
        )
    except Exception as e:
        cleanup(tmpdir)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/edit-text")
async def edit_pdf_text(
    file: UploadFile = File(...),
    find_text: str = Form(...),
    replace_text: str = Form(...),
    page_num: Optional[int] = Form(None),  # 1-indexed; empty = all pages
):
    """Find and replace existing text cleanly using PyMuPDF redaction + re-insertion."""
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a .pdf file.")

    tmpdir = tempfile.mkdtemp()
    in_path = os.path.join(tmpdir, Path(file.filename).name)
    out_name = Path(file.filename).stem + "-edited.pdf"
    out_path = os.path.join(tmpdir, out_name)

    try:
        with open(in_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        doc = fitz.open(in_path)
        pages = [page_num - 1] if page_num else range(len(doc))
        replaced = 0

        for idx in pages:
            if idx < 0 or idx >= len(doc):
                continue
            page = doc[idx]
            hits = page.search_for(find_text)
            for rect in hits:
                # White out the original text cleanly in the PDF stream
                page.add_redact_annot(rect, fill=(1, 1, 1))
                replaced += 1
            if hits:
                page.apply_redactions()
                for rect in hits:
                    page.insert_textbox(
                        rect,
                        replace_text,
                        fontsize=max(7, rect.height * 0.78),
                        fontname="helv",
                        color=(0, 0, 0),
                        align=fitz.TEXT_ALIGN_LEFT,
                    )

        doc.save(out_path, garbage=4, deflate=True)
        doc.close()

        if replaced == 0:
            cleanup(tmpdir)
            raise HTTPException(status_code=404, detail=f"Text '{find_text}' not found in PDF.")

        return FileResponse(
            out_path,
            media_type="application/pdf",
            filename=out_name,
            background=BackgroundTask(cleanup, tmpdir),
        )
    except HTTPException:
        cleanup(tmpdir)
        raise
    except Exception as e:
        cleanup(tmpdir)
        raise HTTPException(status_code=500, detail=str(e))


# AWS Lambda entry point (for Function URL)
handler = Mangum(app)
