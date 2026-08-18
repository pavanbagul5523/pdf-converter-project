import os
import uuid
import logging
from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] - %(message)s"
)
logger = logging.getLogger("EmersonPDFConverter")

app = FastAPI(title="Emerson PDF Processing Utility")

# Add GZip Middleware to compress responses and decrease loading time
app.add_middleware(GZipMiddleware, minimum_size=1000)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

TEMP_DIR = os.path.join(os.path.dirname(__file__), "temp_conversions")
os.makedirs(TEMP_DIR, exist_ok=True)

FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))

def cleanup_temp_files(pdf_path: str, docx_path: str):
    logger.info(f"Cleanup initiated for task file: {os.path.basename(pdf_path)}")
    for path in [pdf_path, docx_path]:
        if os.path.exists(path):
            try:
                os.remove(path)
            except Exception as err:
                logger.error(f"Cleanup error on {path}: {err}")

def execute_pdf_conversion(pdf_path: str, docx_path: str):
    logger.info(f"Processing PDF conversion on: {pdf_path}")
    # Lazy import inside execution to speed up app startup time
    from pdf2docx import Converter
    cv = Converter(pdf_path)
    cv.convert(docx_path, start=0, end=None)
    cv.close()

# Serve Frontend Root
@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        with open(index_path, "r", encoding="utf-8") as f:
            return f.read()
    raise HTTPException(status_code=404, detail="Frontend index.html not found.")

@app.post("/api/convert")
async def convert_pdf_to_word(
    background_tasks: BackgroundTasks, 
    file: UploadFile = File(...)
):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Invalid file type. Only PDF documents are permitted.")

    task_id = str(uuid.uuid4())[:8]
    pdf_path = os.path.join(TEMP_DIR, f"input_{task_id}.pdf")
    docx_path = os.path.join(TEMP_DIR, f"output_{task_id}.docx")

    try:
        contents = await file.read()
        with open(pdf_path, "wb") as f:
            f.write(contents)

        execute_pdf_conversion(pdf_path, docx_path)
        background_tasks.add_task(cleanup_temp_files, pdf_path, docx_path)

        original_name_without_ext = os.path.splitext(file.filename)[0]
        formatted_download_name = f"{original_name_without_ext}_converted.docx"

        return FileResponse(
            path=docx_path,
            filename=formatted_download_name,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    except Exception as exc:
        logger.error(f"Execution failure: {str(exc)}", exc_info=True)
        if os.path.exists(pdf_path):
            os.remove(pdf_path)
        raise HTTPException(status_code=500, detail=f"Conversion error: {str(exc)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)