import argparse
import signal
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils.logger import log
from core.scheduler import scheduler
from config import WATCHLIST


def signal_handler(sig, frame):
    log.info("收到退出信号，正在停止系统...")
    scheduler.stop()
    sys.exit(0)


def main():
    parser = argparse.ArgumentParser(
        description="StockPro AI 自动化炒股系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python main.py                    # 启动自动化运行模式
  python main.py --sim              # 使用模拟账户交易
  python main.py --real             # 使用实盘交易（需配置东方财富账号）
  python main.py --once             # 执行一次全量检查后退出
  python main.py --once --mode scan # 执行一次盘中扫描
  python main.py --once --mode news # 执行一次新闻分析
  python main.py --once --mode review  # 执行每日复盘
  python main.py --once --mode order  # 执行订单监控
  python main.py --status           # 查看系统状态
        """,
    )
    parser.add_argument(
        "--once", action="store_true",
        help="执行一次后退出（不进入持续运行模式）",
    )
    parser.add_argument(
        "--mode", type=str, default="full",
        choices=["full", "scan", "news", "review", "risk", "order"],
        help="单次执行模式 (默认: full)",
    )
    parser.add_argument(
        "--status", action="store_true",
        help="查看当前系统状态",
    )
    parser.add_argument(
        "--trade", action="store_true",
        help="启用自动交易",
    )
    parser.add_argument(
        "--sim", action="store_true",
        help="使用模拟账户交易（默认）",
    )
    parser.add_argument(
        "--real", action="store_true",
        help="使用实盘交易（需配置东方财富账号）",
    )

    args = parser.parse_args()

    if args.trade:
        os.environ["TRADE_ENABLED"] = "true"

    if args.real:
        os.environ["TRADE_MODE"] = "real"
    elif args.sim:
        os.environ["TRADE_MODE"] = "simulated"

    if args.status:
        _print_status()
        return

    if args.once:
        _apply_runtime_overrides(args)
        scheduler.run_once(mode=args.mode)
        return

    _apply_runtime_overrides(args)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    log.info("StockPro AI 自动化炒股系统")
    log.info(f"自选股监控: {', '.join(WATCHLIST[:5])}... 共{len(WATCHLIST)}只")
    log.info("数据源: 东方财富 + 新浪财经")
    log.info("功能模块: 新闻解读 | 买卖信号 | 风险检测 | 自动交易 | 每日复盘")
    log.info("-" * 50)

    scheduler.start()

    try:
        signal.pause()
    except AttributeError:
        while scheduler.running:
            time.sleep(1)


def _apply_runtime_overrides(args):
    from trader.auto_trader import auto_trader
    from trader.broker_manager import broker_manager

    if args.trade:
        auto_trader.trade_enabled = True
        log.info("运行时覆盖: 自动交易已启用")

    if args.real:
        if broker_manager.switch_to_real():
            log.info("运行时覆盖: 已切换到实盘模式")
    elif args.sim:
        if broker_manager.switch_to_simulated():
            log.info("运行时覆盖: 已切换到模拟模式")


def _print_status():
    from trader.auto_trader import auto_trader
    from trader.broker_manager import broker_manager
    status = auto_trader.get_status()

    mode_label = "模拟账户" if status.get("trade_mode") == "simulated" else "实盘"
    mode_icon = "🧪" if status.get("trade_mode") == "simulated" else "🏦"

    print("\n" + "=" * 50)
    print("  StockPro AI 系统状态")
    print("=" * 50)
    print(f"  交易模式: {mode_icon} {mode_label} ({status.get('trade_mode', 'N/A')})")
    print(f"  自动交易: {'启用' if status['trade_enabled'] else '禁用'}")
    print(f"  交易连接: {'已连接' if status['connected'] else '未连接'}")

    acc = status.get("account")
    if acc:
        print(f"  总资产: {acc['total_assets']:.2f}")
        print(f"  可用资金: {acc['available_cash']:.2f}")
        print(f"  持仓市值: {acc['market_value']:.2f}")
        print(f"  总盈亏: {acc['total_profit_loss_pct']:.2%}")

    positions = status.get("positions", [])
    if positions:
        print(f"\n  持仓列表 ({len(positions)}只):")
        for p in positions:
            pl_color = "🔴" if p['profit_loss_pct'] < 0 else "🟢"
            print(f"    {pl_color} {p['name']}({p['code']}) "
                  f"成本:{p['cost_price']:.2f} 现价:{p['current_price']:.2f} "
                  f"盈亏:{p['profit_loss_pct']:.2%}")
    else:
        print("\n  持仓列表: 空仓")

    print("=" * 50 + "\n")


if __name__ == "__main__":
    main()
