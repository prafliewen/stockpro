import sys
from loguru import logger
from config import LOG_LEVEL, LOG_FILE

# 敏感信息关键词列表，用于日志脱敏
SENSITIVE_KEYWORDS = [
    "password", "passwd", "pwd", "secret", "token", "credential",
    "account", "账号", "密码", "口令", "密钥", "private_key"
]

# 持仓和交易敏感信息关键词
POSITION_SENSITIVE_KEYWORDS = [
    "position", "持仓", "cost_price", "成本价", "profit_loss", "盈亏",
    "total_assets", "总资产", "available_cash", "可用资金", "market_value", "市值"
]


def _mask_account_id(account_id):
    """对账号进行脱敏处理"""
    if not account_id:
        return "***"
    if len(account_id) <= 4:
        return "***"
    return f"{account_id[:2]}***{account_id[-2:]}"


def _mask_sensitive_info(record):
    """对日志记录中的敏感信息进行脱敏处理"""
    message = record["message"]
    
    # 检查是否包含敏感关键词
    contains_sensitive = any(
        keyword.lower() in message.lower() 
        for keyword in SENSITIVE_KEYWORDS + POSITION_SENSITIVE_KEYWORDS
    )
    
    if contains_sensitive:
        # 对账号信息进行脱敏
        import re
        # 匹配账号模式（数字序列）
        account_pattern = r'\b(\d{8,})\b'
        message = re.sub(account_pattern, lambda m: _mask_account_id(m.group(1)), message)
        
        # 对金额信息进行部分脱敏（可选）
        # 这里可以根据需要添加更复杂的脱敏逻辑
    
    return True


logger.remove()

logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    level=LOG_LEVEL,
    colorize=True,
)

logger.add(
    LOG_FILE,
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
    level=LOG_LEVEL,
    rotation="10 MB",
    retention="7 days",
    encoding="utf-8",
)

log = logger