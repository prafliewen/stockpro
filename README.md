# StockPro — AI 自动化炒股系统

基于 Python 的 AI 驱动股票分析交易系统，支持舆情解读、技术指标信号、自动交易、风险检测与每日复盘。

## 功能特性

| 模块 | 功能 | 数据源 |
|------|------|--------|
| 舆情解读 | 财经新闻抓取 + jieba 分词 + 关键词情感分析（利好/利空/政策） | 东方财富新闻 + 搜索资讯 API |
| 买卖信号 | MA/MACD/RSI/布林带/ATR 技术指标综合评分，生成 6 种买入 + 7 种卖出信号 | 东方财富 K 线 + 实时行情 |
| 自动交易 | 止损/止盈 + 信号触发自动下单，支持模拟/实盘双模式 | — |
| 订单监控 | 实时监控挂单价格，自动撤单重下，超时撤单 | 东方财富实时行情 |
| 风险检测 | 技术面 + 资金流向 + 新闻舆情三维度风险评估 | 东方财富资金流 + K 线 + 新闻 |
| 每日复盘 | 大盘概况 + 自选股扫描 + 概念板块热力图 + 买卖候选 | 东方财富 + 新浪 + 腾讯 |
| 模拟账户 | 无需实盘账号，自动成交 + 随机滑点模拟，可随时切换实盘 | — |

## 项目结构

```
stockpro/
├── main.py                      # 入口（CLI + 状态查看）
├── config.py                    # 配置加载（dotenv → 全局变量）
├── .env                         # 环境配置（账号/交易/重试/调度/自选股）
├── requirements.txt             # 依赖列表
│
├── core/
│   ├── signal_engine.py         # 信号引擎（技术指标 + 买卖信号 + 综合评分）
│   └── scheduler.py             # 调度器（4线程：扫描/新闻/定时/订单监控）
│
├── data/
│   ├── fetcher.py               # 基类：自适应限速 + 熔断器 + 指数退避重试 + 错误分类
│   ├── eastmoney.py             # 东方财富：行情/K线/新闻/概念/资金流（主数据源）
│   ├── sina.py                  # 新浪财经：行情/K线（二级 fallback）
│   └── tencent.py               # 腾讯行情：K线（三级 fallback）
│
├── trader/
│   ├── broker.py                # BaseBroker + SimulatedBroker + EastMoneyBroker
│   ├── broker_manager.py        # BrokerManager（模式切换 + 线程安全）
│   ├── auto_trader.py           # 自动交易决策（止损/止盈/信号触发）
│   └── order_monitor.py         # 订单监控（挂单价格/撤单重下/超时处理）
│
├── analysis/
│   ├── news_analyzer.py         # 新闻舆情分析（jieba + 关键词匹配）
│   ├── risk_detector.py         # 风险检测（技术面 + 资金流 + 新闻）
│   └── review.py                # 每日复盘报告
│
└── utils/
    └── logger.py                # loguru 日志配置（控制台 + 文件）
```

## 技术架构

