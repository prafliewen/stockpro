import re
import json
import pandas as pd
from data.fetcher import BaseFetcher
from utils.logger import log


class SinaFetcher(BaseFetcher):
    def __init__(self):
        super().__init__(source_name="新浪财经")

    @staticmethod
    def _get_sina_code(code):
        if code.startswith("6") or code.startswith("9"):
            return f"sh{code}"
        elif code.startswith("0") or code.startswith("3") or code.startswith("2"):
            return f"sz{code}"
        elif code.startswith("4") or code.startswith("8"):
            return f"bj{code}"
        return f"sz{code}"

    def get_realtime_quote(self, codes):
        if isinstance(codes, str):
            codes = [codes]
        sina_codes = [self._get_sina_code(c) for c in codes]
        code_str = ",".join(sina_codes)

        url = "https://hq.sinajs.cn/list=" + code_str
        headers = {"Referer": "https://finance.sina.com.cn"}

        try:
            resp = self.get(url, headers=headers)
            text = resp.text
            quotes = {}
            pattern = r'var hq_str_(\w+)="(.+)"'
            matches = re.findall(pattern, text)

            field_names = [
                "name", "open", "pre_close", "price", "high", "low",
                "buy_price", "sell_price", "volume", "amount",
                "buy1_vol", "buy1_price", "buy2_vol", "buy2_price",
                "buy3_vol", "buy3_price", "buy4_vol", "buy4_price",
                "buy5_vol", "buy5_price",
                "sell1_vol", "sell1_price", "sell2_vol", "sell2_price",
                "sell3_vol", "sell3_price", "sell4_vol", "sell4_price",
                "sell5_vol", "sell5_price",
                "date", "time", "status",
            ]

            for sina_code, data_str in matches:
                original_code = sina_code[2:]
                fields = data_str.split(",")
                result = {"code": original_code}
                for i, name in enumerate(field_names):
                    if i < len(fields):
                        val = fields[i]
                        if name in ("open", "pre_close", "price", "high", "low",
                                     "buy_price", "sell_price", "volume", "amount"):
                            try:
                                val = float(val)
                            except ValueError:
                                val = 0.0
                        result[name] = val
                if result.get("pre_close") and result["pre_close"] > 0:
                    result["change_pct"] = round(
                        (result["price"] - result["pre_close"]) / result["pre_close"] * 100, 2
                    )
                else:
                    result["change_pct"] = 0.0
                quotes[original_code] = result
            return quotes
        except Exception as e:
            log.error(f"新浪实时行情获取失败: {e}")
            return {}

    def get_kline(self, code, period="daily", count=120):
        sina_code = self._get_sina_code(code)
        period_map = {
            "daily": "240",
            "weekly": "1200",
            "monthly": "7200",
            "5min": "5",
            "15min": "15",
            "30min": "30",
            "60min": "60",
        }
        scale = period_map.get(period, "240")

        url = f"https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
        params = {
            "symbol": sina_code,
            "scale": scale,
            "ma": "no",
            "datalen": count,
        }
        headers = {"Referer": "https://finance.sina.com.cn"}

        try:
            resp = self.get(url, params=params, headers=headers)
            data = json.loads(resp.text)

            if not data or not isinstance(data, list):
                log.warning(f"新浪K线数据为空或格式异常: {code}")
                return pd.DataFrame()

            records = []
            for item in data:
                records.append({
                    "date": item.get("day", ""),
                    "open": float(item.get("open", 0)),
                    "close": float(item.get("close", 0)),
                    "high": float(item.get("high", 0)),
                    "low": float(item.get("low", 0)),
                    "volume": float(item.get("volume", 0)),
                })

            df = pd.DataFrame(records)
            df["date"] = pd.to_datetime(df["date"])
            df.set_index("date", inplace=True)
            return df
        except Exception as e:
            log.error(f"新浪K线获取失败 {code}: {e}")
            return pd.DataFrame()


sina = SinaFetcher()