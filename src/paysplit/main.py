from fastapi import FastAPI

app = FastAPI(
    title="PaySplit API",
    description="Automated salary distribution platform",
    version="1.0.0",
)


@app.get("/")
def home():
    return {
        "application": "PaySplit",
        "message": "Welcome to PaySplit API",
        "status": "running",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "application": "PaySplit",
    }
