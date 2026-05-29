import random
from abc import ABC, abstractmethod
from enum import Enum
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from utils.logger import log
from config import EASTMONEY_ACCOUNT, EASTMONEY_PASSWORD, ORDER_MAX_RESUBMIT, SIM_INITIAL_CASH, SIM_SLIPPAGE


class OrderType(Enum):
    BUY = "buy"
    SELL = "sell"


class OrderStatus(Enum):
    PENDING = "pending"
    SUBMITTED = "submitted"
    FILLED = "filled"
    PARTIAL = "partial"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


@dataclass
class Order:
    order_id: str
    code: str
    name: str
    order_type: OrderType
    price: float
    quantity: int
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: int = 0
    filled_price: float = 0.0
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    reason: str = ""
    commission: float = 0.0
    stamp_tax: float = 0.0
    resubmit_count: int = 0


@dataclass
class Position:
    code: str
    name: str
    quantity: int
    cost_price: float
    current_price: float = 0.0
    market_value: float = 0.0
    profit_loss: float = 0.0
    profit_loss_pct: float = 0.0


@dataclass
class Account:
    account_id: str
    total_assets: float = 0.0
    available_cash: float = 0.0
    frozen_cash: float = 0.0
    market_value: float = 0.0
    total_profit_loss: float = 0.0
    total_profit_loss_pct: float = 0.0
    positions: list = field(default_factory=list)


