"""
GEO System - Web API (FastAPI)

Run locally:
    uvicorn api:app --reload
Then open http://127.0.0.1:8000/docs for the interactive API page.

Endpoints
    GET    /health              service + database + model status
    POST   /analyze             run the full GEO analysis (and save it to Neon)
    POST   /predict             XGBoost citation probability + feature contributions
    POST   /compare             analyze several pages against one topic
    GET    /analyses            saved reports (history)
    GET    /analyses/{id}       one saved report
    DELETE /analyses/{id}       delete one saved report
    DELETE /analyses            clear saved reports
    GET    /model               model metadata / metrics
"""

import os
from contextlib import asynccontextmanager
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests

load_dotenv()  # read backend/.env before anything below looks at environment variables

import db
from pipeline import run_analysis, InvalidURLError
from predict import (
    predict_citation,
    model_status,
    PredictorUnavailable,
    feature_vector_from_analysis,
)


def _init_db():
    try:
        conn = db.connect()
        if conn:
            try:
                db.init_schema(conn)
            finally:
                conn.close()
    except Exception as exc:  # DB downtime must not prevent the API from starting
        print(f"! Database not ready at startup: {str(exc)[:200]}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _init_db()
    yield


app = FastAPI(title="GEO Analyzer API", version="1.0.0", lifespan=lifespan)

# Allow the React frontend. Set FRONTEND_ORIGINS (comma-separated) in production;
# "*" keeps local development and the Vite dev server working out of the box.
_origins = os.getenv("FRONTEND_ORIGINS", "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _origins.strip() == "*" else [o.strip() for o in _origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AnalyzeRequest(BaseModel):
    url: str
    keyword: Optional[str] = ""
    with_recommendations: bool = True


class PredictRequest(BaseModel):
    url: str = ""
    target_query: Optional[str] = ""
    features: Optional[dict] = None


class CompareRequest(BaseModel):
    urls: list[str]
    keyword: Optional[str] = ""


@app.get("/health")
def health():
    db_ok = False
    try:
        conn = db.connect()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                    cur.fetchone()
                db_ok = True
            finally:
                conn.close()
    except Exception:
        db_ok = False
    return {
        "status": "ok",
        "database": "connected" if db_ok else "unavailable",
        "model": model_status(),
    }


@app.get("/model")
def model_info():
    return model_status()


@app.post("/analyze")
def analyze(req: AnalyzeRequest):
    try:
        result = run_analysis(req.url, req.keyword or "", req.with_recommendations)
    except InvalidURLError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=502, detail=f"Could not fetch the page: {e}")

    # Persist to Neon PostgreSQL. Never fail the analysis because the DB is down.
    try:
        conn = db.connect()
        if conn:
            try:
                saved_id, created_at = db.save_analysis(conn, result)
                result["id"] = saved_id
                result["created_at"] = created_at.isoformat()
            finally:
                conn.close()
    except Exception as exc:
        result["persistence_error"] = str(exc)[:200]

    return result


@app.post("/predict")
def predict(req: PredictRequest):
    features = req.features
    if not features:
        # Older clients only send url + target_query: analyze the page once so
        # the prediction is still based on the documented feature vector.
        if not req.url:
            raise HTTPException(status_code=400, detail="Provide features or a url to analyze")
        try:
            analysis = run_analysis(req.url, req.target_query or "", with_recommendations=False)
        except InvalidURLError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except requests.exceptions.RequestException as e:
            raise HTTPException(status_code=502, detail=f"Could not fetch the page: {e}")
        features = analysis.get("model_features") or feature_vector_from_analysis(analysis)

    try:
        return predict_citation(features)
    except PredictorUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/compare")
def compare(req: CompareRequest):
    if not req.urls:
        raise HTTPException(status_code=400, detail="Provide at least one URL")
    if len(req.urls) > 6:
        raise HTTPException(status_code=400, detail="At most 6 pages can be compared at once")
    rows = []
    for url in req.urls:
        try:
            data = run_analysis(url, req.keyword or "", with_recommendations=False)
            rows.append({"url": url, "ok": True, "data": data})
        except InvalidURLError as e:
            rows.append({"url": url, "ok": False, "error": str(e)})
        except requests.exceptions.RequestException as e:
            rows.append({"url": url, "ok": False, "error": f"Could not fetch the page: {e}"})
    return {"keyword": req.keyword or "", "rows": rows}


@app.get("/analyses")
def list_analyses(limit: int = 50, include_result: bool = False):
    try:
        conn = db.connect()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {str(exc)[:120]}")
    if not conn:
        raise HTTPException(status_code=503, detail="Database is not configured")
    try:
        return db.list_analyses(conn, limit=limit, include_result=include_result)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database query failed: {str(exc)[:120]}")
    finally:
        conn.close()


@app.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: int):
    try:
        conn = db.connect()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {str(exc)[:120]}")
    if not conn:
        raise HTTPException(status_code=503, detail="Database is not configured")
    try:
        row = db.get_analysis(conn, analysis_id)
    finally:
        conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return row


@app.delete("/analyses/{analysis_id}")
def delete_analysis(analysis_id: int):
    try:
        conn = db.connect()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {str(exc)[:120]}")
    if not conn:
        raise HTTPException(status_code=503, detail="Database is not configured")
    try:
        deleted = db.delete_analysis(conn, analysis_id)
    finally:
        conn.close()
    if not deleted:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return {"deleted": analysis_id}


@app.delete("/analyses")
def clear_analyses():
    try:
        conn = db.connect()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {str(exc)[:120]}")
    if not conn:
        raise HTTPException(status_code=503, detail="Database is not configured")
    try:
        count = db.clear_analyses(conn)
    finally:
        conn.close()
    return {"deleted": count}
