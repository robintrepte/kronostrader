from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root .env (…/kronostrader/.env), then app-local override. In Docker the
# app lives at /app/app/config.py, so the repo-root parent may not exist.
_PARENTS = Path(__file__).resolve().parents
_ROOT_ENV = _PARENTS[3] / ".env" if len(_PARENTS) > 3 else None
_LOCAL_ENV = _PARENTS[1] / ".env"
_ENV_FILES = tuple(
    str(p) for p in (_ROOT_ENV, _LOCAL_ENV) if p is not None and p.is_file()
) or (".env",)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""
    alpaca_paper: bool = True
    alpaca_live: bool = False

    trade_symbols: str = (
        "SPY,QQQ,IWM,SMH,XLF,"
        "NVDA,TSLA,AAPL,MSFT,AMZN,META,GOOGL,AMD,AVGO,NFLX,"
        "PLTR,COIN,MU,"
        "BTC/USD,ETH/USD,SOL/USD,"
        "JPM,BAC,ORCL"
    )
    trade_interval_seconds: int = 60
    bar_timeframe: str = "1Hour"
    lookback_bars: int = 400
    pred_len: int = 48
    dry_run: bool = True
    strategy: str = "strict_forecast"
    # Calibrated for Kronos on 1Hour bars, ~48h horizon
    signal_threshold_pct: float = 0.6
    sample_count: int = 4
    min_confidence: float = 0.35
    max_band_width_pct: float = 3.0
    max_forecast_drawdown_pct: float = 1.0
    min_hit_rate: float = 0.48
    max_mape: float = 0.03
    require_metrics_tradeable: bool = True
    take_profit_fraction: float = 0.6
    top_k_entries: int = 3
    regime_max_vol_pct: float = 5.0
    regime_min_trend_pct: float = 0.05

    max_position_size: float = 2000.0
    max_portfolio_exposure: float = 25000.0
    stop_loss_pct: float = 2.0

    database_url: str = "postgresql+asyncpg://kronos:kronos@127.0.0.1:5433/kronos"
    redis_url: str = "redis://127.0.0.1:6379/0"
    inference_url: str = "http://localhost:8000"

    trader_api_host: str = "0.0.0.0"
    trader_api_port: int = 8001
    redis_channel: str = "kronos.events"
    log_level: str = "INFO"

    mock_market_data: bool = False
    # iex = free/paper friendly; sip requires paid market data subscription
    alpaca_data_feed: str = "iex"
    # Free plans often cannot query the newest minutes; 15–20 is a safe buffer
    alpaca_data_delay_minutes: int = 20
    # Set false on Windows networks that intercept TLS without a trusted corporate CA
    ssl_verify: bool = True

    @property
    def symbols(self) -> list[str]:
        from app.assets import normalize_symbol

        return [
            normalize_symbol(s)
            for s in self.trade_symbols.split(",")
            if s.strip()
        ]

    @property
    def live_trading_enabled(self) -> bool:
        """Live trading only when explicitly requested AND paper is disabled."""
        return self.alpaca_live is True and self.alpaca_paper is False

    @property
    def use_paper(self) -> bool:
        return not self.live_trading_enabled


@lru_cache
def get_settings() -> Settings:
    return Settings()
