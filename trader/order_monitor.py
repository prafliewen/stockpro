from datetime import datetime
from utils.logger import log
from config import (
    ORDER_MONITOR_ENABLED, ORDER_PRICE_DEVIATION_THRESHOLD,
    ORDER_MAX_AGE, ORDER_MAX_RESUBMIT, TRADE_MODE,
)
from data.eastmoney import eastmoney
from trader.broker_manager import broker_manager
from trader.broker import OrderType


class OrderMonitor:
    def __init__(self):
        self.enabled = ORDER_MONITOR_ENABLED
        self.deviation_threshold = ORDER_PRICE_DEVIATION_THRESHOLD
        self.max_age = ORDER_MAX_AGE
        self.max_resubmit = ORDER_MAX_RESUBMIT
        # 实盘模式下禁用强制成交功能
        self.disable_force_fill_in_real_mode = True

    def scan_orders(self):
        if not self.enabled:
            return {"status": "disabled"}

        if not broker_manager.is_connected:
            return {"status": "not_connected"}

        active_orders = broker_manager.get_submitted_orders()
        if not active_orders:
            return {"status": "no_active_orders", "actions": []}

        codes = list({o.code for o in active_orders})
        quotes = eastmoney.get_realtime_quote(codes)

        actions = []
        for order in active_orders:
            action = self._evaluate_order(order, quotes)
            if action:
                actions.append(action)

        return {
            "status": "completed",
            "scanned": len(active_orders),
            "actions": actions,
        }

    def _evaluate_order(self, order, quotes):
        quote = quotes.get(order.code, {})
        current_price = quote.get("price")
        if not current_price:
            log.debug(f"无法获取 {order.code} 实时价格，跳过订单 {order.order_id}")
            return None

        price_deviation = (current_price - order.price) / order.price

        age_seconds = self._order_age(order)
        if age_seconds > self.max_age:
            log.warning(f"订单过期撤单: {order.order_id} 已挂{age_seconds:.0f}s")
            broker_manager.cancel_order(order.order_id, reason=f"超时({age_seconds:.0f}s > {self.max_age}s)")
            return {
                "action": "cancel",
                "order_id": order.order_id,
                "code": order.code,
                "name": order.name,
                "type": order.order_type.value,
                "order_price": order.price,
                "current_price": current_price,
                "reason": f"订单超时 ({age_seconds:.0f}s)",
            }

        if order.resubmit_count >= self.max_resubmit:
            log.warning(f"订单 {order.order_id} 已达最大重下次数")

            price_diff_abs = abs(price_deviation)
            if price_diff_abs <= self.deviation_threshold * 2:
                # 实盘模式下禁止强制成交，避免虚假成交记录
                if self.disable_force_fill_in_real_mode and broker_manager.mode == "real":
                    log.warning(f"实盘模式禁用强制成交：订单 {order.order_id} 将保持挂单状态")
                    return {
                        "action": "keep",
                        "order_id": order.order_id,
                        "code": order.code,
                        "name": order.name,
                        "type": order.order_type.value,
                        "order_price": order.price,
                        "current_price": current_price,
                        "reason": "重下次数耗尽，实盘模式不强制成交",
                    }
                else:
                    broker_manager.fill_order(order.order_id, fill_price=current_price)
                    return {
                        "action": "force_fill",
                        "order_id": order.order_id,
                        "code": order.code,
                        "name": order.name,
                        "type": order.order_type.value,
                        "order_price": order.price,
                        "current_price": current_price,
                        "reason": f"重下次数耗尽，强制成交 @ {current_price:.2f}",
                    }
            else:
                broker_manager.cancel_order(order.order_id, reason="超过最大重下次数")
                return {
                    "action": "cancel",
                    "order_id": order.order_id,
                    "code": order.code,
                    "name": order.name,
                    "type": order.order_type.value,
                    "order_price": order.price,
                    "current_price": current_price,
                    "reason": "超过最大重下次数，放弃",
                }

        if order.order_type == OrderType.BUY:
            return self._evaluate_buy_order(order, current_price, price_deviation)
        else:
            return self._evaluate_sell_order(order, current_price, price_deviation)

    def _evaluate_buy_order(self, order, current_price, price_deviation):
        if price_deviation <= -self.deviation_threshold:
            new_price = current_price
            reason = f"现价({current_price:.2f})低于挂单价({order.price:.2f}) "
            reason += f"偏差{abs(price_deviation):.2%} > 阈值{self.deviation_threshold:.2%}"
            log.info(f"买入撤单重下: {order.name}({order.code}) {reason}")

            new_order = broker_manager.resubmit_order(order.order_id, new_price, reason)
            if new_order:
                return {
                    "action": "resubmit",
                    "order_id": order.order_id,
                    "new_order_id": new_order.order_id,
                    "code": order.code,
                    "name": order.name,
                    "type": "buy",
                    "old_price": order.price,
                    "new_price": new_price,
                    "current_price": current_price,
                    "reason": f"价格下跌，重买 @ {new_price:.2f}（节省{order.price - new_price:.2f}）",
                }
            return None

        if abs(price_deviation) <= self.deviation_threshold * 0.5:
            # 实盘模式下禁止自动确认成交，应由券商 API 返回真实成交状态
            if self.disable_force_fill_in_real_mode and broker_manager.mode == "real":
                log.debug(f"实盘模式不自动确认成交：订单 {order.order_id} 等待券商确认")
                return None
            else:
                broker_manager.fill_order(order.order_id, fill_price=current_price)
                return {
                    "action": "fill",
                    "order_id": order.order_id,
                    "code": order.code,
                    "name": order.name,
                    "type": "buy",
                    "order_price": order.price,
                    "fill_price": current_price,
                    "reason": f"价格稳定（偏差{abs(price_deviation):.2%}），确认成交",
                }

        if price_deviation > self.deviation_threshold:
            broker_manager.cancel_order(order.order_id, reason=f"价格上涨{price_deviation:.2%}，放弃买入")
            return {
                "action": "cancel",
                "order_id": order.order_id,
                "code": order.code,
                "name": order.name,
                "type": "buy",
                "order_price": order.price,
                "current_price": current_price,
                "reason": f"价格上涨{price_deviation:.2%}，取消买入",
            }

        return None

    def _evaluate_sell_order(self, order, current_price, price_deviation):
        if price_deviation >= self.deviation_threshold:
            new_price = current_price
            reason = f"现价({current_price:.2f})高于挂单价({order.price:.2f}) "
            reason += f"偏差{abs(price_deviation):.2%} > 阈值{self.deviation_threshold:.2%}"
            log.info(f"卖出撤单重下: {order.name}({order.code}) {reason}")

            new_order = broker_manager.resubmit_order(order.order_id, new_price, reason)
            if new_order:
                return {
                    "action": "resubmit",
                    "order_id": order.order_id,
                    "new_order_id": new_order.order_id,
                    "code": order.code,
                    "name": order.name,
                    "type": "sell",
                    "old_price": order.price,
                    "new_price": new_price,
                    "current_price": current_price,
                    "reason": f"价格上涨，重卖 @ {new_price:.2f}（增收{new_price - order.price:.2f}）",
                }
            return None

        if abs(price_deviation) <= self.deviation_threshold * 0.5:
            # 实盘模式下禁止自动确认成交，应由券商 API 返回真实成交状态
            if self.disable_force_fill_in_real_mode and broker_manager.mode == "real":
                log.debug(f"实盘模式不自动确认成交：订单 {order.order_id} 等待券商确认")
                return None
            else:
                broker_manager.fill_order(order.order_id, fill_price=current_price)
                return {
                    "action": "fill",
                    "order_id": order.order_id,
                    "code": order.code,
                    "name": order.name,
                    "type": "sell",
                    "order_price": order.price,
                    "fill_price": current_price,
                    "reason": f"价格稳定（偏差{abs(price_deviation):.2%}），确认成交",
                }

        if price_deviation < -self.deviation_threshold:
            broker_manager.cancel_order(order.order_id, reason=f"价格下跌{abs(price_deviation):.2%}，放弃卖出")
            return {
                "action": "cancel",
                "order_id": order.order_id,
                "code": order.code,
                "name": order.name,
                "type": "sell",
                "order_price": order.price,
                "current_price": current_price,
                "reason": f"价格下跌{abs(price_deviation):.2%}，取消卖出",
            }

        return None

    def _order_age(self, order):
        try:
            created = datetime.fromisoformat(order.created_at)
            return (datetime.now() - created).total_seconds()
        except Exception:
            return 0


order_monitor = OrderMonitor()