class BaseBroker(ABC):
    def __init__(self, broker_name="base"):
        self.broker_name = broker_name
        self._connected = False
        self._orders = []
        self._order_counter = 0
        self._positions = {}
        self._available_cash = 0.0
        self._frozen_cash = 0.0
        self._account = None

    @abstractmethod
    def connect(self) -> bool:
        pass

    def disconnect(self):
        self._connected = False
        log.info(f"已断开 {self.broker_name} 交易接口")

    @property
    def is_connected(self):
        return self._connected

    def get_account_info(self):
        if not self._connected:
            self.connect()
        if not self._account:
            return None

        self._account.positions = list(self._positions.values())
        self._account.market_value = sum(
            p.market_value for p in self._positions.values()
        )
        self._account.available_cash = self._available_cash
        self._account.frozen_cash = self._frozen_cash
        self._account.total_assets = (
            self._available_cash + self._frozen_cash + self._account.market_value
        )

        if self._account.total_assets > 0:
            total_cost = sum(
                p.cost_price * p.quantity for p in self._positions.values()
            )
            self._account.total_profit_loss = self._account.market_value - total_cost
            if total_cost > 0:
                self._account.total_profit_loss_pct = (
                    self._account.total_profit_loss / total_cost
                )

        return self._account

    def get_positions(self):
        if not self._connected:
            return []
        return list(self._positions.values())

    def get_position(self, code):
        return self._positions.get(code)

    def buy(self, code, name, price, quantity, reason=""):
        if not self._connected:
            log.error("未连接交易接口，无法下单")
            return None

        required_amount = price * quantity * 1.0003
        if required_amount > self._available_cash:
            log.error(f"可用资金不足: 需要{required_amount:.2f}，可用{self._available_cash:.2f}")
            return None

        self._order_counter += 1
        order_id = f"BUY_{datetime.now().strftime('%Y%m%d%H%M%S')}_{self._order_counter:04d}"

        commission = price * quantity * 0.0003
        order = Order(
            order_id=order_id,
            code=code,
            name=name,
            order_type=OrderType.BUY,
            price=price,
            quantity=quantity,
            status=OrderStatus.SUBMITTED,
            reason=reason,
            commission=commission,
            stamp_tax=0,
        )

        self._available_cash -= required_amount
        self._frozen_cash += required_amount
        self._orders.append(order)
        log.info(f"[{self.broker_name}] 买入委托已提交: {name}({code}) {quantity}股 @ {price:.2f} (订单:{order_id})")
        return order

    def sell(self, code, name, price, quantity, reason=""):
        if not self._connected:
            log.error("未连接交易接口，无法下单")
            return None

        pos = self._positions.get(code)
        if not pos:
            log.error(f"未持有该股票: {code}")
            return None
        if quantity > pos.quantity:
            log.error(f"持仓不足: 需要{quantity}股，持有{pos.quantity}股")
            return None

        self._order_counter += 1
        order_id = f"SELL_{datetime.now().strftime('%Y%m%d%H%M%S')}_{self._order_counter:04d}"

        amount = price * quantity
        commission = amount * 0.0003
        stamp_tax = amount * 0.001

        order = Order(
            order_id=order_id,
            code=code,
            name=name,
            order_type=OrderType.SELL,
            price=price,
            quantity=quantity,
            status=OrderStatus.SUBMITTED,
            reason=reason,
            commission=commission,
            stamp_tax=stamp_tax,
        )

        pos.quantity -= quantity
        self._orders.append(order)
        log.info(f"[{self.broker_name}] 卖出委托已提交: {name}({code}) {quantity}股 @ {price:.2f} (订单:{order_id})")
        return order

    def fill_order(self, order_id, fill_price=None):
        order = self._find_order(order_id)
        if not order:
            log.error(f"订单不存在: {order_id}")
            return False
        if order.status != OrderStatus.SUBMITTED:
            log.error(f"订单状态不允许成交: {order.status}")
            return False

        actual_price = fill_price if fill_price else order.price

        if order.order_type == OrderType.BUY:
            self._frozen_cash -= (order.price * order.quantity * 1.0003)
            actual_cost = actual_price * order.quantity + order.commission
            self._available_cash += max(0, order.price - actual_price) * order.quantity

            if order.code in self._positions:
                pos = self._positions[order.code]
                total_cost = pos.cost_price * pos.quantity + actual_price * order.quantity
                pos.quantity += order.quantity
                pos.cost_price = total_cost / pos.quantity
            else:
                self._positions[order.code] = Position(
                    code=order.code,
                    name=order.name,
                    quantity=order.quantity,
                    cost_price=actual_price,
                    current_price=actual_price,
                    market_value=actual_price * order.quantity,
                    profit_loss=0.0,
                    profit_loss_pct=0.0,
                )

            order.filled_quantity = order.quantity
            order.filled_price = actual_price
            order.status = OrderStatus.FILLED
            order.updated_at = datetime.now().isoformat()
            log.info(f"[{self.broker_name}] 买入成交: {order.name}({order.code}) {order.quantity}股 @ {actual_price:.2f}")

        elif order.order_type == OrderType.SELL:
            proceeds = actual_price * order.quantity - order.commission - order.stamp_tax
            self._available_cash += proceeds

            pos = self._positions.get(order.code)
            if pos and pos.quantity <= 0:
                del self._positions[order.code]

            order.filled_quantity = order.quantity
            order.filled_price = actual_price
            order.status = OrderStatus.FILLED
            order.updated_at = datetime.now().isoformat()
            log.info(f"[{self.broker_name}] 卖出成交: {order.name}({order.code}) {order.quantity}股 @ {actual_price:.2f}")

        return True

    def cancel_order(self, order_id, reason=""):
        order = self._find_order(order_id)
        if not order:
            log.error(f"订单不存在: {order_id}")
            return False
        if order.status not in (OrderStatus.SUBMITTED, OrderStatus.PENDING):
            log.error(f"订单状态不允许撤单: {order.status}")
            return False

        if order.order_type == OrderType.BUY:
            refund = order.price * order.quantity * 1.0003
            self._available_cash += refund
            if self._frozen_cash >= refund:
                self._frozen_cash -= refund

        elif order.order_type == OrderType.SELL:
            if order.code in self._positions:
                self._positions[order.code].quantity += order.quantity
            else:
                self._positions[order.code] = Position(
                    code=order.code,
                    name=order.name,
                    quantity=order.quantity,
                    cost_price=0,
                )

        order.status = OrderStatus.CANCELLED
        order.updated_at = datetime.now().isoformat()
        log.info(f"[{self.broker_name}] 订单已撤销: {order.name}({order.code}) {order.order_type.value} "
                 f"{order.quantity}股 @ {order.price:.2f}"
                 f"{' 原因:' + reason if reason else ''}")
        return True

    def resubmit_order(self, order_id, new_price, reason=""):
        old_order = self._find_order(order_id)
        if not old_order:
            log.error(f"原订单不存在: {order_id}")
            return None
        if old_order.resubmit_count >= ORDER_MAX_RESUBMIT:
            log.warning(f"订单 {order_id} 已达最大重下次数({ORDER_MAX_RESUBMIT})，放弃")
            return None

        self.cancel_order(order_id, reason=f"撤单重下: {reason}")

        old_order.resubmit_count += 1
        if old_order.order_type == OrderType.BUY:
            new_order = self.buy(
                old_order.code, old_order.name, new_price,
                old_order.quantity, f"重下(#{old_order.resubmit_count}): {reason}"
            )
        else:
            new_order = self.sell(
                old_order.code, old_order.name, new_price,
                old_order.quantity, f"重下(#{old_order.resubmit_count}): {reason}"
            )

        if new_order:
            new_order.resubmit_count = old_order.resubmit_count

        return new_order

    def update_position_prices(self, quotes):
        for code, pos in self._positions.items():
            q = quotes.get(code, {})
            current_price = q.get("price", pos.current_price)
            if current_price:
                pos.current_price = current_price
                pos.market_value = pos.quantity * current_price
                pos.profit_loss = (current_price - pos.cost_price) * pos.quantity
                if pos.cost_price > 0:
                    pos.profit_loss_pct = (current_price - pos.cost_price) / pos.cost_price

    def get_order_history(self, limit=50):
        return self._orders[-limit:]

    def get_pending_orders(self):
        return [o for o in self._orders if o.status == OrderStatus.PENDING]

    def get_submitted_orders(self):
        return [o for o in self._orders if o.status == OrderStatus.SUBMITTED]

    def get_active_orders(self):
        return [o for o in self._orders
                if o.status in (OrderStatus.PENDING, OrderStatus.SUBMITTED)]

    def _find_order(self, order_id):
        for o in self._orders:
            if o.order_id == order_id:
                return o
        return None

    def _reset_state(self):
        self._orders = []
        self._order_counter = 0
        self._positions = {}
        self._available_cash = 0.0
        self._frozen_cash = 0.0
        self._account = None
        self._connected = False