```
┌──────────────────────────────────────────────────────────────────┐
│                          main.py (CLI)                           │
│              --sim/--real/--trade/--once/--status                │
└──────────────────────────────┬───────────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────────┐
│                      core/scheduler.py                           │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌───────────┐ │
│  │ 盘中扫描线程 │ │ 新闻扫描线程 │ │ 定时任务线程 │ │订单监控线程│ │
│  └──────┬──────┘ └──────┬──────┘ └──────┬──────┘ └─────┬─────┘ │
└─────────┼────────────────┼──────────────┼──────────────┼───────┘
          ▼                ▼              ▼              ▼
┌──────────────────────────────────────────────────────────────────┐
│                    trader/auto_trader.py                         │
│           止损/止盈判断 + 信号强度 → 买卖决策                      │
└──────────────────────────────┬───────────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────────┐
│                   trader/broker_manager.py                       │
│              switch_mode(simulated ⇄ real) 线程安全              │
│         ┌──────────────┴──────────────────────┐                  │
│         ▼                                     ▼                  │
│  ┌──────────────────┐              ┌──────────────────┐         │
│  │ SimulatedBroker  │              │ EastMoneyBroker  │         │
│  │ 模拟账户（默认）    │              │ 实盘交易            │         │
│  │ 自动成交+滑点      │              │ 挂单+撤单重下       │         │
│  └──────────────────┘              └──────────────────┘         │
│                    ▲                                             │
│         ┌─────────┴──────────┐                                  │
│         │ trader/order_monitor│                                  │
│         │ 价格偏离→撤单重下     │                                  │
│         └────────────────────┘                                  │
└──────────────────────────────────────────────────────────────────┘
          │                              │
          ▼                              ▼
┌──────────────────┐        ┌──────────────────────────┐
│  core/signal     │        │  analysis/               │
│  _engine.py      │        │  ├── news_analyzer.py     │
│                  │        │  ├── risk_detector.py     │
│  MA/MACD/RSI/   │        │  └── review.py            │
│  布林带/ATR      │        └──────────────────────────┘
└────────┬─────────┘                    │
         │                              │
         └──────────┬───────────────────┘
                    ▼
┌──────────────────────────────────────────────────────────────────┐
│                      data/ 数据获取层                              │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  BaseFetcher (data/fetcher.py)                           │    │
│  │  ├── AdaptiveRateLimiter: 连续失败 → 指数增长等待间隔      │    │
│  │  ├── CircuitBreaker: 连续失败 → 熔断 → 定时冷却 → 半开恢复 │    │
│  │  ├── tenacity 重试: stop_after_attempt(3) + 指数退避      │    │
│  │  ├── 网络错误分类: is_network_error/is_ssl_error/         │    │
│  │  │                 is_connection_reset/extract_error_msg  │    │
│  │  └── User-Agent 轮换 + Session 连接池管理                 │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                  │
│  ┌──────────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │ eastmoney.py     │  │ sina.py      │  │ tencent.py       │  │
│  │ 主数据源           │  │ 二级 fallback │  │ 三级 fallback    │  │
│  │                  │  │              │  │                  │  │
│  │ K线: push2his    │  │ K线:         │  │ K线:             │  │
│  │   (HTTP)         │  │ money.finance│  │ web.ifzq.gtimg   │  │
│  │ 行情: push2his   │  │ 行情:        │  │ 行情: qt.gtimg   │  │
│  │ 新闻: np-listapi │  │ hq.sinajs   │  │                  │  │
│  │ 个股新闻:        │  │              │  │                  │  │
│  │ np-anotice →    │  │              │  │                  │  │
│  │ search-api-web  │  │              │  │                  │  │
│  └──────────────────┘  └──────────────┘  └──────────────────┘  │
│                                                                  │
│  Fallback 链路:                                                  │
│  K线:   东方财富 ──fail──▶ 新浪财经 ──fail──▶ 腾讯行情            │
│  行情:  东方财富 ──fail──▶ 腾讯行情                              │
│  个股新闻: np-anotice ──fail──▶ search-api-web 搜索资讯          │
└──────────────────────────────────────────────────────────────────┘
```

## 数据源与容错机制

### 三数据源链式 Fallback

系统内置三层 fallback 保障数据可靠性：

| 层级 | 数据源 | K 线接口 | 行情接口 | 优先级 |
|------|--------|----------|----------|--------|
| 主 | 东方财富 | `push2his.eastmoney.com` (HTTP) | `push2his.eastmoney.com` (HTTP) | 最高 |
| 备1 | 新浪财经 | `money.finance.sina.com.cn` | `hq.sinajs.cn` | 中 |
| 备2 | 腾讯行情 | `web.ifzq.gtimg.cn` | `qt.gtimg.cn` | 低 |

```
K线获取流程:
  push2his K线 ──成功──▶ 返回数据
       │ 失败
       ▼
  新浪 K线 ──成功──▶ 返回数据
       │ 失败
       ▼
  腾讯 K线 ──成功──▶ 返回数据
       │ 失败
       ▼
  返回空 DataFrame
```

### 自适应限速器（AdaptiveRateLimiter）

连续请求失败时自动增长等待间隔：

| 连续失败次数 | 等待间隔 |
|-------------|---------|
| 0 次 | `MIN_REQUEST_INTERVAL`（默认 0.3s） |
| 1 次 | 0.6s |
| 2 次 | 1.2s |
| 3 次 | 2.4s |
| 4+ 次 | 指数增长，上限 30s |

成功一次后间隔逐步回落。触发连接重置时额外冷却 3~10 秒，触发限流时额外冷却 5~15 秒。

### 熔断器（CircuitBreaker）

东方财富 K 线和行情接口各配备独立熔断器：

