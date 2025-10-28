"""
Streamlit Frontend for Bounce Strategy Backtesting
"""
import streamlit as st
import pandas as pd
import numpy as np
import requests
import json
import time
import plotly.graph_objects as go
import plotly.express as px
from typing import Optional, Dict, List, Any
from datetime import datetime, timedelta
import io

# Page config
st.set_page_config(
    page_title="Bounce Strategy Backtester", 
    page_icon="📈", 
    layout="wide"
)

# Constants
API_BASE_URL = "http://localhost:8000"  # Update this for production


class BacktestAPI:
    """API client for backtesting service"""
    
    def __init__(self, base_url: str = API_BASE_URL):
        self.base_url = base_url
    
    def health_check(self) -> bool:
        """Check if API is healthy"""
        try:
            response = requests.get(f"{self.base_url}/api/v1/health", timeout=5)
            return response.status_code == 200
        except:
            return False
    
    def list_strategies(self) -> Optional[Dict[str, Any]]:
        try:
            r = requests.get(f"{self.base_url}/api/v1/strategies", timeout=10)
            if r.status_code == 200:
                return r.json()
            return None
        except Exception:
            return None
    
    def start_backtest(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Start a new backtest job"""
        try:
            response = requests.post(
                f"{self.base_url}/api/v1/backtest",
                json=params,
                timeout=30
            )
            if response.status_code == 200:
                return response.json()
            else:
                st.error(f"API Error: {response.status_code} - {response.text}")
                return None
        except Exception as e:
            st.error(f"Connection error: {str(e)}")
            return None
    
    def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get job status"""
        try:
            response = requests.get(f"{self.base_url}/api/v1/backtest/{job_id}/status")
            if response.status_code == 200:
                return response.json()
            return None
        except:
            return None
    
    def get_job_result(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get job result"""
        try:
            response = requests.get(f"{self.base_url}/api/v1/backtest/{job_id}/result")
            if response.status_code == 200:
                return response.json()
            return None
        except:
            return None
    
    def download_csv(self, job_id: str, result_type: str) -> Optional[bytes]:
        """Download results as CSV"""
        try:
            response = requests.get(f"{self.base_url}/api/v1/backtest/{job_id}/download/{result_type}")
            if response.status_code == 200:
                return response.content
            return None
        except:
            return None
    
    def get_ticker_chart(self, ticker: str, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Get chart data with signals for a ticker"""
        try:
            response = requests.post(
                f"{self.base_url}/api/v1/chart/{ticker}",
                json=params,
                timeout=30
            )
            if response.status_code == 200:
                return response.json()
            else:
                st.error(f"Chart API Error: {response.status_code} - {response.text}")
                return None
        except Exception as e:
            st.error(f"Chart connection error: {str(e)}")
            return None


def render_sidebar() -> Dict[str, Any]:
    """Render sidebar with parameters"""
    st.sidebar.title("📊 Backtest Parameters")
    
    params = {}

    # Strategy selection
    st.sidebar.header("🧠 Strategy")
    api = BacktestAPI()
    strat_resp = api.list_strategies()
    strategies = strat_resp.get("strategies", []) if strat_resp else []
    name_to_default = {s["name"]: s for s in strategies}
    strat_names = [s["name"] for s in strategies] if strategies else ["bounce_rsi2"]
    chosen = st.sidebar.selectbox("Select Strategy", strat_names, index=0)
    params["strategy"] = chosen
    default_params = name_to_default.get(chosen, {}).get("params", {})
    
    # Data Configuration
    st.sidebar.header("🔍 Data Configuration")
    data_source = st.sidebar.selectbox(
        "Data Source", 
        ["yahoo", "stooq", "hybrid", "csv_folder"],
        index=0
    )
    params["data_source"] = data_source
    
    # Tickers input
    tickers_input = st.sidebar.text_input(
        "Tickers (comma-separated)", 
        value="NVDA,TSLA,AMD",
        help="Enter ticker symbols separated by commas"
    )
    params["tickers"] = tickers_input
    
    # Date range
    col1, col2 = st.sidebar.columns(2)
    with col1:
        start_date = st.date_input(
            "Start Date",
            value=datetime(2024, 1, 1),
            min_value=datetime(2015, 1, 1),
            max_value=datetime.now()
        )
    with col2:
        end_date = st.date_input(
            "End Date",
            value=datetime.now(),
            min_value=datetime(2015, 1, 1),
            max_value=datetime.now()
        )
    
    params["start_date"] = start_date.strftime("%Y-%m-%d")
    params["end_date"] = end_date.strftime("%Y-%m-%d") if end_date else None
    
    # Strategy Parameters
    st.sidebar.header("⚙️ Strategy Parameters")
    
    # RSI parameters
    with st.sidebar.expander("RSI Configuration", expanded=True):
        params["rsi_period"] = st.slider("RSI Period", 1, 50, int(default_params.get("rsi_period", 2)))
        params["rsi_oversold"] = st.slider("RSI Oversold Threshold", 0.0, 50.0, float(default_params.get("rsi_oversold", 10.0)))
        params["rsi_exit"] = st.slider("RSI Exit Threshold", 50.0, 100.0, float(default_params.get("rsi_exit", 80.0)))
    
    # Volume parameters
    with st.sidebar.expander("Volume Configuration"):
        params["vol_mult"] = st.slider("Volume Spike Multiplier", 1.0, 10.0, float(default_params.get("vol_mult", 1.8)), 0.1)
    
    # Volatility parameters
    with st.sidebar.expander("Volatility Configuration"):
        params["atr_period"] = st.slider("ATR Period", 1, 50, int(default_params.get("atr_period", 14)))
        params["atr_proxy_window"] = st.slider("ATR Stability Window", 1, 20, int(default_params.get("atr_proxy_window", 5)))
        params["atr_stability_band"] = st.slider("ATR Stability Band", 0.0, 1.0, float(default_params.get("atr_stability_band", 0.05)), 0.01)
    
    # Exit parameters
    with st.sidebar.expander("Exit Configuration"):
        exit_mode_options = ["hybrid", "time", "rsi80"]
        default_exit = default_params.get("exit_mode", "hybrid")
        default_idx = exit_mode_options.index(default_exit) if default_exit in exit_mode_options else 0
        params["exit_mode"] = st.selectbox("Exit Mode", exit_mode_options, index=default_idx)
        params["hold_days"] = st.slider("Max Hold Days", 1, 100, int(default_params.get("hold_days", 2)))
        params["tp_atr"] = st.slider("Take Profit ATR Multiplier", 0.0, 10.0, float(default_params.get("tp_atr", 1.5)), 0.1)
        params["sl_atr"] = st.slider("Stop Loss ATR Multiplier", 0.0, 10.0, float(default_params.get("sl_atr", 1.0)), 0.1)
    
    # Trading costs
    with st.sidebar.expander("Trading Costs"):
        params["fees_bps"] = st.slider("Fees (bps)", 0.0, 100.0, float(default_params.get("fees_bps", 1.0)), 0.1)
        params["slip_bps"] = st.slider("Slippage (bps)", 0.0, 100.0, float(default_params.get("slip_bps", 5.0)), 0.1)
    
    # Filters
    with st.sidebar.expander("Filters"):
        params["min_price"] = st.slider("Min Stock Price", 0.1, 1000.0, float(default_params.get("min_price", 2.0)), 0.1)
        params["min_dollar_vol_mn"] = st.slider("Min Daily Volume (M$)", 0.1, 1000.0, float(default_params.get("min_dollar_vol_mn", 5.0)), 0.1)
    
    # Grouping
    params["group_field"] = st.sidebar.selectbox("Group Results By", ["Sector", "Industry", "Theme"], index=0)
    
    return params


def render_ticker_chart(ticker: str, params: Dict[str, Any]):
    """Render interactive chart for a specific ticker with trade signals"""
    api = BacktestAPI()
    chart_data = api.get_ticker_chart(ticker, params)
    
    if not chart_data:
        st.error(f"Failed to load chart data for {ticker}")
        return
    
    data = chart_data["data"]
    signals = chart_data["signals"]
    summary = chart_data["summary"]
    
    if not data:
        st.warning(f"No data available for {ticker}")
        return
    
    # Convert to DataFrame for easier handling
    df = pd.DataFrame(data)
    df['date'] = pd.to_datetime(df['date'])
    
    # Create candlestick chart
    fig = go.Figure()
    
    # Add candlestick
    fig.add_trace(go.Candlestick(
        x=df['date'],
        open=df['open'],
        high=df['high'],
        low=df['low'],
        close=df['close'],
        name='Price',
        increasing_line_color='green',
        decreasing_line_color='red'
    ))
    
    # Add trade signals
    if signals:
        entry_dates = []
        exit_dates = []
        entry_prices = []
        exit_prices = []
        
        for signal in signals:
            entry_date = pd.to_datetime(signal['entry_date'])
            exit_date = pd.to_datetime(signal['exit_date'])
            entry_price = signal['entry_price']
            exit_price = signal['exit_price']
            return_pct = signal['return_pct']
            
            entry_dates.append(entry_date)
            exit_dates.append(exit_date)
            entry_prices.append(entry_price)
            exit_prices.append(exit_price)
            
            # Color based on profit/loss
            color = 'green' if return_pct > 0 else 'red'
            
            # Add entry signal
            fig.add_trace(go.Scatter(
                x=[entry_date],
                y=[entry_price],
                mode='markers',
                marker=dict(
                    color=color,
                    size=12,
                    symbol='triangle-up',
                    line=dict(width=2, color='white')
                ),
                name=f'Buy ({return_pct:.1f}%)',
                hovertemplate=f'<b>Entry</b><br>Date: %{{x}}<br>Price: $%{{y:.2f}}<br>Return: {return_pct:.1f}%<extra></extra>'
            ))
            
            # Add exit signal
            fig.add_trace(go.Scatter(
                x=[exit_date],
                y=[exit_price],
                mode='markers',
                marker=dict(
                    color=color,
                    size=12,
                    symbol='triangle-down',
                    line=dict(width=2, color='white')
                ),
                name=f'Sell ({signal["reason"]})',
                hovertemplate=f'<b>Exit</b><br>Date: %{{x}}<br>Price: $%{{y:.2f}}<br>Reason: {signal["reason"]}<extra></extra>'
            ))
    
    # Update layout
    fig.update_layout(
        title=f'{ticker} Stock Price with Trading Signals',
        xaxis_title='Date',
        yaxis_title='Price ($)',
        height=600,
        showlegend=False,
        hovermode='x unified'
    )
    
    # Remove range slider for cleaner look
    fig.update_layout(xaxis_rangeslider_visible=False)
    
    st.plotly_chart(fig, use_container_width=True)
    
    # Show trade summary
    if signals:
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Trades", summary.get("trades", 0))
        with col2:
            st.metric("Win Rate", f"{summary.get('win_rate_%', 0):.1f}%")
        with col3:
            st.metric("Avg Return", f"{summary.get('avg_ret_%', 0):.1f}%")
        with col4:
            pf = summary.get('profit_factor', 0)
            st.metric("Profit Factor", f"{pf:.2f}" if pf and not pd.isna(pf) else "N/A")


def render_results(result: Dict[str, Any], job_id: str, params: Dict[str, Any]):
    """Render backtest results"""
    
    # Summary metrics
    st.header("📋 Summary")
    summary = result.get("summary", {})
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Tickers", summary.get("total_tickers", 0))
    with col2:
        st.metric("Successful Backtests", summary.get("successful_backtests", 0))
    with col3:
        st.metric("Total Trades", summary.get("total_trades", 0))
    with col4:
        avg_win_rate = summary.get("avg_win_rate", 0)
        st.metric("Avg Win Rate", f"{avg_win_rate:.1f}%")
    
    # Interactive ticker chart section
    st.header("📊 Individual Ticker Analysis")
    per_ticker_data = result.get("per_ticker_results", [])
    
    if per_ticker_data:
        # Get list of tickers for selection
        tickers = [row.get('Ticker') for row in per_ticker_data if row.get('Ticker')]
        
        if tickers:
            selected_ticker = st.selectbox(
                "Select ticker to view chart with signals:",
                tickers,
                key="ticker_chart_select"
            )
            
            if selected_ticker:
                render_ticker_chart(selected_ticker, params)
    
    # Per-ticker results
    st.header("🎯 Per-Ticker Results")
    per_ticker_data = result.get("per_ticker_results", [])
    
    if per_ticker_data:
        df = pd.DataFrame(per_ticker_data)
        
        # Format percentage columns
        pct_cols = [col for col in df.columns if '%' in col]
        for col in pct_cols:
            if col in df.columns:
                df[col] = df[col].round(2)
        
        # Display key columns
        display_cols = ['Ticker', 'trades', 'win_rate_%', 'avg_ret_%', 'profit_factor']
        display_cols = [col for col in display_cols if col in df.columns]
        
        st.dataframe(df[display_cols], use_container_width=True)
        
        # Performance chart
        if len(df) > 1:
            st.header("📊 Performance Visualization")
            
            # Win rate vs Average return scatter plot
            fig_scatter = px.scatter(
                df, 
                x='win_rate_%', 
                y='avg_ret_%',
                size='trades',
                hover_name='Ticker',
                title="Win Rate vs Average Return",
                labels={'win_rate_%': 'Win Rate (%)', 'avg_ret_%': 'Avg Return (%)'}
            )
            fig_scatter.update_layout(height=500)
            st.plotly_chart(fig_scatter, use_container_width=True)
            
            # Top performers
            st.subheader("🏆 Top Performers by Return")
            top_performers = df.nlargest(10, 'avg_ret_%')[['Ticker', 'avg_ret_%', 'win_rate_%', 'trades']]
            fig_bar = px.bar(
                top_performers, 
                x='Ticker', 
                y='avg_ret_%',
                title="Top 10 Performers by Average Return"
            )
            fig_bar.update_layout(height=400)
            st.plotly_chart(fig_bar, use_container_width=True)
    
    # Group results
    st.header("🏢 Group Results")
    group_data = result.get("group_results", [])
    
    if group_data:
        group_df = pd.DataFrame(group_data)
        
        # Format percentage columns
        pct_cols = [col for col in group_df.columns if '%' in col]
        for col in pct_cols:
            if col in group_df.columns:
                group_df[col] = group_df[col].round(2)
        
        st.dataframe(group_df, use_container_width=True)
        
        # Group performance chart
        if len(group_df) > 1:
            group_col = group_df.columns[0]  # First column should be the group field
            fig_group = px.bar(
                group_df, 
                x=group_col, 
                y='avg_ret_%',
                title=f"Average Return by {group_col}"
            )
            fig_group.update_layout(height=400)
            st.plotly_chart(fig_group, use_container_width=True)
    
    # Download buttons
    st.header("💾 Download Results")
    col1, col2 = st.columns(2)
    
    api = BacktestAPI()
    
    with col1:
        if st.button("📄 Download Per-Ticker CSV"):
            csv_data = api.download_csv(job_id, "trades")
            if csv_data:
                st.download_button(
                    label="Download",
                    data=csv_data,
                    file_name=f"backtest_results_{job_id}_trades.csv",
                    mime="text/csv"
                )
    
    with col2:
        if st.button("🏢 Download Group CSV"):
            csv_data = api.download_csv(job_id, "groups")
            if csv_data:
                st.download_button(
                    label="Download",
                    data=csv_data,
                    file_name=f"backtest_results_{job_id}_groups.csv",
                    mime="text/csv"
                )


def main():
    """Main Streamlit app"""
    
    # Header
    st.title("📈 Bounce Strategy Backtester")
    st.markdown("---")
    
    # API health check
    api = BacktestAPI()
    
    if not api.health_check():
        st.error("🚨 Backend API is not accessible. Please ensure the FastAPI server is running on http://localhost:8000")
        st.stop()
    
    st.success("✅ Connected to backend API")
    
    # Sidebar parameters
    params = render_sidebar()
    # Show chosen strategy information
    api = BacktestAPI()
    strats = api.list_strategies() or {}
    for s in (strats.get("strategies") or []):
        if s.get("name") == params.get("strategy"):
            st.caption(f"Strategy: {s.get('label')} — {s.get('description')}")
            break
    
    # Main content
    col1, col2 = st.columns([3, 1])
    
    with col2:
        if st.button("🚀 Start Backtest", type="primary", use_container_width=True):
            # Validate inputs
            if not params.get("tickers", "").strip():
                st.error("Please enter at least one ticker symbol")
                return
            
            with st.spinner("Starting backtest..."):
                response = api.start_backtest(params)
                
                if response:
                    job_id = response.get("job_id")
                    st.session_state["current_job_id"] = job_id
                    st.session_state["current_params"] = params  # Store params for chart rendering
                    st.success(f"✅ Backtest started! Job ID: {job_id}")
                else:
                    st.error("❌ Failed to start backtest")
    
    with col1:
        # Job monitoring
        if "current_job_id" in st.session_state:
            job_id = st.session_state["current_job_id"]
            stored_params = st.session_state.get("current_params", params)
            
            # Create placeholders for dynamic updates
            status_placeholder = st.empty()
            progress_placeholder = st.empty()
            result_placeholder = st.empty()
            
            # Monitor job progress
            max_polls = 300  # 5 minutes max
            poll_count = 0
            
            while poll_count < max_polls:
                job_status = api.get_job_status(job_id)
                
                if job_status:
                    status = job_status.get("status")
                    progress = job_status.get("progress", 0)
                    
                    # Update status
                    if status == "queued":
                        status_placeholder.info("⏳ Job queued...")
                    elif status == "running":
                        status_placeholder.info("🔄 Backtest running...")
                        progress_placeholder.progress(progress)
                    elif status == "completed":
                        status_placeholder.success("✅ Backtest completed!")
                        progress_placeholder.progress(100)
                        
                        # Get and display results
                        result = api.get_job_result(job_id)
                        if result:
                            with result_placeholder.container():
                                render_results(result, job_id, stored_params)
                        break
                    elif status == "failed":
                        error_msg = job_status.get("error", "Unknown error")
                        status_placeholder.error(f"❌ Backtest failed: {error_msg}")
                        break
                
                time.sleep(2)  # Poll every 2 seconds
                poll_count += 1
            
            if poll_count >= max_polls:
                status_placeholder.warning("⚠️ Backtest is taking longer than expected. Please check later.")


if __name__ == "__main__":
    main()
