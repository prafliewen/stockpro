import os
from datetime import datetime, time as dt_time
from utils.logger import log
from config import SCHEDULE, WATCHLIST, ORDER_MONITOR_ENABLED, ORDER_MONITOR_INTERVAL
from data.eastmoney import eastmoney
from core.signal_engine import signal_engine
from analysis.news_analyzer import news_analyzer
from analysis.risk_detector import risk_detector
from analysis.review import daily_review
from trader.auto_trader import auto_trader
from trader.broker_manager import broker_manager
from trader.order_monitor import order_monitor


# 中国股市节假日配置（需要每年更新）
# 格式："YYYY-MM-DD": "holiday" 或 "YYYY-MM-DD": "workday"
# holiday: 法定节假日休市
# workday: 调休工作日（周末但开市）
CHINA_STOCK_HOLIDAYS = {
    # 2024年节假日安排
    "2024-01-01": "holiday",  # 元旦
    "2024-02-10": "holiday",  # 春节
    "2024-02-11": "holiday",
    "2024-02-12": "holiday",
    "2024-02-13": "holiday",
    "2024-02-14": "holiday",
    "2024-02-15": "holiday",
    "2024-02-16": "holiday",
    "2024-02-17": "holiday",
    "2024-04-04": "holiday",  # 清明节
    "2024-04-05": "holiday",
    "2024-04-06": "holiday",
    "2024-05-01": "holiday",  # 劳动节
    "2024-05-02": "holiday",
    "2024-05-03": "holiday",
    "2024-05-04": "holiday",
    "2024-05-05": "holiday",
    "2024-06-10": "holiday",  # 端午节
    "2024-09-17": "holiday",  # 中秋节
    "2024-10-01": "holiday",  # 国庆节
    "2024-10-02": "holiday",
    "2024-10-03": "holiday",
    "2024-10-04": "holiday",
    "2024-10-05": "holiday",
    "2024-10-06": "holiday",
    "2024-10-07": "holiday",
    # 调休工作日（周末开市）
    "2024-02-04": "workday",  # 周日开市
    "2024-02-18": "workday",  # 周日开市
    "2024-04-07": "workday",  # 周日开市
    "2024-04-28": "workday",  # 周日开市
    "2024-09-29": "workday",  # 周日开市
    "2024-10-12": "workday",  # 周六开市
}


def is_trading_day(date=None):
    """
    判断指定日期是否为 A 股交易日
    
    Args:
        date: datetime 对象，默认为今天
        
    Returns:
        bool: True 为交易日，False 为非交易日
    """
    if date is None:
        date = datetime.now()
    
    date_str = date.strftime("%Y-%m-%d")
    weekday = date.weekday()
    
    # 检查是否在节假日配置中
    if date_str in CHINA_STOCK_HOLIDAYS:
        holiday_type = CHINA_STOCK_HOLIDAYS[date_str]
        if holiday_type == "workday":
            # 调休工作日，虽然是周末但要开市
            return True
        elif holiday_type == "holiday":
            # 法定节假日，虽然是工作日但要休市
            return False
    
    # 周末非交易日（除非是调休工作日）
    if weekday >= 5:
        return False
    
    return True


