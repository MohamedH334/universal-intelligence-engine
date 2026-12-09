from fastapi import FastAPI, File, HTTPException, UploadFile

from app.core.config import settings
from app.ingestion.extract import MAX_FILE_BYTES, ExtractionError, extract_document
from app.knowledge.store import SQLiteDocumentStore
from app.orchestration.api import create_orchestration_router
from app.orchestration.store import SQLiteTaskStore

app = FastAPI(
    title="Universal Intelligence Engine",
    description="A modular engine for reading, analyzing, and connecting knowledge from books.",
    version="0.1.0",
)

database_path = settings.database_url.removeprefix("sqlite:///")
document_store = SQLiteDocumentStore(database_path)
task_store = SQLiteTaskStore(database_path)
app.include_router(create_orchestration_router(task_store))


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Return a simple service health response."""
    return {"status": "ok", "service": "universal-intelligence-engine"}


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {
        "name": "Universal Intelligence Engine",
        "status": "foundation",
        "message": "Core extraction and local document persistence are available; advanced engines are not implemented yet.",
    }


@app.post("/documents/extract", tags=["documents"])
async def extract_uploaded_document(file: UploadFile = File(...)) -> dict[str, object]:  # noqa: B008
    """Extract and persist an upload and its source-aware sections."""
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 25 MiB limit.")
    try:
        result = extract_document(
            file.filename or "upload",
            content,
            ocr_enabled=settings.ocr_enabled,
            ocr_languages=settings.ocr_languages,
            ocr_dpi=settings.ocr_dpi,
            ocr_max_pages=settings.ocr_max_pages,
        )
    except ExtractionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    document_id = document_store.save(result, content)
    return {
        "document_id": document_id,
        "filename": result.filename,
        "format": result.media_type,
        "sections": [
            {"locator": section.locator, "text": section.text}
            for section in result.sections
        ],
        "extracted_characters": result.extracted_characters,
        "complete": result.complete,
        "warnings": list(result.warnings),
        "coverage": result.coverage,
        "metadata": result.metadata,
        "persisted": True,
    }


@app.get("/documents/{document_id}", tags=["documents"])
def get_document(document_id: str) -> dict[str, object]:
    """Retrieve persisted document metadata and extracted sections."""
    document = document_store.get(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document