class SimulatedBroker(BaseBroker):
    def __init__(self):
        super().__init__(broker_name="模拟账户")
        self._initial_cash = SIM_INITIAL_CASH
        self._slippage = SIM_SLIPPAGE

    def connect(self):
        log.info(f"正在连接模拟交易接口 (初始资金: {self._initial_cash:,.0f})")
        self._reset_state()
        self._connected = True
        self._account = Account(
            account_id="SIMULATED",
            total_assets=self._initial_cash,
            available_cash=self._initial_cash,
            frozen_cash=0.0,
            market_value=0.0,
        )
        self._available_cash = self._initial_cash
        log.info("模拟交易接口连接成功")
        return True

    def buy(self, code, name, price, quantity, reason=""):
        order = super().buy(code, name, price, quantity, reason)
        if order:
            slippage = random.uniform(-self._slippage, self._slippage)
            fill_price = round(price * (1 + slippage), 2)
            self.fill_order(order.order_id, fill_price=fill_price)
        return order

    def sell(self, code, name, price, quantity, reason=""):
        order = super().sell(code, name, price, quantity, reason)
        if order:
            slippage = random.uniform(-self._slippage, self._slippage)
            fill_price = round(price * (1 + slippage), 2)
            self.fill_order(order.order_id, fill_price=fill_price)
        return order


class EastMoneyBroker(BaseBroker):
    def __init__(self):
        super().__init__(broker_name="东方财富")
        self.account_id = EASTMONEY_ACCOUNT
        
        # 安全警告：实盘 broker 不应使用硬编码初始资金
        # 实际资金应从券商 API 获取
        if not self.account_id:
            log.warning("未配置东方财富账号，实盘交易不可用")

    def connect(self):
        if not self.account_id:
            log.warning("未配置东方财富账号，实盘交易不可用")
            return False

        # 注意：此处仅为示例，实际应通过券商 API 获取真实账户信息
        # 硬编码初始资金存在严重安全风险！
        log.info(f"正在连接东方财富交易接口：{self._mask_account_id()}")
        self._reset_state()
        self._connected = True
        
        # TODO: 应从券商 API 获取真实资产数据
        # 当前使用环境变量配置的模拟初始资金
        from config import SIM_INITIAL_CASH
        initial_cash = SIM_INITIAL_CASH
        
        self._account = Account(
            account_id=self.account_id,
            total_assets=initial_cash,  # 使用配置值而非硬编码
            available_cash=initial_cash,  # 使用配置值而非硬编码
            frozen_cash=0.0,
            market_value=0.0,
        )
        self._available_cash = self._account.available_cash
        log.info("东方财富交易接口连接成功（模拟资金模式）")
        return True
    
    def _mask_account_id(self):
        """对账号进行脱敏处理，避免日志泄露完整账号"""
        if not self.account_id:
            return "***"
        if len(self.account_id) <= 4:
            return "***"
        return f"{self.account_id[:2]}***{self.account_id[-2:]}"
