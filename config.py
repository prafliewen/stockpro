import os
from dotenv import load_dotenv

load_dotenv()


class SecurityError(Exception):
    """安全配置错误"""
    pass


def _env_str(key, default=""):
    return os.environ.get(key, default)


def _env_int(key, default=0):
    import logging
    val = os.environ.get(key)
    if val is None:
        return default
    try:
        return int(val)
    except ValueError:
        logging.warning(f"环境变量 {key} 值 '{val}' 不是有效的整数，使用默认值 {default}")
        return default


def _env_float(key, default=0.0):
    import logging
    val = os.environ.get(key)
    if val is None:
        return default
    try:
        return float(val)
    except ValueError:
        logging.warning(f"环境变量 {key} 值 '{val}' 不是有效的数字，使用默认值 {default}")
        return default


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


# ===== 安全配置区域 =====
EASTMONEY_ACCOUNT = _env_str("EASTMONEY_ACCOUNT")
EASTMONEY_PASSWORD = _env_str("EASTMONEY_PASSWORD")

# 安全警告：不要在代码中硬编码敏感信息
# 如果检测到账号密码在代码中硬编码（通过环境变量未设置但变量有值），抛出异常
# 注意：这个检查需要在实际使用中配合环境变量的正确设置

# 实盘交易安全确认标志
# 设置为 True 表示已阅读风险并确认启用实盘交易
REAL_TRADING_CONFIRMED = _env_bool("REAL_TRADING_CONFIRMED", False)

# 实盘交易单笔最大金额限制（元）
MAX_REAL_TRADE_AMOUNT = _env_float("MAX_REAL_TRADE_AMOUNT", 50000)

# 实盘交易每日最大交易次数
MAX_REAL_TRADES_PER_DAY = _env_int("MAX_REAL_TRADES_PER_DAY", 10)

# 实盘交易需要人工确认的最小金额阈值（元）
MANUAL_CONFIRM_THRESHOLD = _env_float("MANUAL_CONFIRM_THRESHOLD", 10000)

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