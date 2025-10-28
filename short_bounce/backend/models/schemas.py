"""
Pydantic models for API request/response schemas
"""
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
from typing import Mapping


class DataSource(str, Enum):
    YAHOO = "yahoo"
    STOOQ = "stooq"
    HYBRID = "hybrid"
    CSV_FOLDER = "csv_folder"


class ExitMode(str, Enum):
    TIME = "time"
    RSI80 = "rsi80"
    HYBRID = "hybrid"


class BacktestRequest(BaseModel):
    # Strategy selection
    strategy: Optional[str] = Field(None, description="Strategy name from registry")
    # Tickers configuration
    tickers: Optional[str] = Field(None, description="Comma-separated list of tickers (e.g., 'NVDA,TSLA,AMD')")
    universe_csv: Optional[str] = Field(None, description="Path to universe CSV file")
    
    # Data configuration
    data_source: DataSource = Field(DataSource.YAHOO, description="Data source to use")
    csv_dir: Optional[str] = Field(None, description="Directory for CSV files (if using csv_folder source)")
    start_date: str = Field("2015-01-01", description="Start date for backtest (YYYY-MM-DD)")
    end_date: Optional[str] = Field(None, description="End date for backtest (YYYY-MM-DD), None for latest")
    
    # Grouping
    group_field: str = Field("Sector", description="Field to group results by")
    
    # Strategy parameters
    rsi_period: int = Field(2, ge=1, le=50, description="RSI calculation period")
    rsi_oversold: float = Field(10.0, ge=0.0, le=50.0, description="RSI oversold threshold")
    rsi_exit: float = Field(80.0, ge=50.0, le=100.0, description="RSI exit threshold")
    vol_mult: float = Field(1.8, ge=1.0, le=10.0, description="Volume spike multiplier")
    atr_period: int = Field(14, ge=1, le=50, description="ATR calculation period")
    atr_proxy_window: int = Field(5, ge=1, le=20, description="ATR stability window")
    atr_stability_band: float = Field(0.05, ge=0.0, le=1.0, description="ATR stability band")
    
    # Exit configuration
    exit_mode: ExitMode = Field(ExitMode.HYBRID, description="Exit mode")
    hold_days: int = Field(2, ge=1, le=100, description="Maximum hold days for time-based exit")
    tp_atr: float = Field(1.5, ge=0.0, le=10.0, description="Take profit ATR multiplier")
    sl_atr: float = Field(1.0, ge=0.0, le=10.0, description="Stop loss ATR multiplier")
    
    # Trading costs
    fees_bps: float = Field(1.0, ge=0.0, le=100.0, description="Trading fees in basis points")
    slip_bps: float = Field(5.0, ge=0.0, le=100.0, description="Slippage in basis points")
    
    # Filters
    min_price: float = Field(2.0, ge=0.1, le=1000.0, description="Minimum stock price filter")
    min_dollar_vol_mn: float = Field(5.0, ge=0.1, le=1000.0, description="Minimum daily dollar volume (millions)")
    
    # Cache and retry settings
    cache_dir: Optional[str] = Field("./cache", description="Cache directory for downloaded data")
    yf_retries: int = Field(8, ge=1, le=20, description="Yahoo Finance retry attempts")
    yf_pause: float = Field(1.5, ge=0.1, le=10.0, description="Pause between Yahoo Finance requests")
    yf_backoff: float = Field(2.0, ge=1.0, le=5.0, description="Backoff multiplier for retries")

    @validator('tickers', 'universe_csv')
    def validate_ticker_source(cls, v, values):
        """Ensure either tickers or universe_csv is provided, but not both"""
        if 'tickers' in values and 'universe_csv' in values:
            if values['tickers'] is not None and values['universe_csv'] is not None:
                raise ValueError("Provide either tickers or universe_csv, not both")
            if values['tickers'] is None and values['universe_csv'] is None:
                raise ValueError("Must provide either tickers or universe_csv")
        return v

    def merged_params(self) -> Dict[str, Any]:
        """Return dict of engine kwargs from request, possibly starting from a named strategy."""
        from ..core.strategies import StrategyRegistry

        # Collect current request params
        req_params = {
            "rsi_period": self.rsi_period,
            "rsi_oversold": self.rsi_oversold,
            "rsi_exit": self.rsi_exit,
            "vol_mult": self.vol_mult,
            "atr_period": self.atr_period,
            "atr_proxy_window": self.atr_proxy_window,
            "atr_stability_band": self.atr_stability_band,
            "exit_mode": self.exit_mode.value if isinstance(self.exit_mode, Enum) else self.exit_mode,
            "hold_days": self.hold_days,
            "tp_atr": self.tp_atr,
            "sl_atr": self.sl_atr,
            "fees_bps": self.fees_bps,
            "slip_bps": self.slip_bps,
            "min_price": self.min_price,
            "min_dollar_vol_mn": self.min_dollar_vol_mn,
        }

        if self.strategy:
            strat = StrategyRegistry.get(self.strategy)
            if strat and strat.apply:
                # Use strategy defaults, then override with request-provided values
                return strat.apply(req_params)
        return req_params


class BacktestResponse(BaseModel):
    job_id: str
    status: str
    message: str


class BacktestStatus(BaseModel):
    job_id: str
    status: str
    progress: int = Field(ge=0, le=100)
    created_at: str
    updated_at: str
    error: Optional[str] = None


class TradeResult(BaseModel):
    entry_date: str
    exit_date: str
    entry_px: float
    exit_px: float
    hold_days: int
    ret_pct: float
    reason: str


class TickerSummary(BaseModel):
    Ticker: str
    trades: int
    win_rate_percent: float = Field(alias="win_rate_%")
    avg_ret_percent: float = Field(alias="avg_ret_%")
    median_ret_percent: float = Field(alias="median_ret_%")
    avg_win_percent: Optional[float] = Field(alias="avg_win_%")
    avg_loss_percent: Optional[float] = Field(alias="avg_loss_%")
    profit_factor: Optional[float]
    expectancy_percent: float = Field(alias="expectancy_%")


class GroupResult(BaseModel):
    group_name: str
    tickers: int
    trades: int
    win_rate_percent: float = Field(alias="win_rate_%")
    avg_ret_percent: float = Field(alias="avg_ret_%")
    expectancy_percent: float = Field(alias="expectancy_%")
    profit_factor: Optional[float]


class EquityResult(BaseModel):
    date: str
    equity_percent: float = Field(alias="equity_%")


class BacktestResult(BaseModel):
    per_ticker_results: List[Dict[str, Any]]
    group_results: List[Dict[str, Any]]
    summary: Dict[str, Any]
