from datetime import datetime
from utils.logger import log
from data.eastmoney import eastmoney
from core.signal_engine import signal_engine
from analysis.news_analyzer import news_analyzer
from config import WATCHLIST


class DailyReview:
    def __init__(self):
        pass

    def run_review(self):
        log.info("=" * 60)
        log.info("开始每日复盘")
        log.info("=" * 60)

        review_date = datetime.now().strftime("%Y-%m-%d")

        market_summary = self._review_market_overview()
        log.info("大盘概况分析完成")

        news_summary = news_analyzer.fetch_and_analyze_news(limit=30)
        log.info("新闻舆情分析完成")

        stock_reviews = []
        for code in WATCHLIST:
            try:
                quote = eastmoney.get_realtime_quote(code)
                stock_info = quote.get(code, {})
                name = stock_info.get("name", code)

                df = eastmoney.get_kline(code, count=120)
                current_price = stock_info.get("price", 0)

                if current_price and not df.empty:
                    advice = signal_engine.generate_trading_advice(
                        code, name, df, current_price
                    )
                    fund_flow = eastmoney.get_fund_flow(code)
                    advice["fund_flow"] = fund_flow

                    change_pct = stock_info.get("change_pct", 0)
                    advice["daily_change_pct"] = change_pct
                    advice["volume"] = stock_info.get("volume", 0)
                    advice["amount"] = stock_info.get("amount", 0)

                    stock_reviews.append(advice)
                    log.info(f"复盘: {name}({code}) | {advice['action_desc']} | 涨跌幅: {change_pct}%")
            except Exception as e:
                log.error(f"复盘异常 {code}: {e}")

        stock_reviews.sort(key=lambda x: x.get("daily_change_pct", 0), reverse=True)

        top_gainers = [s for s in stock_reviews if s.get("daily_change_pct", 0) > 3]
        top_losers = [s for s in stock_reviews if s.get("daily_change_pct", 0) < -3]
        buy_candidates = [s for s in stock_reviews if s.get("action") in ("strong_buy", "buy")]
        sell_candidates = [s for s in stock_reviews if s.get("action") in ("strong_sell", "sell")]

        review_report = {
            "date": review_date,
            "market_summary": market_summary,
            "news_summary": news_summary,
            "stock_reviews": stock_reviews,
            "top_gainers": top_gainers,
            "top_losers": top_losers,
            "buy_candidates": buy_candidates,
            "sell_candidates": sell_candidates,
        }

        self._print_review_report(review_report)
        log.info("每日复盘完成")
        return review_report

    def _review_market_overview(self):
        sh_index = eastmoney.get_kline("000001", period="daily", count=60)
        sz_index = eastmoney.get_kline("399001", period="daily", count=60)

        sh_quote = eastmoney.get_realtime_quote(["000001", "399001"])

        overview = {
            "sh_index": self._calc_index_summary(sh_index, sh_quote.get("000001", {})),
            "sz_index": self._calc_index_summary(sz_index, sh_quote.get("399001", {})),
        }

        concept_boards = eastmoney.get_concept_board()
        overview["hot_concepts"] = [b["name"] for b in concept_boards[:5]]
        overview["cold_concepts"] = [b["name"] for b in concept_boards[-5:]]

        return overview

    def _calc_index_summary(self, df, quote):
        if df.empty:
            return {"trend": "数据不足"}
        df = signal_engine.compute_all_indicators(df)
        if df.empty:
            return {"trend": "数据不足"}

        latest = df.iloc[-1]
        change_pct = quote.get("change_pct", 0)

        trend = signal_engine._trend_label(
            signal_engine._evaluate_trend(df)
        )

        return {
            "close": latest.get("close", 0),
            "change_pct": change_pct,
            "trend": trend,
            "volume": latest.get("volume", 0),
            "ma_short": latest.get("ma_short", 0),
            "ma_mid": latest.get("ma_mid", 0),
            "rsi": latest.get("rsi", 50),
        }

    def _print_review_report(self, report):
        print("\n" + "=" * 60)
        print(f"  📊 每日复盘报告 - {report['date']}")
        print("=" * 60)

        ms = report["market_summary"]
        sh = ms.get("sh_index", {})
        sz = ms.get("sz_index", {})

        print(f"\n📈 大盘概况:")
        print(f"  上证指数: {sh.get('close', 'N/A')} | 涨跌: {sh.get('change_pct', 'N/A')}% | 趋势: {sh.get('trend', 'N/A')}")
        print(f"  深证成指: {sz.get('close', 'N/A')} | 涨跌: {sz.get('change_pct', 'N/A')}% | 趋势: {sz.get('trend', 'N/A')}")
        print(f"  热点概念: {', '.join(ms.get('hot_concepts', []))}")

        ns = report["news_summary"]
        print(f"\n📰 新闻舆情:")
        print(f"  市场情绪: {ns.get('market_sentiment', {}).get('label', 'N/A')}")
        if ns.get("hot_keywords"):
            kws = ", ".join([f"{k}" for k, v in ns["hot_keywords"][:5]])
            print(f"  热点关键词: {kws}")

        print(f"\n🔥 涨幅居前:")
        for s in report.get("top_gainers", [])[:5]:
            print(f"  {s['name']}({s['code']}): +{s.get('daily_change_pct', 0)}% | {s.get('action_desc', '')}")

        print(f"\n📉 跌幅居前:")
        for s in report.get("top_losers", [])[:5]:
            print(f"  {s['name']}({s['code']}): {s.get('daily_change_pct', 0)}% | {s.get('action_desc', '')}")

        print(f"\n✅ 买入候选:")
        for s in report.get("buy_candidates", [])[:5]:
            buy_signals = [sig["signal"] for sig in s.get("buy_signals", [])]
            print(f"  {s['name']}({s['code']}): {s.get('action_desc', '')} | 信号: {', '.join(buy_signals)}")

        print(f"\n❌ 卖出候选:")
        for s in report.get("sell_candidates", [])[:5]:
            sell_signals = [sig["signal"] for sig in s.get("sell_signals", [])]
            print(f"  {s['name']}({s['code']}): {s.get('action_desc', '')} | 信号: {', '.join(sell_signals)}")

        print("\n" + "=" * 60)
        print("  复盘完成，以上分析仅供参考，投资有风险，入市需谨慎")
        print("=" * 60 + "\n")


daily_review = DailyReview()