| 状态 | 条件 | 行为 |
|------|------|------|
| 关闭（正常） | — | 正常请求 |
| 开启（熔断） | 连续失败 ≥ 阈值（默认 3 次） | 直接跳过，走 fallback，冷却 300 秒 |
| 半开（探测） | 冷却时间到 | 尝试一次请求，成功→关闭，失败→重新开启 |

### 指数退避重试

```
第 1 次重试等待: multiplier × 2^0 秒  (默认 2×1=2s)
第 2 次重试等待: multiplier × 2^1 秒  (默认 2×2=4s)
第 3 次重试等待: multiplier × 2^2 秒  (默认 2×4=8s，上限 10s)
```

SSL 错误和连接重置（ConnectionReset）**不进行重试**，直接走 fallback，避免无效等待。

### 网络错误分类

| 工具函数 | 识别范围 |
|----------|---------|
| `is_network_error()` | RequestException、OSError、Timeout、SSL、DNS 等 |
| `is_ssl_error()` | SSLError、RECORD_LAYER_FAILURE、证书验证失败 |
| `is_connection_reset()` | ConnectionResetError、BrokenPipe、ProtocolError |
| `extract_error_message()` | 从嵌套异常中提取精简错误消息（去除冗余堆栈） |

## 快速开始

### 环境要求

- Python ≥ 3.9
- macOS / Linux / Windows

### 安装

```bash
# 1. 创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 2. 安装依赖
pip install -r requirements.txt
```

### 运行

```bash
# 启动持续运行模式（默认模拟账户，交易关闭）
python main.py

# 启用自动交易 + 模拟账户
python main.py --trade --sim

# 启用自动交易 + 实盘（需配置东方财富账号）
python main.py --trade --real

# 单次全量检查后退出
python main.py --once

# 单次盘中扫描
python main.py --once --mode scan

# 单次新闻分析
python main.py --once --mode news

# 单次每日复盘
python main.py --once --mode review

# 单次订单监控（测试撤单重下逻辑）
python main.py --once --mode order

# 查看系统状态（交易模式/账户/持仓）
python main.py --status
```

## 配置说明

所有配置通过 `.env` 文件管理，由 `python-dotenv` 加载。

### 账户配置

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `EASTMONEY_ACCOUNT` | 东方财富账号 | — |
| `EASTMONEY_PASSWORD` | 东方财富密码 | — |

### 交易配置

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `TRADE_ENABLED` | 是否启用自动交易 | `false` |
| `TRADE_MODE` | 交易模式：`simulated`=模拟 / `real`=实盘 | `simulated` |
| `SIM_INITIAL_CASH` | 模拟账户初始资金（元） | `100000` |
| `SIM_SLIPPAGE` | 模拟交易滑点比例 | `0.001`（±0.1%） |
| `MAX_POSITION_PER_STOCK` | 单只股票最大持仓金额 | `10000` |
| `MAX_TOTAL_POSITION` | 总最大持仓金额 | `100000` |
| `STOP_LOSS_PCT` | 止损比例（负数） | `-0.05`（-5%） |
| `TAKE_PROFIT_PCT` | 止盈比例 | `0.10`（10%） |

### 限速与重试

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `MIN_REQUEST_INTERVAL` | 请求最小间隔秒数 | `0.3` |
| `MAX_RETRIES` | 最大重试次数 | `3` |
| `RETRY_BACKOFF_FACTOR` | 指数退避因子（multiplier） | `2` |
| `RETRY_MAX_DELAY` | 重试最大延迟上限（秒） | `10` |
| `REQUEST_TIMEOUT` | HTTP 请求超时（秒） | `15` |
| `DATA_SOURCE_PRIORITY` | 数据源优先级（逗号分隔） | `eastmoney,sina` |

### 技术指标参数

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `TECH_MA_SHORT` | 短期均线周期 | `5` |
| `TECH_MA_MID` | 中期均线周期 | `20` |
| `TECH_MA_LONG` | 长期均线周期 | `60` |
| `TECH_RSI_PERIOD` | RSI 计算周期 | `14` |
| `TECH_MACD_FAST` | MACD 快线周期 | `12` |
| `TECH_MACD_SLOW` | MACD 慢线周期 | `26` |
| `TECH_MACD_SIGNAL` | MACD 信号线周期 | `9` |
| `TECH_BOLLINGER_PERIOD` | 布林带周期 | `20` |
| `TECH_BOLLINGER_STD` | 布林带标准差倍数 | `2` |

