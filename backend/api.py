"""
GEO System - Web API (FastAPI)

Run locally:
    uvicorn api:app --reload
Then open http://127.0.0.1:8000/docs for the interactive API page.

Endpoints
    GET    /health                  service, database, model and integration status
    POST   /analyze                 full GEO analysis + citation prediction + competitor discovery (saved to Neon)
    POST   /predict                 XGBoost citation probability + feature contributions
    POST   /competitors/discover    find real top-ranking competitor pages for a topic
    POST   /compare                 analyze several pages against one topic
    GET    /analyses                saved reports (history)
    GET    /analyses/{id}           one saved report
    DELETE /analyses/{id}           delete one saved report
    DELETE /analyses                clear saved reports
    GET    /model                   model metadata / metrics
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
from pipeline import run_analysis, InvalidURLError, validate_url
from competitors import discover_competitors, discovery_info
from predict import (
    predict_citation,
    model_status,
    PredictorUnavailable,
    feature_vector_from_analysis,
)

APP_VERSION = "1.1.0"
DEFAULT_GEMINI_MODEL = "gemini-3.6-flash"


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


app = FastAPI(title="GEO Analyzer API", version=APP_VERSION, lifespan=lifespan)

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
    with_competitors: bool = True
    save: bool = True  # competitor benchmarking passes False to keep history clean


class PredictRequest(BaseModel):
    url: str = ""
    target_query: Optional[str] = ""
    features: Optional[dict] = None


class DiscoverCompetitorsRequest(BaseModel):
    keyword: str = ""
    url: Optional[str] = ""
    limit: int = 5


class CompareRequest(BaseModel):
    urls: list[str]
    keyword: Optional[str] = ""


def _attach_citation(result: dict) -> dict:
    """Add citation_prediction from the trained model, recording failures honestly."""
    try:
        features = result.get("model_features") or feature_vector_from_analysis(result)
        result["citation_prediction"] = predict_citation(features)
        result["citation_prediction_error"] = None
    except PredictorUnavailable as exc:
        result["citation_prediction"] = None
        result["citation_prediction_error"] = str(exc)
    except Exception as exc:  # keep the GEO report usable if prediction breaks
        result["citation_prediction"] = None
        result["citation_prediction_error"] = f"Citation prediction failed: {str(exc)[:200]}"
    return result


def _attach_competitors(result: dict, with_competitors: bool) -> dict:
    """Discover real competitor candidates for the analysis topic (non-fatal)."""
    if not with_competitors:
        result["competitors"] = None
        result["competitors_skipped"] = True
        return result
    topic = (result.get("target_query") or "").strip()
    try:
        result["competitors"] = discover_competitors(
            topic, own_url=result.get("url", ""), limit=5
        )
    except Exception as exc:  # discovery must never discard a completed analysis
        result["competitors"] = {
            "status": "unavailable",
            "topic": topic,
            "provider": "searxng",
            "instance": None,
            "candidates": [],
            "errors": [str(exc)[:200]],
            "message": "Competitor discovery failed. You can still compare pages manually.",
        }
    result["competitors_skipped"] = False
    return result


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

    model = model_status()
    db_configured = bool(os.getenv("DATABASE_URL"))
    ai_configured = bool(os.getenv("GEMINI_API_KEY"))
    return {
        "status": "ok",
        "version": APP_VERSION,
        "database": "connected" if db_ok else "unavailable",
        "model": model,
        "services": {
            "database": {"configured": db_configured, "connected": db_ok},
            "citation_model": {
                "available": bool(model.get("available")),
                "model_version": model.get("model_version"),
                "detail": model.get("detail"),
            },
            "recommendations": {
                "configured": ai_configured,
                "provider": "Google Gemini",
                "model": os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL,
                "fallback": "Rule-based recommendations from measured signals",
            },
            "competitor_discovery": discovery_info(),
        },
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

    _attach_citation(result)
    _attach_competitors(result, req.with_competitors)

    if not req.save:
        return result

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


@app.post("/competitors/discover")
def discover_competitor_pages(req: DiscoverCompetitorsRequest):
    keyword = (req.keyword or "").strip()
    if len(keyword) < 2:
        raise HTTPException(status_code=400, detail="Provide a topic with at least 2 characters")
    if len(keyword) > 300:
        raise HTTPException(status_code=400, detail="Topic is too long (maximum 300 characters)")
    own_url = (req.url or "").strip()
    if own_url:
        try:
            validate_url(own_url)
        except InvalidURLError as e:
            raise HTTPException(status_code=400, detail=f"Invalid page URL: {e}")
    limit = min(max(int(req.limit), 1), 8)
    result = discover_competitors(keyword, own_url=own_url, limit=limit, timeout=10)
    if result.get("status") == "unavailable":
        errors = result.get("errors") or []
        detail = result.get("message") or "Competitor discovery is unavailable"
        if errors:
            detail = f"{detail} ({errors[0]})"
        raise HTTPException(status_code=502, detail=detail[:320])
    return result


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
