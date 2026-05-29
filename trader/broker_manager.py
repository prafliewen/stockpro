import threading
from utils.logger import log
from config import TRADE_MODE
from trader.broker import BaseBroker, SimulatedBroker, EastMoneyBroker


class BrokerManager:
    def __init__(self):
        self._broker: BaseBroker = None
        self._mode = TRADE_MODE
        self._lock = threading.Lock()
        self._init_broker()

    def _init_broker(self):
        if self._mode == "simulated":
            self._broker = SimulatedBroker()
        elif self._mode == "real":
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

        if new_mode == "real" and not EastMoneyBroker().account_id:
            log.error("未配置东方财富账号，无法切换到实盘模式")
            return False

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
        return self._broker.buy(code, name, price, quantity, reason) if self._broker else None

    def sell(self, code, name, price, quantity, reason=""):
        return self._broker.sell(code, name, price, quantity, reason) if self._broker else None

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
        }


broker_manager = BrokerManager()
