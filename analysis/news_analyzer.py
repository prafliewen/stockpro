import jieba
import jieba.analyse
from collections import Counter
from datetime import datetime
from utils.logger import log
from data.eastmoney import eastmoney


class NewsAnalyzer:
    BULLISH_KEYWORDS = [
        "利好", "增长", "突破", "创新高", "业绩预增", "净利润增长",
        "回购", "增持", "分红", "政策支持", "扶持", "补贴",
        "超预期", "盈利", "扭亏", "中标", "签约", "订单",
        "新产品", "新技术", "获批", "牌照", "涨价", "产能",
        "研发突破", "行业龙头", "市场份额", "海外拓展",
        "数字经济", "人工智能", "新能源", "碳中和", "半导体",
        "国产替代", "新基建", "一带一路", "消费复苏",
    ]

    BEARISH_KEYWORDS = [
        "利空", "下跌", "减持", "亏损", "业绩下滑", "预亏",
        "监管", "处罚", "调查", "诉讼", "违约", "债务",
        "退市风险", "ST", "*ST", "商誉减值", "计提",
        "限售解禁", "大股东减持", "业绩变脸", "商誉",
        "贸易摩擦", "制裁", "关税", "加息", "紧缩",
        "经济下行", "通胀", "通缩", "风险", "产能过剩",
    ]

    POLICY_KEYWORDS = [
        "国务院", "央行", "证监会", "发改委", "工信部",
        "财政部", "银保监会", "人民银行", "政治局",
        "降准", "降息", "LPR", "MLF", "逆回购",
        "注册制", "科创板", "创业板", "北交所",
        "减税", "降费", "专项债", "特别国债",
        "房地产政策", "货币政策", "财政政策",
    ]

    def __init__(self):
        jieba.setLogLevel(20)

    def fetch_and_analyze_news(self, code=None, limit=30):
        log.info(f"开始获取新闻分析: code={code or '全市场'}")
        news_list = eastmoney.get_news(code=code, page_size=limit)
        if not news_list:
            log.warning("未获取到新闻数据")
            return {
                "news": [],
                "summary": "暂无新闻数据",
                "market_sentiment": {"label": "中性", "score": 50},
                "bullish_count": 0,
                "bearish_count": 0,
                "policy_count": 0,
            }

        analyzed = []
        bullish_count = 0
        bearish_count = 0
        policy_count = 0
        all_keywords = []

        for news in news_list:
            title = news.get("title", "")
            summary = news.get("summary", "")
            content = title + " " + summary

            sentiment = self._analyze_sentiment(content)
            is_policy = self._is_policy_news(content)
            keywords = jieba.analyse.extract_tags(content, topK=5)

            analyzed.append({
                "title": title,
                "summary": summary[:200] if summary else "",
                "publish_time": news.get("publish_time", ""),
                "source": news.get("source", ""),
                "sentiment": sentiment,
                "is_policy": is_policy,
                "keywords": keywords,
            })

            if sentiment == "positive":
                bullish_count += 1
            elif sentiment == "negative":
                bearish_count += 1
            if is_policy:
                policy_count += 1
            all_keywords.extend(keywords)

        keyword_counter = Counter(all_keywords)
        hot_keywords = keyword_counter.most_common(10)

        market_sentiment = self._calculate_market_sentiment(
            bullish_count, bearish_count, len(analyzed)
        )

        summary = self._generate_summary(
            len(analyzed), bullish_count, bearish_count,
            policy_count, market_sentiment, hot_keywords
        )

        log.info(f"新闻分析完成: {len(analyzed)}条, 利好{bullish_count}, 利空{bearish_count}, 政策{policy_count}")

        return {
            "news": analyzed,
            "summary": summary,
            "market_sentiment": market_sentiment,
            "bullish_count": bullish_count,
            "bearish_count": bearish_count,
            "policy_count": policy_count,
            "hot_keywords": hot_keywords,
            "analyzed_at": datetime.now().isoformat(),
        }

    def _analyze_sentiment(self, text):
        bullish_score = sum(1 for kw in self.BULLISH_KEYWORDS if kw in text)
        bearish_score = sum(1 for kw in self.BEARISH_KEYWORDS if kw in text)

        if bullish_score > bearish_score:
            return "positive"
        elif bearish_score > bullish_score:
            return "negative"
        return "neutral"

    def _is_policy_news(self, text):
        return any(kw in text for kw in self.POLICY_KEYWORDS)

    def _calculate_market_sentiment(self, bullish, bearish, total):
        if total == 0:
            return {"score": 50, "label": "中性"}
        score = 50 + (bullish - bearish) / total * 50
        score = max(0, min(100, score))

        if score >= 65:
            label = "偏乐观"
        elif score >= 50:
            label = "中性偏多"
        elif score >= 35:
            label = "中性偏空"
        else:
            label = "偏悲观"

        return {"score": round(score, 1), "label": label}

    def _generate_summary(self, total, bullish, bearish, policy,
                           sentiment, hot_keywords):
        lines = []
        lines.append(f"【新闻舆情分析】{datetime.now().strftime('%Y-%m-%d %H:%M')}")
        lines.append(f"共抓取 {total} 条相关新闻")
        lines.append(f"利好信号: {bullish} 条 | 利空信号: {bearish} 条 | 政策相关: {policy} 条")
        lines.append(f"市场情绪: {sentiment['label']} (评分: {sentiment['score']})")

        if hot_keywords:
            kw_str = "、".join([f"{k}({v})" for k, v in hot_keywords[:5]])
            lines.append(f"热点关键词: {kw_str}")

        if policy > 0:
            lines.append("⚠️ 包含重要政策消息，建议重点关注")

        if sentiment["score"] >= 65:
            lines.append("✅ 整体舆情偏积极，有利于市场信心")
        elif sentiment["score"] <= 35:
            lines.append("❌ 整体舆情偏消极，需注意风险控制")

        return "\n".join(lines)

    def analyze_single_stock_news(self, code, name):
        log.info(f"分析个股新闻舆情: {name}({code})")
        result = self.fetch_and_analyze_news(code=code, limit=15)

        impact = "中性"
        if result["bullish_count"] > result["bearish_count"] * 2:
            impact = "利好"
        elif result["bearish_count"] > result["bullish_count"] * 2:
            impact = "利空"

        return {
            "code": code,
            "name": name,
            "impact": impact,
            "news_count": len(result["news"]),
            "sentiment": result["market_sentiment"],
            "news": result["news"],
        }


news_analyzer = NewsAnalyzer()