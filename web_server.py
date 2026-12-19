"""Root launcher for the ROBO-KANNADALLI FastAPI Web Server."""

from backend.web_server import app  # noqa: F401

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.web_server:app", host="127.0.0.1", port=8000, reload=False)
