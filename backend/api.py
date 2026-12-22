"""
GEO System - Web API (FastAPI)

Run locally:
    uvicorn api:app --reload
Then open http://127.0.0.1:8000/docs for the interactive API page.
"""

from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests

from pipeline import run_analysis, InvalidURLError

app = FastAPI(title="GEO Analyzer API", version="0.1.0")

# Allow the React frontend (any origin for now; tighten after deployment)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AnalyzeRequest(BaseModel):
    url: str
    keyword: Optional[str] = ""
    with_recommendations: bool = True


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
def analyze(req: AnalyzeRequest):
    try:
        return run_analysis(req.url, req.keyword or "", req.with_recommendations)
    except InvalidURLError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=502, detail=f"Could not fetch the page: {e}")
