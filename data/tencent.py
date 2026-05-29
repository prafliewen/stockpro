import json
import pandas as pd
from data.fetcher import BaseFetcher
from utils.logger import log


class TencentFetcher(BaseFetcher):
    def __init__(self):
        super().__init__(source_name="腾讯行情")

    @staticmethod
    def _get_tencent_code(code):
        if code.startswith("6") or code.startswith("9"):
            return f"sh{code}"
        elif code.startswith("0") or code.startswith("3") or code.startswith("2"):
            return f"sz{code}"
        elif code.startswith("4") or code.startswith("8"):
            return f"bj{code}"
        return f"sz{code}"

    PERIOD_KEY_MAP = {
        "daily": "day",
        "weekly": "week",
        "monthly": "month",
        "5min": "5min",
        "15min": "15min",
        "30min": "30min",
        "60min": "60min",
    }

    def get_kline(self, code, period="daily", count=120):
        tc_code = self._get_tencent_code(code)
        period_key = self.PERIOD_KEY_MAP.get(period, "day")

        url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
        params = {
            "param": f"{tc_code},{period_key},2020-01-01,,{count},qfq",
        }
        headers = {"Referer": "https://gu.qq.com/"}

        try:
            resp = self.get(url, params=params, headers=headers)
            data = resp.json()

            if data.get("code") != 0:
                log.warning(f"腾讯K线接口返回错误: {code}, code={data.get('code')}, msg={data.get('msg')}")
                return pd.DataFrame()

            raw_data = data.get("data")
            if not isinstance(raw_data, dict):
                log.warning(f"腾讯K线数据格式异常: {code}, data={type(raw_data).__name__}")
                return pd.DataFrame()

            stock_data = raw_data.get(tc_code)
            if not stock_data:
                log.warning(f"腾讯K线数据为空: {code}")
                return pd.DataFrame()

            kline_key = f"qfq{period_key}"
            kline_list = stock_data.get(kline_key, [])
            if not kline_list:
                alt_keys = [k for k in stock_data.keys() if k.startswith("qfq")]
                for alt_key in alt_keys:
                    if stock_data.get(alt_key):
                        kline_list = stock_data[alt_key]
                        break
            if not kline_list:
                log.warning(f"腾讯K线数据为空: {code} (period={period})")
                return pd.DataFrame()

            records = []
            for row in kline_list:
                if not row or len(row) < 5:
                    continue
                records.append({
                    "date": row[0],
                    "open": float(row[1]),
                    "close": float(row[2]),
                    "high": float(row[3]),
                    "low": float(row[4]),
                    "volume": float(row[5]) if len(row) > 5 else 0.0,
                })

            if not records:
                return pd.DataFrame()

            df = pd.DataFrame(records)
            df["date"] = pd.to_datetime(df["date"])
            df.set_index("date", inplace=True)
            return df
        except Exception as e:
            log.warning(f"腾讯K线获取失败 {code}: {type(e).__name__}")
            return pd.DataFrame()


tencent = TencentFetcher()