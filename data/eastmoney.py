import json
import re
import pandas as pd
import numpy as np
from data.fetcher import BaseFetcher, is_network_error, extract_error_message, CircuitBreaker
from utils.logger import log


class EastMoneyFetcher(BaseFetcher):
    def __init__(self):
        super().__init__(source_name="东方财富")
        self._kline_circuit = CircuitBreaker(name="EM-K线", failure_threshold=3, cooldown_seconds=300)
        self._quote_circuit = CircuitBreaker(name="EM-行情", failure_threshold=3, cooldown_seconds=300)

    MARKET_CODE_MAP = {
        "sh": "1",
        "sz": "0",
        "bj": "0",
    }

    @staticmethod
    def _safe_nested_get(data, *keys, default=None):
        for key in keys:
            if data is None or not isinstance(data, dict):
                return default
            data = data.get(key)
            if data is None:
                return default
        return data

    @staticmethod
    def _get_market_code(code):
        if code.startswith("6") or code.startswith("9"):
            return "1"
        elif code.startswith("0") or code.startswith("3") or code.startswith("2"):
            return "0"
        elif code.startswith("4") or code.startswith("8"):
            return "0"
        return "0"

    @staticmethod
    def _get_secid(code):
        market = EastMoneyFetcher._get_market_code(code)
        return f"{market}.{code}"

    def _fetch_em_quote_raw(self, url, secid_str):
        params = {
            "fltt": "2",
            "secids": secid_str,
            "fields": "f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f14,f15,f16,f17,f18,f20,f21,f23,f24,f25,f41,f43,f44,f45,f46,f47,f48,f49,f50,f51,f52,f55,f57,f58,f60,f62,f116,f117,f162,f167,f170,f171",
            "cb": "jQuery",
        }
        resp = self.get(url, params=params)
        text = resp.text
        match = re.search(r"jQuery\((\{.*\})\)", text, re.DOTALL)
        if match:
            data = json.loads(match.group(1))
        else:
            data = json.loads(text)
        items = self._safe_nested_get(data, "data", "diff", default=[])
        quotes = {}
        for item in items:
            code = item.get("f12", "")
            quotes[code] = {
                "code": code,
                "name": item.get("f14", ""),
                "price": item.get("f2"),
                "change_pct": item.get("f3"),
                "change_amount": item.get("f4"),
                "volume": item.get("f5"),
                "amount": item.get("f6"),
                "amplitude": item.get("f7"),
                "turnover": item.get("f8"),
                "high": item.get("f15"),
                "low": item.get("f16"),
                "open": item.get("f17"),
                "pre_close": item.get("f18"),
                "total_market_cap": item.get("f20"),
                "pe_ttm": item.get("f162"),
                "pb": item.get("f167"),
                "volume_ratio": item.get("f10"),
            }
        return quotes

    EM_QUOTE_URLS = [
        "https://push2his.eastmoney.com/api/qt/ulist.np/get",
        "https://push2.eastmoney.com/api/qt/ulist.np/get",
    ]

    def get_realtime_quote(self, codes, fallback=True):
        if isinstance(codes, str):
            codes = [codes]
        if not codes:
            return {}

        secids = [self._get_secid(c) for c in codes]
        secid_str = ",".join(secids)

        if self._quote_circuit.is_open and fallback:
            log.info(f"行情熔断器开启，跳过东方财富，直接使用腾讯")
            return self._fallback_tencent_quote(codes)

        for url in self.EM_QUOTE_URLS:
            try:
                quotes = self._fetch_em_quote_raw(url, secid_str)
                if quotes:
                    self._quote_circuit.report_success()
                    return quotes
            except Exception as e:
                err = BaseFetcher.unwrap_error(e)
                msg = extract_error_message(err)
                log.debug(f"东方财富行情 {url.split('/')[2]} 失败: {msg}")
                continue

        self._quote_circuit.report_failure()
        log.warning(f"东方财富实时行情所有端点均失败")
        if fallback:
            return self._fallback_tencent_quote(codes)
        return {}

    def _fallback_sina_quote(self, codes):
        from data.sina import sina
        log.info(f"尝试从新浪获取行情: {codes}")
        result = sina.get_realtime_quote(codes)
        if result:
            log.info(f"新浪行情获取成功: {len(result)}只")
        else:
            log.warning("新浪行情获取也失败")
        return result

    def _fallback_tencent_quote(self, codes):
        import re as re_mod
        log.info(f"尝试从腾讯行情获取: {codes}")
        result = {}
        try:
            tc_codes = []
            for c in codes:
                if c.startswith("6") or c.startswith("9"):
                    tc_codes.append(f"sh{c}")
                elif c.startswith("0") or c.startswith("3") or c.startswith("2"):
                    tc_codes.append(f"sz{c}")
                elif c.startswith("4") or c.startswith("8"):
                    tc_codes.append(f"bj{c}")
                else:
                    tc_codes.append(f"sz{c}")

            url = f"https://qt.gtimg.cn/q={','.join(tc_codes)}"
            headers = {"Referer": "https://gu.qq.com/"}
            resp = self.get(url, headers=headers)
            text = resp.text

            pattern = r'v_(\w+)="(.+)"'
            for match in re_mod.findall(pattern, text):
                tc_code = match[0]
                original_code = tc_code[2:]
                fields = match[1].split("~")
                if len(fields) < 5:
                    continue
                try:
                    price = float(fields[3])
                except (ValueError, IndexError):
                    price = 0.0
                try:
                    pre_close = float(fields[4])
                except (ValueError, IndexError):
                    pre_close = 0.0
                change_pct = 0.0
                if pre_close > 0:
                    change_pct = round((price - pre_close) / pre_close * 100, 2)

                result[original_code] = {
                    "code": original_code,
                    "name": fields[1] if len(fields) > 1 else "",
                    "price": price,
                    "pre_close": pre_close,
                    "change_pct": change_pct,
                    "volume": float(fields[6]) if len(fields) > 6 else 0.0,
                }
            if result:
                log.info(f"腾讯行情获取成功: {len(result)}只")
            else:
                log.warning("腾讯行情获取也失败")
        except Exception as e:
            log.warning(f"腾讯行情获取异常: {type(e).__name__}")
        return result

    def get_kline(self, code, period="daily", count=120, fallback=True):
        secid = self._get_secid(code)
        period_map = {
            "daily": "101",
            "weekly": "102",
            "monthly": "103",
            "5min": "5",
            "15min": "15",
            "30min": "30",
            "60min": "60",
        }
        klt = period_map.get(period, "101")

        if self._kline_circuit.is_open and fallback:
            return self._fallback_sina_kline(code, period, count)

        url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
        params = {
            "secid": secid,
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            "klt": klt,
            "fqt": "1",
            "end": "20500101",
            "lmt": count,
        }

        try:
            import requests as _req
            _sess = _req.Session()
            _sess.headers.update({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Referer": "https://www.eastmoney.com/",
            })
            resp = _sess.get(url, params=params, timeout=10)
            _sess.close()
            data = resp.json()
            klines = self._safe_nested_get(data, "data", "klines", default=[])
            if not klines:
                log.debug(f"K线数据为空: {code}")
                return pd.DataFrame()

            records = []
            for line in klines:
                parts = line.split(",")
                records.append({
                    "date": parts[0],
                    "open": float(parts[1]),
                    "close": float(parts[2]),
                    "high": float(parts[3]),
                    "low": float(parts[4]),
                    "volume": float(parts[5]),
                    "amount": float(parts[6]),
                    "amplitude": float(parts[7]) if len(parts) > 7 else None,
                    "change_pct": float(parts[8]) if len(parts) > 8 else None,
                    "change_amount": float(parts[9]) if len(parts) > 9 else None,
                    "turnover": float(parts[10]) if len(parts) > 10 else None,
                })

            df = pd.DataFrame(records)
            if df.empty:
                return df
            df["date"] = pd.to_datetime(df["date"])
            df.set_index("date", inplace=True)
            self._kline_circuit.report_success()
            log.info(f"东方财富K线获取成功: {code} ({len(df)}条)")
            return df
        except Exception as e:
            self._kline_circuit.report_failure()
            msg = extract_error_message(BaseFetcher.unwrap_error(e))
            log.debug(f"东方财富K线不可用 {code}: {msg}")
            if fallback:
                return self._fallback_sina_kline(code, period, count)
            return pd.DataFrame()

    def _fallback_sina_kline(self, code, period, count):
        from data.sina import sina
        log.info(f"尝试从新浪获取K线: {code}")
        result = sina.get_kline(code, period=period, count=count)
        if not result.empty:
            log.info(f"新浪K线获取成功: {code} ({len(result)}条)")
            return result
        return self._fallback_tencent_kline(code, period, count)

    def _fallback_tencent_kline(self, code, period, count):
        from data.tencent import tencent as tencent_fetcher
        log.info(f"尝试从腾讯行情获取K线: {code}")
        result = tencent_fetcher.get_kline(code, period=period, count=count)
        if not result.empty:
            log.info(f"腾讯行情K线获取成功: {code} ({len(result)}条)")
        else:
            log.warning(f"腾讯行情K线获取也失败: {code}")
        return result

    def get_stock_list(self, market="all"):
        url = "https://push2.eastmoney.com/api/qt/clist/get"
        fs_map = {
            "all": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",
            "sh": "m:1+t:2,m:1+t:23",
            "sz": "m:0+t:6,m:0+t:80",
        }
        fs = fs_map.get(market, fs_map["all"])

        params = {
            "pn": "1",
            "pz": "50",
            "po": "1",
            "np": "1",
            "fltt": "2",
            "invt": "2",
            "fs": fs,
            "fields": "f2,f3,f4,f12,f14,f20,f21",
        }

        try:
            resp = self.get(url, params=params)
            data = resp.json()
            items = self._safe_nested_get(data, "data", "diff", default=[])
            return [
                {
                    "code": item.get("f12", ""),
                    "name": item.get("f14", ""),
                    "price": item.get("f2"),
                    "change_pct": item.get("f3"),
                    "market_cap": item.get("f20"),
                }
                for item in items
            ]
        except Exception as e:
            err = BaseFetcher.unwrap_error(e)
            msg = extract_error_message(err)
            log_func = log.warning if is_network_error(err) else log.error
            log_func(f"东方财富股票列表获取失败: {msg}")
            return []

    def get_news(self, code=None, page=1, page_size=20):
        if code:
            return self._get_stock_news(code, page, page_size)
        else:
            return self._get_market_news(page, page_size)

    def _get_market_news(self, page=1, page_size=20):
        urls_and_parsers = [
            (
                "https://np-listapi.eastmoney.com/comm/web/getNewsByColumns",
                {
                    "client": "web",
                    "biz": "web_news_col",
                    "page_index": page,
                    "page_size": page_size,
                    "column": "216",
                    "needInteractData": "0",
                    "req_trace": "30",
                },
                lambda data: EastMoneyFetcher._safe_nested_get(data, "data", "list", default=[])
            ),
        ]

        for url, params, parser in urls_and_parsers:
            try:
                resp = self.get(url, params=params, timeout=15)
                data = resp.json()
                items = parser(data) if parser else self._safe_nested_get(data, "data", "list", default=[])
                if items:
                    return self._format_news_items(items)
            except Exception:
                continue

        log.warning("东方财富市场新闻获取失败（所有源均不可用）")
        return []

    def _get_stock_news(self, code, page=1, page_size=20):
        secid = self._get_secid(code)

        urls_and_parsers = [
            (
                "https://np-anotice-stock.eastmoney.com/api/security/ann",
                {
                    "page_size": page_size,
                    "page_index": page,
                    "ann_type": "A",
                    "client_source": "web",
                    "stock_list": secid,
                },
                None,
            ),
        ]

        for url, params, parser in urls_and_parsers:
            try:
                resp = self.get(url, params=params, timeout=15)
                data = resp.json()
                items = self._safe_nested_get(data, "data", "list", default=[])
                if items:
                    return self._format_news_items(items)
            except Exception:
                continue

        result = self._search_stock_news(code, page_size)
        if result:
            return result

        log.debug(f"东方财富个股新闻获取失败: {code}")
        return []

    def _search_stock_news(self, code, page_size=20):
        import json as _json
        keyword = code
        param = _json.dumps({
            "uid": "",
            "keyword": keyword,
            "type": ["cmsArticleWebOld"],
            "client": "web",
            "clientType": "web",
            "clientVersion": "curr",
            "param": {
                "cmsArticleWebOld": {
                    "searchScope": "default",
                    "sort": "default",
                    "pageIndex": 1,
                    "pageSize": page_size,
                    "preTag": "",
                    "postTag": "",
                }
            },
        }, ensure_ascii=False)
        try:
            resp = self.get(
                "https://search-api-web.eastmoney.com/search/jsonp",
                params={"cb": "jQuery", "param": param},
                timeout=10,
            )
            text = resp.text
            if text.startswith("jQuery"):
                text = text[text.index("(") + 1 : text.rindex(")")]
            data = _json.loads(text)
            items = data.get("result", {}).get("cmsArticleWebOld", [])
            if isinstance(items, list) and items:
                return self._format_search_news(items)
        except Exception:
            pass
        return []

    def _format_search_news(self, items):
        result = []
        for item in items:
            result.append({
                "title": item.get("title", ""),
                "summary": item.get("content", ""),
                "publish_time": item.get("date", ""),
                "source": item.get("mediaName", ""),
                "url": item.get("url", ""),
                "codes": [],
            })
        return result

    def _format_news_items(self, items):
        result = []
        for item in items:
            result.append({
                "title": item.get("title", "") or item.get("art_title", ""),
                "summary": item.get("summary", "") or item.get("digest", "") or item.get("art_summary", ""),
                "publish_time": item.get("showTime", "") or item.get("publish_time", ""),
                "source": item.get("mediaName", "") or item.get("source", ""),
                "url": item.get("url", "") or item.get("art_url", ""),
                "codes": item.get("codes", []) or item.get("stocks", []),
            })
        return result

    def get_concept_board(self):
        url = "https://push2.eastmoney.com/api/qt/clist/get"
        params = {
            "pn": "1",
            "pz": "30",
            "po": "1",
            "np": "1",
            "fltt": "2",
            "invt": "2",
            "fs": "m:90+t:3",
            "fields": "f2,f3,f4,f12,f14,f104,f105,f128",
        }
        try:
            resp = self.get(url, params=params)
            data = resp.json()
            items = self._safe_nested_get(data, "data", "diff", default=[])
            return [
                {
                    "code": item.get("f12", ""),
                    "name": item.get("f14", ""),
                    "change_pct": item.get("f3"),
                    "leader_code": item.get("f128", ""),
                }
                for item in items
            ]
        except Exception as e:
            err = BaseFetcher.unwrap_error(e)
            msg = extract_error_message(err)
            log_func = log.warning if is_network_error(err) else log.error
            log_func(f"东方财富概念板块获取失败: {msg}")
            return []

    def get_fund_flow(self, code):
        secid = self._get_secid(code)
        url = "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get"
        params = {
            "secid": secid,
            "fields1": "f1,f2,f3,f7",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63,f64,f65",
            "lmt": "10",
            "klt": "101",
        }
        try:
            resp = self.get(url, params=params)
            data = resp.json()
            klines = self._safe_nested_get(data, "data", "klines", default=[])
            if not klines:
                return {}
            latest = klines[-1].split(",")
            return {
                "date": latest[0],
                "main_net_inflow": float(latest[1]),
                "super_large_net_inflow": float(latest[5]),
                "large_net_inflow": float(latest[7]),
                "medium_net_inflow": float(latest[11]),
                "small_net_inflow": float(latest[13]),
            }
        except Exception as e:
            err = BaseFetcher.unwrap_error(e)
            msg = extract_error_message(err)
            log_func = log.warning if is_network_error(err) else log.error
            log_func(f"东方财富资金流获取失败 {code}: {msg}")
            return {}


eastmoney = EastMoneyFetcher()