from fastapi import FastAPI, File, HTTPException, UploadFile

from app.ingestion.extract import MAX_FILE_BYTES, ExtractionError, extract_document

app = FastAPI(
    title="Universal Intelligence Engine",
    description="A modular engine for reading, analyzing, and connecting knowledge from books.",
    version="0.1.0",
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Return a simple service health response."""
    return {"status": "ok", "service": "universal-intelligence-engine"}


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {
        "name": "Universal Intelligence Engine",
        "status": "foundation",
        "message": "Core extraction foundation is available; advanced engines are not implemented yet.",
    }


@app.post("/documents/extract", tags=["documents"])
async def extract_uploaded_document(file: UploadFile = File(...)) -> dict[str, object]:  # noqa: B008
    """Extract a temporary upload; this endpoint does not persist the original file."""
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 25 MiB limit.")
    try:
        result = extract_document(file.filename or "upload", content)
    except ExtractionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "filename": result.filename,
        "format": result.media_type,
        "sections": [
            {"locator": section.locator, "text": section.text}
            for section in result.sections
        ],
        "extracted_characters": result.extracted_characters,
        "complete": result.complete,
        "warnings": list(result.warnings),
        "persisted": False,
    }