class Scheduler:
    def __init__(self):
        self.running = False
        self.threads = []
        self._last_news_scan = None
        self._last_intraday_scan = None
        self._last_order_monitor = None
        self._open_check_done_today = False
        self._review_done_today = False

    def start(self):
        log.info("=" * 60)
        log.info("  StockPro AI 自动化炒股系统启动")
        log.info("=" * 60)

        today_str = datetime.now().strftime("%Y-%m-%d")
        self._open_check_done_today = False
        self._review_done_today = False

        self.running = True

        self._start_thread(self._intraday_loop, "盘中扫描")
        self._start_thread(self._news_scan_loop, "新闻扫描")
        self._start_thread(self._schedule_loop, "定时任务")
        self._start_thread(self._order_monitor_loop, "订单监控")

        self._print_status()

    def stop(self):
        self.running = False
        log.info("系统正在停止...")

    def _start_thread(self, target, name):
        t = threading.Thread(target=target, name=name, daemon=True)
        t.start()
        self.threads.append(t)
        log.info(f"线程已启动: {name}")

    def _is_trading_time(self):
        """判断当前是否为 A 股交易时间（考虑节假日）"""
        now = datetime.now()
        
        # 首先检查是否为交易日（考虑节假日和调休）
        if not is_trading_day(now):
            return False
        
        current_time = now.time()
        
        morning_start = dt_time(9, 15)
        morning_end = dt_time(11, 30)
        afternoon_start = dt_time(13, 0)
        afternoon_end = dt_time(15, 0)
        
        if morning_start <= current_time <= morning_end:
            return True
        if afternoon_start <= current_time <= afternoon_end:
            return True
        
        return False

    def _intraday_loop(self):
        log.info("盘中扫描循环已启动")
        while self.running:
            try:
                if self._is_trading_time():
                    now = datetime.now()
                    if (self._last_intraday_scan is None or
                            (now - self._last_intraday_scan).total_seconds() >=
                            SCHEDULE["intraday_scan"] * 60):
                        self._last_intraday_scan = now
                        self._run_intraday_scan()
            except Exception as e:
                log.error(f"盘中扫描异常: {e}")
            time.sleep(10)

    def _news_scan_loop(self):
        log.info("新闻扫描循环已启动")
        while self.running:
            try:
                now = datetime.now()
                if (self._last_news_scan is None or
                        (now - self._last_news_scan).total_seconds() >=
                        SCHEDULE["news_scan_interval"] * 60):
                    self._last_news_scan = now
                    self._run_news_scan()
            except Exception as e:
                log.error(f"新闻扫描异常: {e}")
            time.sleep(30)

    def _schedule_loop(self):
        log.info("定时任务循环已启动")
        while self.running:
            try:
                now = datetime.now()
                current_time = now.strftime("%H:%M")
                today = now.strftime("%Y-%m-%d")

                if now.hour == 0 and now.minute < 2:
                    self._open_check_done_today = False
                    self._review_done_today = False

                open_check_time = SCHEDULE["market_open_check"]
                if not self._open_check_done_today and current_time >= open_check_time:
                    self._open_check_done_today = True
                    self._run_market_open_check()

                review_time = SCHEDULE["market_close_review"]
                if not self._review_done_today and current_time >= review_time:
                    self._review_done_today = True
                    self._run_daily_review()

            except Exception as e:
                log.error(f"定时任务异常: {e}")
            time.sleep(30)

    def _order_monitor_loop(self):
        if not ORDER_MONITOR_ENABLED:
            log.info("订单监控未启用，跳过")
            return
        log.info(f"订单监控循环已启动 (间隔{ORDER_MONITOR_INTERVAL}s)")
        while self.running:
            try:
                if self._is_trading_time() and broker_manager.is_connected:
                    now = datetime.now()
                    if (self._last_order_monitor is None or
                            (now - self._last_order_monitor).total_seconds() >= ORDER_MONITOR_INTERVAL):
                        self._last_order_monitor = now
                        self._run_order_monitor()
            except Exception as e:
                log.error(f"订单监控异常: {e}")
            time.sleep(1)

    def _run_order_monitor(self):
        try:
            result = order_monitor.scan_orders()
            actions = result.get("actions", [])
            if actions:
                for a in actions:
                    log.info(f"订单动作: [{a['action']}] {a.get('name','')}({a.get('code','')}) - {a.get('reason','')}")
            elif result.get("scanned", 0) > 0:
                log.debug(f"订单监控: 扫描{result['scanned']}笔挂单，无操作")
        except Exception as e:
            log.error(f"订单监控执行异常: {e}")

    def _run_intraday_scan(self):
        log.info("--- 盘中扫描开始 ---")
        try:
            result = auto_trader.scan_and_trade()
            log.info(f"盘中扫描结果: {result.get('summary', 'N/A')}")

            if broker_manager.is_connected:
                positions = broker_manager.get_positions()
                if positions:
                    risk_results = risk_detector.scan_portfolio_risks([
                        {"code": p.code, "name": p.name, "cost_price": p.cost_price}
                        for p in positions
                    ])
                    for r in risk_results:
                        if r["risk_level"] in ("高风险", "中等风险"):
                            log.warning(f"风险警报: {r['name']}({r['code']}) -> {r['risk_level']}")
        except Exception as e:
            log.error(f"盘中扫描执行异常: {e}")

    def _run_news_scan(self):
        log.info("--- 新闻舆情扫描 ---")
        try:
            result = news_analyzer.fetch_and_analyze_news(limit=15)
            sentiment = result.get("market_sentiment", {})
            log.info(f"市场情绪: {sentiment.get('label', 'N/A')} (评分:{sentiment.get('score', 'N/A')})")

            if sentiment.get("score", 50) <= 35:
                log.warning("⚠️ 市场情绪偏悲观，注意风险控制")
        except Exception as e:
            log.error(f"新闻扫描执行异常: {e}")

    def _run_market_open_check(self):
        log.info("--- 开盘前检查 ---")
        try:
            for code in WATCHLIST[:5]:
                quote = eastmoney.get_realtime_quote(code)
                info = quote.get(code, {})
                if info.get("price"):
                    pre_close = info.get("pre_close", 0)
                    current = info.get("price", 0)
                    if pre_close > 0:
                        gap = (current - pre_close) / pre_close
                        if abs(gap) > 0.03:
                            log.info(f"开盘异动: {info.get('name', code)}({code}) 跳空{gap:.1%}")
        except Exception as e:
            log.error(f"开盘检查异常: {e}")

    def _run_daily_review(self):
        log.info("--- 每日复盘开始 ---")
        try:
            daily_review.run_review()
        except Exception as e:
            log.error(f"每日复盘异常: {e}")

    def _print_status(self):
        log.info("系统状态: 运行中")
        log.info(f"自选股数量: {len(WATCHLIST)}")
        log.info(f"交易模式: {broker_manager.broker_name} ({broker_manager.mode})")
        log.info(f"自动交易: {'启用' if auto_trader.trade_enabled else '禁用'}")
        log.info(f"扫描间隔: 盘中{SCHEDULE['intraday_scan']}分钟 新闻{SCHEDULE['news_scan_interval']}分钟")
        log.info("按 Ctrl+C 停止系统")

    def run_once(self, mode="full"):
        log.info(f"执行单次任务: {mode}")
        if mode == "scan":
            result = auto_trader.scan_and_trade()
            log.info(f"扫描结果: {result.get('summary', 'N/A')}")
        elif mode == "news":
            news_analyzer.fetch_and_analyze_news(limit=20)
        elif mode == "review":
            daily_review.run_review()
        elif mode == "risk":
            if broker_manager.is_connected:
                positions = broker_manager.get_positions()
                if positions:
                    risk_detector.scan_portfolio_risks([
                        {"code": p.code, "name": p.name, "cost_price": p.cost_price}
                        for p in positions
                    ])
        elif mode == "order":
            self._run_order_monitor()
        else:
            self._run_intraday_scan()
            self._run_news_scan()
            self._run_order_monitor()
            log.info("单次全量检查完成")


scheduler = Scheduler()