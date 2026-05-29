import numpy as np
from datetime import datetime
from utils.logger import log
from core.signal_engine import signal_engine
from data.eastmoney import eastmoney
from analysis.news_analyzer import news_analyzer


class RiskDetector:
    def __init__(self):
        pass

    def detect_stock_risks(self, code, name, df, current_price, cost_price=None):
        if df.empty:
            return {
                "code": code, "name": name,
                "current_price": current_price,
                "risk_level": "数据不足",
                "risk_score": 0,
                "risks": [],
                "positives": [],
                "checked_at": datetime.now().isoformat(),
            }

        df = signal_engine.compute_all_indicators(df)
        risks = []
        positives = []

        technical_risks, technical_positives = self._check_technical(df, current_price)
        risks.extend(technical_risks)
        positives.extend(technical_positives)

        volume_risks = self._check_volume(df)
        risks.extend(volume_risks)

        if cost_price and cost_price > 0:
            profit_pct = (current_price - cost_price) / cost_price
            if profit_pct <= -0.03:
                risks.append({
                    "type": "risk",
                    "level": "medium",
                    "detail": f"持仓浮亏{profit_pct:.1%}，需关注止损",
                })
            elif profit_pct >= 0.08:
                positives.append({
                    "type": "positive",
                    "level": "medium",
                    "detail": f"持仓浮盈{profit_pct:.1%}，考虑分批止盈",
                })

        fund_flow = eastmoney.get_fund_flow(code)
        if fund_flow:
            main_inflow = fund_flow.get("main_net_inflow", 0)
            if main_inflow > 0:
                positives.append({
                    "type": "positive",
                    "level": "low",
                    "detail": f"主力资金净流入{main_inflow/10000:.0f}万元",
                })
            else:
                risks.append({
                    "type": "risk",
                    "level": "low",
                    "detail": f"主力资金净流出{abs(main_inflow)/10000:.0f}万元",
                })

        risk_level = self._calculate_risk_level(risks, positives)

        return {
            "code": code,
            "name": name,
            "current_price": current_price,
            "risk_level": risk_level["level"],
            "risk_score": risk_level["score"],
            "risks": risks,
            "positives": positives,
            "checked_at": datetime.now().isoformat(),
        }

    def _check_technical(self, df, current_price):
        risks = []
        positives = []
        if df.empty or len(df) < 20:
            return risks, positives
        latest = df.iloc[-1]

        if latest.get("ma_short", 0) < latest.get("ma_mid", 0):
            risks.append({
                "type": "risk",
                "level": "medium",
                "detail": "短期均线位于中期均线下方，趋势偏弱",
            })
        else:
            positives.append({
                "type": "positive",
                "level": "medium",
                "detail": "短期均线金叉中期均线，趋势向好",
            })

        if latest.get("rsi", 50) > 80:
            risks.append({
                "type": "risk",
                "level": "high",
                "detail": f"RSI过高({latest['rsi']:.1f})，存在回调风险",
            })
        elif latest.get("rsi", 50) < 20:
            positives.append({
                "type": "positive",
                "level": "medium",
                "detail": f"RSI超卖({latest['rsi']:.1f})，存在反弹机会",
            })

        try:
            recent_high = df["high"].iloc[-20:].max()
            drawdown = (current_price - recent_high) / recent_high
            if drawdown < -0.10:
                risks.append({
                    "type": "risk",
                    "level": "high",
                    "detail": f"距20日高点回撤{abs(drawdown):.1%}，深度回调中",
                })
        except Exception:
            pass

        try:
            bb_lower = latest.get("bb_lower", np.nan)
            bb_upper = latest.get("bb_upper", np.nan)
            if not np.isnan(bb_lower) and current_price <= bb_lower * 1.02:
                positives.append({
                    "type": "positive",
                    "level": "medium",
                    "detail": "价格触及布林下轨，技术性支撑位",
                })
            if not np.isnan(bb_upper) and current_price >= bb_upper * 0.98:
                risks.append({
                    "type": "risk",
                    "level": "medium",
                    "detail": "价格触及布林上轨，技术性压力位",
                })
        except Exception:
            pass

        return risks, positives

    def _check_volume(self, df):
        risks = []
        if df.empty or len(df) < 5:
            return risks
        latest = df.iloc[-1]

        try:
            vol_ratio = latest.get("volume_ratio", 1)
            price_change = (df["close"].iloc[-1] - df["close"].iloc[-2]) / df["close"].iloc[-2]

            if vol_ratio > 2.5 and price_change < -0.02:
                risks.append({
                    "type": "risk",
                    "level": "high",
                    "detail": f"巨量下跌(量比{vol_ratio:.1f})，资金出逃信号",
                })
            elif vol_ratio < 0.3:
                risks.append({
                    "type": "risk",
                    "level": "low",
                    "detail": "极度缩量，关注度低，流动性风险",
                })
        except Exception:
            pass

        return risks

    def _calculate_risk_level(self, risks, positives):
        high_risks = sum(1 for r in risks if r["level"] == "high")
        medium_risks = sum(1 for r in risks if r["level"] == "medium")
        low_risks = sum(1 for r in risks if r["level"] == "low")
        total_positives = len(positives)

        score = high_risks * 20 + medium_risks * 10 + low_risks * 3 - total_positives * 8
        score = max(0, min(100, score + 30))

        if score >= 60:
            level = "高风险"
        elif score >= 40:
            level = "中等风险"
        elif score >= 20:
            level = "低风险"
        else:
            level = "安全"

        return {"level": level, "score": score}

    def scan_portfolio_risks(self, portfolio):
        results = []
        for item in portfolio:
            code = item.get("code", "")
            name = item.get("name", "")
            cost_price = item.get("cost_price")

            try:
                df = eastmoney.get_kline(code, count=120)
                quote = eastmoney.get_realtime_quote(code)
                current_price = quote.get(code, {}).get("price", 0) if quote else 0

                if not current_price:
                    log.warning(f"无法获取 {code} 实时价格")
                    continue

                risk_result = self.detect_stock_risks(
                    code, name, df, current_price, cost_price
                )

                news_result = news_analyzer.analyze_single_stock_news(code, name)
                risk_result["news_impact"] = news_result.get("impact", "中性")

                results.append(risk_result)
                log.info(f"风险检测完成: {name}({code}) -> {risk_result['risk_level']}")
            except Exception as e:
                log.error(f"风险检测异常 {code}: {e}")

        return results


risk_detector = RiskDetector()