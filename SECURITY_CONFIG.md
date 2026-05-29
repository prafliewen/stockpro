# 安全配置说明

## 环境变量配置

### 实盘交易安全确认
```bash
# 必须设置为 true 才能启用实盘交易
# 默认值：false (模拟模式)
export REAL_TRADING_CONFIRMED=false
```

### 交易金额限制
```bash
# 实盘交易单笔最大金额（元）
# 默认值：50000
export MAX_REAL_TRADE_AMOUNT=50000

# 实盘交易需要人工确认的最小金额阈值（元）
# 默认值：10000
export MANUAL_CONFIRM_THRESHOLD=10000
```

### 交易频率限制
```bash
# 实盘交易每日最大交易次数
# 默认值：10
export MAX_REAL_TRADES_PER_DAY=10
```

### 券商账号配置（敏感信息）
```bash
# 重要：不要将这些信息硬编码在代码中！
# 必须通过环境变量或 .env 文件设置
export EASTMONEY_ACCOUNT=your_account
export EASTMONEY_PASSWORD=your_password
```

## 安全功能说明

### 1. 实盘交易确认机制
- 系统启动时检查 `REAL_TRADING_CONFIRMED` 环境变量
- 未确认为 `true` 时，自动降级为模拟模式
- 切换到实盘模式时需要二次确认

### 2. 交易金额限制
- 单笔交易超过 `MAX_REAL_TRADE_AMOUNT` 将被拒绝
- 交易金额超过 `MANUAL_CONFIRM_THRESHOLD` 会记录警告日志

### 3. 交易频率限制
- 每日交易次数达到 `MAX_REAL_TRADES_PER_DAY` 后停止交易
- 计数器可通过 `broker_manager.reset_daily_trade_count()` 重置

### 4. 日志脱敏
- 敏感关键词（密码、账号等）会被识别
- 账号信息在日志中显示为脱敏格式（如：te***78）

## 使用示例

### 启动模拟交易（默认安全模式）
```bash
python main.py
```

### 启用实盘交易（需确认风险）
```bash
export REAL_TRADING_CONFIRMED=true
export EASTMONEY_ACCOUNT=your_account
export EASTMONEY_PASSWORD=your_password
export MAX_REAL_TRADE_AMOUNT=50000
python main.py
```

### 调整安全参数
```bash
# 降低单笔交易限额为 10000 元
export MAX_REAL_TRADE_AMOUNT=10000

# 降低大额交易警告阈值为 5000 元
export MANUAL_CONFIRM_THRESHOLD=5000

# 减少每日交易次数为 5 次
export MAX_REAL_TRADES_PER_DAY=5
```

## 安全检查清单

在使用实盘交易前，请确认：

- [ ] 已设置 `REAL_TRADING_CONFIRMED=true`
- [ ] 已通过环境变量配置账号密码（非硬编码）
- [ ] 已设置合理的 `MAX_REAL_TRADE_AMOUNT`
- [ ] 已设置合理的 `MAX_REAL_TRADES_PER_DAY`
- [ ] 已了解 `MANUAL_CONFIRM_THRESHOLD` 的警告机制
- [ ] 已在测试环境充分验证策略

## 注意事项

⚠️ **重要警告**：
1. 本系统涉及真实资金交易，使用前请充分了解风险
2. 建议先在模拟模式下充分测试
3. 不要将账号密码硬编码在代码中
4. 定期检查和更新安全配置参数
5. 生产环境请使用密钥管理服务存储敏感信息
