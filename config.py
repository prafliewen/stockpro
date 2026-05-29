import os
from dotenv import load_dotenv

load_dotenv()


def _env_str(key, default=""):
    return os.environ.get(key, default)


def _env_int(key, default=0):
    return int(os.environ.get(key, default))


def _env_float(key, default=0.0):
    return float(os.environ.get(key, default))


def _env_bool(key, default=False):
    val = os.environ.get(key)
    if val is None:
        return default
    return val.lower() in ("true", "1", "yes", "on")


def _env_list(key, default=None):
    val = os.environ.get(key, "")
    if not val:
        return default or []
    return [v.strip() for v in val.split(",") if v.strip()]


EASTMONEY_ACCOUNT = _env_str("EASTMONEY_ACCOUNT")
EASTMONEY_PASSWORD = _env_str("EASTMONEY_PASSWORD")

MIN_REQUEST_INTERVAL = _env_float("MIN_REQUEST_INTERVAL", 0.3)
MAX_RETRIES = _env_int("MAX_RETRIES", 3)
RETRY_BACKOFF_FACTOR = _env_int("RETRY_BACKOFF_FACTOR", 2)
RETRY_MAX_DELAY = _env_int("RETRY_MAX_DELAY", 10)
REQUEST_TIMEOUT = _env_int("REQUEST_TIMEOUT", 15)

DATA_SOURCE_PRIORITY = _env_list("DATA_SOURCE_PRIORITY", ["eastmoney", "sina"])

WATCHLIST = _env_list(
    "WATCHLIST",
    ["000001", "000002", "000858", "600519", "300750",
     "601318", "000333", "600036", "002415", "300059"],
)

TRADE_ENABLED = _env_bool("TRADE_ENABLED", False)
TRADE_MODE = _env_str("TRADE_MODE", "simulated")
SIM_INITIAL_CASH = _env_float("SIM_INITIAL_CASH", 100000)
SIM_SLIPPAGE = _env_float("SIM_SLIPPAGE", 0.001)
MAX_POSITION_PER_STOCK = _env_float("MAX_POSITION_PER_STOCK", 10000)
MAX_TOTAL_POSITION = _env_float("MAX_TOTAL_POSITION", 100000)
STOP_LOSS_PCT = _env_float("STOP_LOSS_PCT", -0.05)
TAKE_PROFIT_PCT = _env_float("TAKE_PROFIT_PCT", 0.10)

TECHNICAL_INDICATORS = {
    "ma_short": _env_int("TECH_MA_SHORT", 5),
    "ma_mid": _env_int("TECH_MA_MID", 20),
    "ma_long": _env_int("TECH_MA_LONG", 60),
    "rsi_period": _env_int("TECH_RSI_PERIOD", 14),
    "macd_fast": _env_int("TECH_MACD_FAST", 12),
    "macd_slow": _env_int("TECH_MACD_SLOW", 26),
    "macd_signal": _env_int("TECH_MACD_SIGNAL", 9),
    "bollinger_period": _env_int("TECH_BOLLINGER_PERIOD", 20),
    "bollinger_std": _env_int("TECH_BOLLINGER_STD", 2),
}

SCHEDULE = {
    "market_open_check": _env_str("SCHEDULE_MARKET_OPEN_CHECK", "09:25"),
    "intraday_scan": _env_int("SCHEDULE_INTRADAY_SCAN", 5),
    "afternoon_scan_start": _env_str("SCHEDULE_AFTERNOON_SCAN_START", "13:00"),
    "market_close_review": _env_str("SCHEDULE_MARKET_CLOSE_REVIEW", "15:10"),
    "news_scan_interval": _env_int("SCHEDULE_NEWS_SCAN_INTERVAL", 10),
}

ORDER_MONITOR_ENABLED = _env_bool("ORDER_MONITOR_ENABLED", True)
ORDER_MONITOR_INTERVAL = _env_int("ORDER_MONITOR_INTERVAL", 3)
ORDER_PRICE_DEVIATION_THRESHOLD = _env_float("ORDER_PRICE_DEVIATION_THRESHOLD", 0.005)
ORDER_MAX_AGE = _env_int("ORDER_MAX_AGE", 120)
ORDER_MAX_RESUBMIT = _env_int("ORDER_MAX_RESUBMIT", 3)

LOG_LEVEL = _env_str("LOG_LEVEL", "INFO")
LOG_FILE = _env_str("LOG_FILE", "logs/stockpro.log")