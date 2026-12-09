from fastapi import FastAPI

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
        "message": "Core project scaffold is installed; specialized engines are not implemented yet.",
    }
