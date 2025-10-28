"""
Bounce Strategy Backtesting API - FastAPI Backend
"""
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import pandas as pd
import numpy as np
import uuid
import json
import os
from datetime import datetime
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging

from .core.backtest_engine import BacktestEngine
from .core.data_manager import DataManager
from .core.strategies import StrategyRegistry
from .models.schemas import (
    BacktestRequest, 
    BacktestResponse, 
    BacktestStatus, 
    TradeResult,
    EquityResult,
    GroupResult
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Bounce Strategy Backtesting API",
    description="API for backtesting bounce trading strategies",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify actual origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global storage for backtest jobs
backtest_jobs: Dict[str, Dict[str, Any]] = {}
executor = ThreadPoolExecutor(max_workers=4)

# Initialize core components
data_manager = DataManager()
backtest_engine = BacktestEngine()


@app.on_event("startup")
async def startup_event():
    """Initialize app on startup"""
    logger.info("Starting Bounce Strategy Backtesting API")
    os.makedirs("./cache", exist_ok=True)
    os.makedirs("./results", exist_ok=True)


@app.get("/")
async def root():
    """Health check endpoint"""
    return {"message": "Bounce Strategy Backtesting API is running"}


@app.get("/api/v1/health")
async def health_check():
    """Detailed health check"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0"
    }


@app.get("/api/v1/strategies")
async def list_strategies():
    """List available strategies and defaults"""
    return {"strategies": StrategyRegistry.list()}


@app.post("/api/v1/chart/{ticker}")
async def get_ticker_chart(
    ticker: str,
    request: BacktestRequest
):
    """Get chart data with signals for a specific ticker"""
    try:
        from .core.backtest_engine import BacktestEngine
        from .core.data_manager import DataManager
        
        # Get data
        data_manager = DataManager()
        df = data_manager.get_ticker_data(
            ticker=ticker,
            start_date=request.start_date,
            end_date=request.end_date,
            data_source=request.data_source.value,
            cache_dir=request.cache_dir,
        )
        
        if df is None or df.empty:
            raise HTTPException(status_code=404, detail=f"No data found for ticker {ticker}")
        
        # Run backtest to get signals
        engine = BacktestEngine()
        engine_params = request.merged_params()
        
        trades, equity = engine.backtest_single_ticker(df=df, **engine_params)
        
        # Prepare chart data
        chart_data = []
        for idx, row in df.iterrows():
            chart_data.append({
                "date": idx.strftime("%Y-%m-%d"),
                "open": float(row["Open"]),
                "high": float(row["High"]),
                "low": float(row["Low"]),
                "close": float(row["Close"]),
                "volume": int(row["Volume"])
            })
        
        # Add trade signals
        signals = []
        if not trades.empty:
            for _, trade in trades.iterrows():
                signals.append({
                    "entry_date": trade["entry_date"].strftime("%Y-%m-%d"),
                    "exit_date": trade["exit_date"].strftime("%Y-%m-%d"),
                    "entry_price": float(trade["entry_px"]),
                    "exit_price": float(trade["exit_px"]),
                    "return_pct": float(trade["ret_pct"]),
                    "reason": trade["reason"]
                })
        
        return {
            "ticker": ticker,
            "data": chart_data,
            "signals": signals,
            "summary": engine.summarize_trades(trades)
        }
        
    except Exception as e:
        logger.error(f"Chart data error for {ticker}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/backtest", response_model=BacktestResponse)
async def start_backtest(
    request: BacktestRequest,
    background_tasks: BackgroundTasks
):
    """Start a new backtest job"""
    job_id = str(uuid.uuid4())
    
    # Initialize job status
    backtest_jobs[job_id] = {
        "id": job_id,
        "status": "queued",
        "progress": 0,
        "created_at": datetime.now().isoformat(),
        "request": request.dict(),
        "result": None,
        "error": None
    }
    
    # Start backtest in background
    background_tasks.add_task(run_backtest, job_id, request)
    
    return BacktestResponse(
        job_id=job_id,
        status="queued",
        message="Backtest job started successfully"
    )


@app.get("/api/v1/backtest/{job_id}/status", response_model=BacktestStatus)
async def get_backtest_status(job_id: str):
    """Get the status of a backtest job"""
    if job_id not in backtest_jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job = backtest_jobs[job_id]
    return BacktestStatus(
        job_id=job_id,
        status=job["status"],
        progress=job["progress"],
        created_at=job["created_at"],
        updated_at=job.get("updated_at", job["created_at"]),
        error=job.get("error")
    )


@app.get("/api/v1/backtest/{job_id}/result")
async def get_backtest_result(job_id: str):
    """Get the result of a completed backtest job"""
    if job_id not in backtest_jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job = backtest_jobs[job_id]
    
    if job["status"] != "completed":
        raise HTTPException(
            status_code=400, 
            detail=f"Job is not completed. Current status: {job['status']}"
        )
    
    return job["result"]


@app.get("/api/v1/backtest/{job_id}/download/{result_type}")
async def download_result(job_id: str, result_type: str):
    """Download backtest results as CSV"""
    if job_id not in backtest_jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job = backtest_jobs[job_id]
    
    if job["status"] != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"Job is not completed. Current status: {job['status']}"
        )
    
    result = job["result"]
    
    if result_type == "trades":
        data = result.get("per_ticker_results", [])
    elif result_type == "groups":
        data = result.get("group_results", [])
    else:
        raise HTTPException(status_code=400, detail="Invalid result type")
    
    # Convert to CSV and return
    df = pd.DataFrame(data)
    csv_content = df.to_csv(index=False)
    
    from fastapi.responses import StreamingResponse
    import io
    
    return StreamingResponse(
        io.StringIO(csv_content),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={job_id}_{result_type}.csv"}
    )


@app.delete("/api/v1/backtest/{job_id}")
async def delete_backtest_job(job_id: str):
    """Delete a backtest job"""
    if job_id not in backtest_jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    del backtest_jobs[job_id]
    return {"message": f"Job {job_id} deleted successfully"}


@app.get("/api/v1/backtest")
async def list_backtest_jobs():
    """List all backtest jobs"""
    jobs = []
    for job_id, job_data in backtest_jobs.items():
        jobs.append({
            "job_id": job_id,
            "status": job_data["status"],
            "created_at": job_data["created_at"],
            "progress": job_data["progress"]
        })
    
    return {"jobs": jobs}


async def run_backtest(job_id: str, request: BacktestRequest):
    """Run backtest in background"""
    try:
        # Update status to running
        backtest_jobs[job_id]["status"] = "running"
        backtest_jobs[job_id]["updated_at"] = datetime.now().isoformat()
        
        logger.info(f"Starting backtest job {job_id}")
        
        # Load tickers from universe or parse from string
        if request.universe_csv:
            universe_df = pd.read_csv(request.universe_csv)
            tickers = universe_df['Ticker'].tolist()
            meta_df = universe_df.set_index('Ticker')
        else:
            tickers = [t.strip().upper() for t in request.tickers.split(',')]
            meta_df = None
        
        # Update progress
        backtest_jobs[job_id]["progress"] = 10
        
        # Run backtest using engine
        loop = asyncio.get_event_loop()
        # Merge params from strategy selection (if any)
        engine_params = request.merged_params()

        result = await loop.run_in_executor(
            executor,
            backtest_engine.run_universe_backtest,
            tickers,
            meta_df,
            request,
            engine_params
        )
        
        # Update progress
        backtest_jobs[job_id]["progress"] = 90
        
        # Format results
        per_ticker_results = result["per_ticker_results"].to_dict("records") if not result["per_ticker_results"].empty else []
        group_results = result["group_results"].to_dict("records") if not result["group_results"].empty else []
        
        final_result = {
            "per_ticker_results": per_ticker_results,
            "group_results": group_results,
            "summary": {
                "total_tickers": len(tickers),
                "successful_backtests": len(per_ticker_results),
                "failed_backtests": len(tickers) - len(per_ticker_results),
                "total_trades": sum(r.get("trades", 0) for r in per_ticker_results),
                "avg_win_rate": np.mean([r.get("win_rate_%", 0) for r in per_ticker_results]) if per_ticker_results else 0,
                "avg_return": np.mean([r.get("avg_ret_%", 0) for r in per_ticker_results]) if per_ticker_results else 0
            }
        }
        
        # Update job with results
        backtest_jobs[job_id]["status"] = "completed"
        backtest_jobs[job_id]["progress"] = 100
        backtest_jobs[job_id]["result"] = final_result
        backtest_jobs[job_id]["updated_at"] = datetime.now().isoformat()
        
        logger.info(f"Backtest job {job_id} completed successfully")
        
    except Exception as e:
        logger.error(f"Backtest job {job_id} failed: {str(e)}")
        backtest_jobs[job_id]["status"] = "failed"
        backtest_jobs[job_id]["error"] = str(e)
        backtest_jobs[job_id]["updated_at"] = datetime.now().isoformat()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
