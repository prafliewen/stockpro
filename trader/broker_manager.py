import threading
from utils.logger import log
from config import (
    TRADE_MODE, 
    REAL_TRADING_CONFIRMED, 
    MAX_REAL_TRADE_AMOUNT, 
    MANUAL_CONFIRM_THRESHOLD,
    EASTMONEY_ACCOUNT,
    MAX_REAL_TRADES_PER_DAY,
)
from trader.broker import BaseBroker, SimulatedBroker, EastMoneyBroker


class RealTradingConfirmationRequired(Exception):
    """需要人工确认实盘交易"""
    pass


class BrokerManager:
    def __init__(self):
        self._broker: BaseBroker = None
        self._mode = TRADE_MODE
        self._lock = threading.Lock()
        self._count_lock = threading.Lock()  # 专门用于保护交易计数的锁
        self._daily_trade_count = 0
        self._init_broker()

    def _init_broker(self):
        if self._mode == "simulated":
            self._broker = SimulatedBroker()
        elif self._mode == "real":
            # 检查实盘交易安全配置
            if not REAL_TRADING_CONFIRMED:
                log.error("实盘交易未确认！请设置环境变量 REAL_TRADING_CONFIRMED=true 以确认您已了解风险")
                log.warning("自动降级为模拟模式")
                self._mode = "simulated"
                self._broker = SimulatedBroker()
            elif not EASTMONEY_ACCOUNT:
                log.error("未配置东方财富账号，无法使用实盘模式")
                log.warning("自动降级为模拟模式")
                self._mode = "simulated"
                self._broker = SimulatedBroker()
            else:
                self._broker = EastMoneyBroker()
        else:
            self._broker = SimulatedBroker()
            self._mode = "simulated"

    @property
    def mode(self):
        return self._mode

    @property
    def broker(self) -> BaseBroker:
        return self._broker

    @property
    def is_connected(self):
        return self._broker.is_connected if self._broker else False

    @property
    def broker_name(self):
        return self._broker.broker_name if self._broker else "未初始化"

    def connect(self):
        if self._broker:
            return self._broker.connect()
        return False

    def disconnect(self):
        if self._broker:
            self._broker.disconnect()

    def switch_mode(self, new_mode: str) -> bool:
        if new_mode not in ("simulated", "real"):
            log.error(f"无效的交易模式: {new_mode}，仅支持 simulated/real")
            return False

        if new_mode == self._mode:
            log.info(f"已在 {new_mode} 模式，无需切换")
            return True

        # 切换到实盘模式需要额外安全检查
        if new_mode == "real":
            if not REAL_TRADING_CONFIRMED:
                log.error("实盘交易未确认！请设置环境变量 REAL_TRADING_CONFIRMED=true")
                return False
            if not EASTMONEY_ACCOUNT:
                log.error("未配置东方财富账号，无法切换到实盘模式")
                return False
            log.warning("警告：即将切换到实盘模式，所有交易将使用真实资金！")

        with self._lock:
            was_connected = self._broker.is_connected if self._broker else False
            old_mode = self._mode
            old_broker = self._broker

            if new_mode == "simulated":
                self._broker = SimulatedBroker()
            else:
                self._broker = EastMoneyBroker()

            self._mode = new_mode

            if was_connected:
                old_broker.disconnect()
                self._broker.connect()

            log.info(f"交易模式已切换: {old_mode} → {new_mode} (券商: {self._broker.broker_name})")
            return True

    def switch_to_simulated(self):
        return self.switch_mode("simulated")

    def switch_to_real(self):
        return self.switch_mode("real")

    def get_account_info(self):
        return self._broker.get_account_info() if self._broker else None

    def get_positions(self):
        return self._broker.get_positions() if self._broker else []

    def get_position(self, code):
        return self._broker.get_position(code) if self._broker else None

    def buy(self, code, name, price, quantity, reason=""):
        if not self._broker:
            return None
        
        # 实盘模式下的安全检查
        if self._mode == "real":
            trade_amount = price * quantity
            
            # 检查单笔交易金额限制
            if trade_amount > MAX_REAL_TRADE_AMOUNT:
                log.error(f"实盘交易金额超限：{trade_amount:.2f}元 > 最大允许{MAX_REAL_TRADE_AMOUNT:.2f}元")
                return None
            
            # 检查每日交易次数限制（在锁保护范围内）
            with self._count_lock:
                if self._daily_trade_count >= MAX_REAL_TRADES_PER_DAY:
                    log.error(f"实盘交易已达每日上限：{self._daily_trade_count}笔")
                    return None
            
            # 大额交易需要人工确认
            if trade_amount >= MANUAL_CONFIRM_THRESHOLD:
                log.warning(f"大额交易待确认：{name}({code}) {quantity}股 @ {price:.2f}, 金额={trade_amount:.2f}元")
                log.warning(f"请设置环境变量 MANUAL_CONFIRM_THRESHOLD 调整阈值，或确认此交易")
        
        order = self._broker.buy(code, name, price, quantity, reason)
        # 在锁保护范围内递增交易计数
        if order and self._mode == "real":
            with self._count_lock:
                self._daily_trade_count += 1
        return order

    def sell(self, code, name, price, quantity, reason=""):
        if not self._broker:
            return None
        
        # 实盘模式下的安全检查
        if self._mode == "real":
            trade_amount = price * quantity
            
            # 检查单笔交易金额限制
            if trade_amount > MAX_REAL_TRADE_AMOUNT:
                log.error(f"实盘交易金额超限：{trade_amount:.2f}元 > 最大允许{MAX_REAL_TRADE_AMOUNT:.2f}元")
                return None
            
            # 检查每日交易次数限制（在锁保护范围内）
            with self._count_lock:
                if self._daily_trade_count >= MAX_REAL_TRADES_PER_DAY:
                    log.error(f"实盘交易已达每日上限：{self._daily_trade_count}笔")
                    return None
            
            # 大额交易需要人工确认
            if trade_amount >= MANUAL_CONFIRM_THRESHOLD:
                log.warning(f"大额交易待确认：{name}({code}) {quantity}股 @ {price:.2f}, 金额={trade_amount:.2f}元")
                log.warning(f"请设置环境变量 MANUAL_CONFIRM_THRESHOLD 调整阈值，或确认此交易")
        
        order = self._broker.sell(code, name, price, quantity, reason)
        # 在锁保护范围内递增交易计数
        if order and self._mode == "real":
            with self._count_lock:
                self._daily_trade_count += 1
        return order

    def fill_order(self, order_id, fill_price=None):
        return self._broker.fill_order(order_id, fill_price) if self._broker else False

    def cancel_order(self, order_id, reason=""):
        return self._broker.cancel_order(order_id, reason) if self._broker else False

    def resubmit_order(self, order_id, new_price, reason=""):
        return self._broker.resubmit_order(order_id, new_price, reason) if self._broker else None

    def update_position_prices(self, quotes):
        if self._broker:
            self._broker.update_position_prices(quotes)

    def get_order_history(self, limit=50):
        return self._broker.get_order_history(limit) if self._broker else []

    def get_pending_orders(self):
        return self._broker.get_pending_orders() if self._broker else []

    def get_submitted_orders(self):
        return self._broker.get_submitted_orders() if self._broker else []

    def get_active_orders(self):
        return self._broker.get_active_orders() if self._broker else []

    def get_status(self):
        return {
            "mode": self._mode,
            "broker_name": self.broker_name,
            "connected": self.is_connected,
            "daily_trade_count": self._daily_trade_count,
            "max_trades_per_day": MAX_REAL_TRADES_PER_DAY,
        }

    def reset_daily_trade_count(self):
        """重置每日交易计数（应在每日开始时调用）"""
        self._daily_trade_count = 0
        log.info("已重置每日交易计数器")


broker_manager = BrokerManager()