### 调度配置

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `SCHEDULE_MARKET_OPEN_CHECK` | 开盘前检查时间 | `09:25` |
| `SCHEDULE_INTRADAY_SCAN` | 盘中扫描间隔（分钟） | `5` |
| `SCHEDULE_AFTERNOON_SCAN_START` | 下午扫描开始时间 | `13:00` |
| `SCHEDULE_MARKET_CLOSE_REVIEW` | 收盘复盘时间 | `15:10` |
| `SCHEDULE_NEWS_SCAN_INTERVAL` | 新闻扫描间隔（分钟） | `10` |

### 订单监控与撤单重下

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `ORDER_MONITOR_ENABLED` | 是否启用订单实时监控 | `true` |
| `ORDER_MONITOR_INTERVAL` | 订单扫描间隔（秒） | `3` |
| `ORDER_PRICE_DEVIATION_THRESHOLD` | 价格偏离阈值 | `0.005`（0.5%） |
| `ORDER_MAX_AGE` | 挂单最大存活时间（秒） | `120` |
| `ORDER_MAX_RESUBMIT` | 单笔订单最大重下次数 | `3` |

### 自选股

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `WATCHLIST` | 逗号分隔的股票代码 | 10 只蓝筹股 |

### 日志

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `LOG_LEVEL` | 日志级别 | `INFO` |
| `LOG_FILE` | 日志文件路径（自动轮转 10MB，保留 7 天） | `logs/stockpro.log` |

## 买卖信号说明

### 买入信号（6 种）

| 信号 | 触发条件 | 强度 |
|------|----------|------|
| 均线金叉 | MA5 上穿 MA20 且价格在 MA5 上方 | 0.7 |
| MACD 金叉 | DIF 上穿 DEA 且 MACD 柱 > 0 | 0.65 |
| RSI 超卖 | RSI(14) < 30 | 0.6 |
| 布林下轨支撑 | 价格触及或低于布林下轨 102% | 0.55 |
| 放量上涨 | 成交量 > 5日均量的 1.5 倍且价格上涨 | 0.5 |
| 双底形态 | 近 20 日低点附近且价格站上 MA20 | 0.6 |

卖出决策触发条件：**买入信号总强度 ≥ 1.2**。

### 卖出信号（7 种）

| 信号 | 触发条件 | 强度 |
|------|----------|------|
| 止损触发 | 持仓亏损达 `STOP_LOSS_PCT`（默认 -5%） | 0.9 |
| 止盈触发 | 持仓盈利达 `TAKE_PROFIT_PCT`（默认 10%） | 0.8 |
| 均线死叉 | MA5 下穿 MA20 | 0.7 |
| MACD 死叉 | DIF 下穿 DEA | 0.65 |
| 放量下跌 | 成交量 > 5日均量的 2 倍且价格下跌 | 0.65 |
| RSI 超买 | RSI(14) > 70 | 0.6 |
| 布林上轨压力 | 价格触及或高于布林上轨 98% | 0.55 |

### 综合评分与操作建议

趋势评分（0~1 分）由 8 个维度加权计算：

- MA 多头排列（MA5 > MA20 > MA60）：+0.4
- MACD 多头（DIF > DEA + MACD 柱 > 0）：+0.2
- RSI 健康区间（30~70）：+0.15
- 布林带中位（20%~80% 区间）：+0.1
- 短期动量（近 3 日上涨）：+0.15

买入强度 − 卖出强度 = 净信号强度 Net：

| Net 范围 | 操作建议 |
|----------|----------|
| > 0.8 | `strong_buy` 强烈买入 |
| 0.3 ~ 0.8 | `buy` 建议买入 |
| -0.3 ~ 0.3 | `hold` 持有观望 |
| -0.8 ~ -0.3 | `sell` 建议卖出 |
| < -0.8 | `strong_sell` 强烈卖出 |

## 交易模式

### 模拟账户（SimulatedBroker）

- 无需配置东方财富账号，开箱即用
- 初始资金可配置（默认 10 万元）
- 下单后**自动成交**，成交价在委托价 ±0.1% 范围内随机滑动
- 与实盘一致的费率计算：买入万三佣金，卖出万三佣金 + 千一印花税

### 实盘交易（EastMoneyBroker）

- 需在 `.env` 中配置 `EASTMONEY_ACCOUNT` 和 `EASTMONEY_PASSWORD`
- 订单提交后状态为 `SUBMITTED`，由订单监控线程管理成交
- 支持撤单重下：价格偏离超过阈值 → 自动撤单 → 以当前价重新挂单

