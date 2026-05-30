import numpy as np
import pandas as pd
from config import TECHNICAL_INDICATORS, STOP_LOSS_PCT, TAKE_PROFIT_PCT


class SignalEngine:
    def __init__(self):
        self.ma_short = TECHNICAL_INDICATORS["ma_short"]
        self.ma_mid = TECHNICAL_INDICATORS["ma_mid"]
        self.ma_long = TECHNICAL_INDICATORS["ma_long"]
        self.rsi_period = TECHNICAL_INDICATORS["rsi_period"]
        self.macd_fast = TECHNICAL_INDICATORS["macd_fast"]
        self.macd_slow = TECHNICAL_INDICATORS["macd_slow"]
        self.macd_signal = TECHNICAL_INDICATORS["macd_signal"]
        self.bb_period = TECHNICAL_INDICATORS["bollinger_period"]
        self.bb_std = TECHNICAL_INDICATORS["bollinger_std"]

    def compute_all_indicators(self, df):
        if df.empty or len(df) < max(self.ma_long, self.rsi_period, self.macd_slow):
            return df
        df = df.copy()

        df["ma_short"] = df["close"].rolling(window=self.ma_short).mean()
        df["ma_mid"] = df["close"].rolling(window=self.ma_mid).mean()
        df["ma_long"] = df["close"].rolling(window=self.ma_long).mean()

        df["ema_fast"] = df["close"].ewm(span=self.macd_fast).mean()
        df["ema_slow"] = df["close"].ewm(span=self.macd_slow).mean()
        df["dif"] = df["ema_fast"] - df["ema_slow"]
        df["dea"] = df["dif"].ewm(span=self.macd_signal).mean()
        df["macd_hist"] = 2 * (df["dif"] - df["dea"])

        delta = df["close"].diff()
        gain = delta.where(delta > 0, 0.0)
        loss = (-delta).where(delta < 0, 0.0)
        avg_gain = gain.rolling(window=self.rsi_period).mean()
        avg_loss = loss.rolling(window=self.rsi_period).mean()
        for i in range(self.rsi_period, len(avg_gain)):
            avg_gain.iloc[i] = (avg_gain.iloc[i - 1] * (self.rsi_period - 1) + gain.iloc[i]) / self.rsi_period
            avg_loss.iloc[i] = (avg_loss.iloc[i - 1] * (self.rsi_period - 1) + loss.iloc[i]) / self.rsi_period
        # 避免除零错误：处理 avg_loss 为 0 或 avg_gain 为 0 的情况
        # 当 avg_loss 为 0 且 avg_gain > 0 时，RSI = 100（极度超买）
        # 当 avg_gain 为 0 且 avg_loss > 0 时，RSI = 0（极度超卖）
        # 当两者都为 0 时，RSI = 50（中性）
        rsi_values = np.zeros_like(avg_gain)
        mask_both_zero = (avg_loss == 0) & (avg_gain == 0)
        mask_loss_zero = (avg_loss == 0) & (avg_gain > 0)
        mask_gain_zero = (avg_loss > 0) & (avg_gain == 0)
        mask_normal = (avg_loss > 0) & (avg_gain > 0)
        
        rsi_values[mask_both_zero] = 50.0
        rsi_values[mask_loss_zero] = 100.0
        rsi_values[mask_gain_zero] = 0.0
        rs = avg_gain / avg_loss
        rsi_values[mask_normal] = 100 - (100 / (1 + rs[mask_normal]))
        
        df["rsi"] = rsi_values

        df["bb_mid"] = df["close"].rolling(window=self.bb_period).mean()
        bb_std = df["close"].rolling(window=self.bb_period).std()
        df["bb_upper"] = df["bb_mid"] + self.bb_std * bb_std
        df["bb_lower"] = df["bb_mid"] - self.bb_std * bb_std
        df["bb_width"] = df["bb_upper"] - df["bb_lower"]
        df["bb_position"] = (df["close"] - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"])

        df["volume_ma"] = df["volume"].rolling(window=5).mean()
        df["volume_ratio"] = df["volume"] / df["volume_ma"]

        df["atr"] = self._compute_atr(df, period=14)

        return df

    def _compute_atr(self, df, period=14):
        high, low, close = df["high"], df["low"], df["close"]
        tr = pd.concat([
            (high - low),
            (abs(high - close.shift(1))),
            (abs(low - close.shift(1))),
        ], axis=1).max(axis=1)
        return tr.rolling(window=period).mean()

    def detect_buy_signals(self, code, name, df, current_price):
        if df.empty or len(df) < self.ma_long:
            return []
        latest = df.iloc[-1]
        prev = df.iloc[-2] if len(df) > 1 else latest
        signals = []

        if (latest["ma_short"] > latest["ma_mid"] and
                prev["ma_short"] <= prev["ma_mid"] and
                current_price > latest["ma_short"]):
            signals.append({
                "type": "buy",
                "signal": "均线金叉",
                "strength": 0.7,
                "detail": f"MA{self.ma_short}({latest['ma_short']:.2f})上穿MA{self.ma_mid}({latest['ma_mid']:.2f})",
            })

        if (latest["dif"] > latest["dea"] and prev["dif"] <= prev["dea"] and
                latest["macd_hist"] > 0):
            signals.append({
                "type": "buy",
                "signal": "MACD金叉",
                "strength": 0.65,
                "detail": f"DIF({latest['dif']:.3f})上穿DEA({latest['dea']:.3f})",
            })

        if latest["rsi"] < 30:
            signals.append({
                "type": "buy",
                "signal": "RSI超卖",
                "strength": 0.6,
                "detail": f"RSI={latest['rsi']:.1f}，处于超卖区域",
            })

        if not np.isnan(latest.get("bb_lower", np.nan)) and current_price <= latest["bb_lower"] * 1.02:
            signals.append({
                "type": "buy",
                "signal": "布林下轨支撑",
                "strength": 0.55,
                "detail": f"价格({current_price:.2f})触及布林下轨({latest['bb_lower']:.2f})",
            })

        if latest.get("volume_ratio", 1) > 1.5 and current_price > prev["close"]:
            signals.append({
                "type": "buy",
                "signal": "放量上涨",
                "strength": 0.5,
                "detail": f"量比{latest['volume_ratio']:.1f}，放量突破",
            })

        try:
            recent_lows = df["low"].iloc[-20:]
            if len(recent_lows) >= 5 and current_price > latest["ma_mid"]:
                low_min = recent_lows.min()
                if abs(current_price - low_min) / low_min < 0.03:
                    signals.append({
                        "type": "buy",
                        "signal": "双底形态",
                        "strength": 0.6,
                        "detail": "近期形成双底支撑形态",
                    })
        except Exception:
            pass

        for s in signals:
            s["code"] = code
            s["name"] = name
            s["price"] = current_price

        return signals

    def detect_sell_signals(self, code, name, df, current_price, cost_price=None):
        if df.empty or len(df) < self.ma_long:
            return []
        latest = df.iloc[-1]
        prev = df.iloc[-2] if len(df) > 1 else latest
        signals = []

        if (latest["ma_short"] < latest["ma_mid"] and
                prev["ma_short"] >= prev["ma_mid"]):
            signals.append({
                "type": "sell",
                "signal": "均线死叉",
                "strength": 0.7,
                "detail": f"MA{self.ma_short}({latest['ma_short']:.2f})下穿MA{self.ma_mid}({latest['ma_mid']:.2f})",
            })

        if (latest["dif"] < latest["dea"] and prev["dif"] >= prev["dea"]):
            signals.append({
                "type": "sell",
                "signal": "MACD死叉",
                "strength": 0.65,
                "detail": f"DIF({latest['dif']:.3f})下穿DEA({latest['dea']:.3f})",
            })

        if latest["rsi"] > 70:
            signals.append({
                "type": "sell",
                "signal": "RSI超买",
                "strength": 0.6,
                "detail": f"RSI={latest['rsi']:.1f}，处于超买区域",
            })

        if not np.isnan(latest.get("bb_upper", np.nan)) and current_price >= latest["bb_upper"] * 0.98:
            signals.append({
                "type": "sell",
                "signal": "布林上轨压力",
                "strength": 0.55,
                "detail": f"价格({current_price:.2f})触及布林上轨({latest['bb_upper']:.2f})",
            })

        if latest.get("volume_ratio", 1) > 2.0 and current_price < prev["close"]:
            signals.append({
                "type": "sell",
                "signal": "放量下跌",
                "strength": 0.65,
                "detail": f"量比{latest['volume_ratio']:.1f}，放量下跌需警惕",
            })

        if cost_price and cost_price > 0:
            profit_pct = (current_price - cost_price) / cost_price
            if profit_pct <= STOP_LOSS_PCT:
                signals.append({
                    "type": "sell",
                    "signal": "止损触发",
                    "strength": 0.9,
                    "detail": f"亏损{profit_pct:.1%}，触发止损线{STOP_LOSS_PCT:.0%}",
                })
            elif profit_pct >= TAKE_PROFIT_PCT:
                signals.append({
                    "type": "sell",
                    "signal": "止盈触发",
                    "strength": 0.8,
                    "detail": f"盈利{profit_pct:.1%}，达到止盈目标{TAKE_PROFIT_PCT:.0%}",
                })

        for s in signals:
            s["code"] = code
            s["name"] = name
            s["price"] = current_price

        return signals

    def generate_trading_advice(self, code, name, df, current_price, cost_price=None):
        if df.empty or len(df) < self.ma_long:
            return {
                "code": code, "name": name, "current_price": current_price,
                "trend_score": 0, "trend": "数据不足",
                "buy_signals": [], "sell_signals": [],
                "buy_strength": 0, "sell_strength": 0,
                "action": "hold", "action_desc": "数据不足，观望",
            }

        df = self.compute_all_indicators(df)
        if df.empty:
            return {
                "code": code, "name": name, "current_price": current_price,
                "trend_score": 0, "trend": "数据不足",
                "buy_signals": [], "sell_signals": [],
                "buy_strength": 0, "sell_strength": 0,
                "action": "hold", "action_desc": "数据不足，观望",
            }

        buy_signals = self.detect_buy_signals(code, name, df, current_price)
        sell_signals = self.detect_sell_signals(code, name, df, current_price, cost_price)

        trend_score = self._evaluate_trend(df)

        advice = {
            "code": code,
            "name": name,
            "current_price": current_price,
            "trend_score": trend_score,
            "trend": self._trend_label(trend_score),
            "buy_signals": buy_signals,
            "sell_signals": sell_signals,
            "buy_strength": sum(s["strength"] for s in buy_signals),
            "sell_strength": sum(s["strength"] for s in sell_signals),
        }

        net_strength = advice["buy_strength"] - advice["sell_strength"]
        if net_strength > 0.8:
            advice["action"] = "strong_buy"
            advice["action_desc"] = "强烈建议买入"
        elif net_strength > 0.3:
            advice["action"] = "buy"
            advice["action_desc"] = "建议买入"
        elif net_strength > -0.3:
            advice["action"] = "hold"
            advice["action_desc"] = "建议持有观望"
        elif net_strength > -0.8:
            advice["action"] = "sell"
            advice["action_desc"] = "建议卖出"
        else:
            advice["action"] = "strong_sell"
            advice["action_desc"] = "强烈建议卖出"

        return advice

    def _evaluate_trend(self, df):
        if df.empty or len(df) < self.ma_long:
            return 0.0
        latest = df.iloc[-1]
        score = 0.0

        if latest.get("ma_short", 0) > latest.get("ma_mid", 0):
            score += 0.15
        if latest.get("ma_mid", 0) > latest.get("ma_long", 0):
            score += 0.15
        if latest.get("close", 0) > latest.get("ma_short", 0):
            score += 0.1

        if latest.get("dif", 0) > latest.get("dea", 0):
            score += 0.1
        if latest.get("macd_hist", 0) > 0:
            score += 0.1

        rsi = latest.get("rsi", 50)
        if 30 <= rsi <= 70:
            score += 0.15
        elif rsi < 30:
            score += 0.05

        bb_pos = latest.get("bb_position", 0.5)
        if 0.2 <= bb_pos <= 0.8:
            score += 0.1
        elif bb_pos < 0.2:
            score += 0.05

        recent_close = df["close"].iloc[-10:]
        if len(recent_close) >= 3 and recent_close.iloc[-1] > recent_close.iloc[-3]:
            score += 0.15

        return min(score, 1.0)

    @staticmethod
    def _trend_label(score):
        if score >= 0.7:
            return "强势上涨"
        elif score >= 0.5:
            return "震荡偏多"
        elif score >= 0.3:
            return "震荡整理"
        elif score >= 0.15:
            return "震荡偏空"
        else:
            return "弱势下跌"


signal_engine = SignalEngine()