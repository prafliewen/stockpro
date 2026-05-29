from utils.logger import log
from config import (
    WATCHLIST, TRADE_ENABLED, MAX_POSITION_PER_STOCK,
    MAX_TOTAL_POSITION, STOP_LOSS_PCT, TAKE_PROFIT_PCT,
)
from data.eastmoney import eastmoney
from core.signal_engine import signal_engine
from trader.broker_manager import broker_manager
from trader.broker import OrderType


class AutoTrader:
    def __init__(self):
        self.trade_enabled = TRADE_ENABLED
        self.max_per_stock = MAX_POSITION_PER_STOCK
        self.max_total = MAX_TOTAL_POSITION

    def scan_and_trade(self):
        if not self.trade_enabled:
            log.info("自动交易已禁用 (TRADE_ENABLED=false)")
            return {"status": "disabled", "trades": []}

        if not broker_manager.is_connected:
            broker_manager.connect()
        if not broker_manager.is_connected:
            return {"status": "not_connected", "trades": []}

        log.info("=" * 50)
        log.info(f"开始自动交易扫描 [{broker_manager.broker_name}]")
        log.info("=" * 50)

        positions = broker_manager.get_positions()
        position_codes = {p.code for p in positions}
        broker_manager.update_position_prices(eastmoney.get_realtime_quote(list(position_codes)))

        trades = []

        for pos in positions:
            trade = self._evaluate_position(pos)
            if trade:
                trades.append(trade)

        available_codes = [c for c in WATCHLIST if c not in position_codes]
        for code in available_codes:
            trade = self._evaluate_buy_candidate(code)
            if trade:
                trades.append(trade)

        summary = self._summarize_trades(trades)
        log.info(f"自动交易扫描完成: {summary}")

        return {
            "status": "completed",
            "trades": trades,
            "summary": summary,
        }

    def _evaluate_position(self, pos):
        try:
            df = eastmoney.get_kline(pos.code, count=120)
            if df.empty:
                return None

            quote = eastmoney.get_realtime_quote(pos.code)
            current_price = quote.get(pos.code, {}).get("price", pos.current_price)
            if not current_price:
                return None

            advice = signal_engine.generate_trading_advice(
                pos.code, pos.name, df, current_price, pos.cost_price
            )

            profit_pct = (current_price - pos.cost_price) / pos.cost_price

            if profit_pct <= STOP_LOSS_PCT:
                log.warning(f"触发止损: {pos.name}({pos.code}) 亏损{profit_pct:.1%}")
                return self._execute_sell(pos, pos.quantity, current_price, "止损")

            if profit_pct >= TAKE_PROFIT_PCT:
                log.info(f"触发止盈: {pos.name}({pos.code}) 盈利{profit_pct:.1%}")
                return self._execute_sell(pos, pos.quantity, current_price, "止盈")

            sell_strength = sum(s["strength"] for s in advice.get("sell_signals", []))
            if sell_strength >= 1.0:
                sell_qty = pos.quantity // 2 if pos.quantity > 100 else pos.quantity
                log.warning(f"卖出信号强烈: {pos.name}({pos.code}) 强度={sell_strength:.1f}")
                return self._execute_sell(pos, sell_qty, current_price, "卖出信号")

        except Exception as e:
            log.error(f"持仓评估异常 {pos.code}: {e}")
        return None

    def _evaluate_buy_candidate(self, code):
        try:
            df = eastmoney.get_kline(code, count=120)
            if df.empty:
                return None

            quote = eastmoney.get_realtime_quote(code)
            stock_info = quote.get(code, {})
            name = stock_info.get("name", code)
            current_price = stock_info.get("price", 0)
            if not current_price:
                return None

            advice = signal_engine.generate_trading_advice(code, name, df, current_price)

            buy_strength = sum(s["strength"] for s in advice.get("buy_signals", []))
            if buy_strength < 1.2:
                return None

            account = broker_manager.get_account_info()
            if not account or account.available_cash < 1000:
                return None

            budget = min(self.max_per_stock, account.available_cash * 0.2)
            quantity = int(budget / current_price) // 100 * 100

            if quantity < 100:
                return None

            signals_desc = ", ".join(
                [s["signal"] for s in advice.get("buy_signals", [])]
            )

            order = broker_manager.buy(code, name, current_price, quantity, signals_desc)
            if order:
                log.info(f"自动买入: {name}({code}) {quantity}股 @ {current_price:.2f}")
                return {
                    "action": "buy",
                    "code": code,
                    "name": name,
                    "price": current_price,
                    "quantity": quantity,
                    "reason": signals_desc,
                    "order": order,
                }
        except Exception as e:
            log.error(f"买入候选评估异常 {code}: {e}")
        return None

    def _execute_sell(self, pos, quantity, price, reason):
        order = broker_manager.sell(pos.code, pos.name, price, quantity, reason)
        if order:
            return {
                "action": "sell",
                "code": pos.code,
                "name": pos.name,
                "price": price,
                "quantity": quantity,
                "reason": reason,
                "order": order,
            }
        return None

    def _summarize_trades(self, trades):
        buys = [t for t in trades if t.get("action") == "buy"]
        sells = [t for t in trades if t.get("action") == "sell"]

        parts = []
        if buys:
            buy_names = [f"{t['name']}({t['code']})" for t in buys]
            parts.append(f"买入: {', '.join(buy_names)}")
        if sells:
            sell_names = [f"{t['name']}({t['code']})" for t in sells]
            parts.append(f"卖出: {', '.join(sell_names)}")
        if not trades:
            parts.append("无交易信号")

        return " | ".join(parts)

    def manual_check(self, code):
        log.info(f"手动检查: {code}")
        try:
            df = eastmoney.get_kline(code, count=120)
            quote = eastmoney.get_realtime_quote(code)
            stock_info = quote.get(code, {})
            name = stock_info.get("name", code)
            current_price = stock_info.get("price", 0)

            if current_price and not df.empty:
                pos = broker_manager.get_position(code)
                cost = pos.cost_price if pos else None
                return signal_engine.generate_trading_advice(
                    code, name, df, current_price, cost
                )
        except Exception as e:
            log.error(f"手动检查异常 {code}: {e}")
        return None

    def get_status(self):
        account = broker_manager.get_account_info()
        positions = broker_manager.get_positions()
        broker_status = broker_manager.get_status()

        return {
            "trade_enabled": self.trade_enabled,
            "trade_mode": broker_status["mode"],
            "broker_name": broker_status["broker_name"],
            "connected": broker_status["connected"],
            "account": {
                "total_assets": account.total_assets if account else 0,
                "available_cash": account.available_cash if account else 0,
                "market_value": account.market_value if account else 0,
                "total_profit_loss_pct": account.total_profit_loss_pct if account else 0,
            } if account else None,
            "positions_count": len(positions),
            "positions": [
                {
                    "code": p.code,
                    "name": p.name,
                    "quantity": p.quantity,
                    "cost_price": p.cost_price,
                    "current_price": p.current_price,
                    "profit_loss_pct": p.profit_loss_pct,
                }
                for p in positions
            ],
        }


auto_trader = AutoTrader()