### 运行时切换

```bash
# 命令行切换
python main.py --trade --sim     # 模拟账户
python main.py --trade --real    # 实盘

# 查看当前模式
python main.py --status

# 代码切换
from trader.broker_manager import broker_manager
broker_manager.switch_to_simulated()
broker_manager.switch_to_real()
```

`BrokerManager` 使用 `threading.Lock()` 保证线程安全。切换实盘前会校验 `EASTMONEY_ACCOUNT` 是否已配置。

## 订单监控与撤单重下

### 监控流程

```
挂单 (SUBMITTED)
    │
    ├── 超时（> ORDER_MAX_AGE 120s）→ 撤单
    │
    ├── 重下次数耗尽（≥ ORDER_MAX_RESUBMIT 3次）
    │       ├── 价格偏差 ≤ 2 × 阈值 → 强制成交
    │       └── 价格偏差 > 2 × 阈值 → 放弃撤单
    │
    ├── 买入订单
    │       ├── 现价 ↓ 超过阈值 → 撤单重买（以更低价格）
    │       ├── 偏差 ≤ 阈值×0.5    → 确认成交
    │       ├── 现价 ↑ 超过阈值 → 撤单放弃（上涨太多）
    │       └── 其他               → 继续等待
    │
    └── 卖出订单
            ├── 现价 ↑ 超过阈值 → 撤单重卖（以更高价格）
            ├── 偏差 ≤ 阈值×0.5    → 确认成交
            ├── 现价 ↓ 超过阈值 → 撤单放弃（下跌太多）
            └── 其他               → 继续等待
```

订单监控线程每 `ORDER_MONITOR_INTERVAL` 秒（默认 3s）扫描一次所有 `SUBMITTED` 状态的订单，仅在交易时段且券商已连接时执行。

## 风险检测

`RiskDetector` 对每只持仓股票进行三维度评估：

| 维度 | 检测项 | 数据源 |
|------|--------|--------|
| 技术面 | 均线排列、RSI 超买/超卖、20 日回撤、布林带位置 | K 线 |
| 成交量 | 巨量下跌（量比 > 2.5 + 跌幅 > 2%）、极度缩量（量比 < 0.3） | K 线 |
| 资金流 | 主力资金净流入/流出方向 | 资金流 API |
| 持仓盈亏 | 浮亏 > 3% 关注止损、浮盈 > 8% 考虑止盈 | 成本价 |
| 新闻舆情 | 个股关联新闻利好/利空判断 | 新闻 API |

风险评分 ≥ 60 → 高风险，≥ 40 → 中等风险，≥ 20 → 低风险，< 20 → 安全。

## 调度器（Scheduler）

4 个守护线程并行运行：

| 线程 | 功能 | 触发条件 |
|------|------|----------|
| 盘中扫描 | 自动交易信号扫描 + 持仓风险评估 | 交易时间，每 `SCHEDULE_INTRADAY_SCAN` 分钟 |
| 新闻扫描 | 市场新闻舆情抓取与分析 | 每 `SCHEDULE_NEWS_SCAN_INTERVAL` 分钟 |
| 定时任务 | 开盘异动检查 + 每日复盘 | 09:25 开盘检查 / 15:10 收盘复盘 |
| 订单监控 | 挂单价格监控与撤单重下 | 交易时间，每 `ORDER_MONITOR_INTERVAL` 秒 |

交易时间定义：周一至周五 9:15–11:30 和 13:00–15:00。

## 依赖

| 包 | 版本 | 用途 |
|----|------|------|
| `requests` | ≥ 2.28 | HTTP 请求 |
| `tenacity` | ≥ 8.2 | 指数退避重试 |
| `loguru` | ≥ 0.7 | 结构化日志 |
| `pandas` | ≥ 2.0 | 数据处理（K 线 DataFrame） |
| `numpy` | ≥ 1.24 | 数值计算 |
| `jieba` | ≥ 0.42 | 中文分词（新闻分析） |
| `python-dotenv` | ≥ 1.0 | 环境变量加载 |

## 免责声明

> **⚠️ 重要提示**
>
> 本系统仅供学习和研究用途，不构成任何投资建议。
> 所有交易信号和分析结论均为算法自动生成，可能存在误差和滞后。
> 股市有风险，投资需谨慎。使用本系统进行实盘交易所产生的一切盈亏
> 由使用者自行承担。
>
> 建议在实际使用前，先在模拟账户模式下充分验证策略有效性。