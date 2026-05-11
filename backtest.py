from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from pathlib import Path


INITIAL_CASH = 100_000.0
RISK_PER_TRADE = 0.01
STOP_LOSS = 0.08
LOT_SIZE = 100


@dataclass
class Bar:
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass
class Trade:
    entry_date: str
    exit_date: str
    entry_price: float
    exit_price: float
    shares: int
    pnl: float


def load_bars(csv_path: Path) -> list[Bar]:
    bars: list[Bar] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"date", "open", "high", "low", "close", "volume"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV missing columns: {', '.join(sorted(missing))}")

        for row in reader:
            bars.append(
                Bar(
                    date=row["date"],
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=int(float(row["volume"])),
                )
            )
    return bars


def moving_average(values: list[float], window: int) -> list[float | None]:
    result: list[float | None] = []
    rolling_sum = 0.0
    for index, value in enumerate(values):
        rolling_sum += value
        if index >= window:
            rolling_sum -= values[index - window]

        if index + 1 >= window:
            result.append(rolling_sum / window)
        else:
            result.append(None)
    return result


def max_drawdown(equity_curve: list[float]) -> float:
    peak = equity_curve[0]
    worst = 0.0
    for equity in equity_curve:
        peak = max(peak, equity)
        drawdown = (equity - peak) / peak
        worst = min(worst, drawdown)
    return abs(worst)


def round_to_lot(shares: int) -> int:
    return shares // LOT_SIZE * LOT_SIZE


def run_backtest(bars: list[Bar]) -> tuple[list[float], list[Trade]]:
    if len(bars) < 80:
        raise ValueError("Need at least 80 rows of daily bars.")

    closes = [bar.close for bar in bars]
    ma20 = moving_average(closes, 20)
    ma60 = moving_average(closes, 60)

    cash = INITIAL_CASH
    shares = 0
    entry_price = 0.0
    entry_date = ""
    stop_price = 0.0
    equity_curve: list[float] = []
    trades: list[Trade] = []

    for index, bar in enumerate(bars):
        market_value = shares * bar.close
        equity = cash + market_value
        equity_curve.append(equity)

        if ma20[index] is None or ma60[index] is None or index < 61:
            continue

        if shares > 0:
            should_stop = bar.close <= stop_price
            should_exit_trend = bar.close < ma20[index]
            if should_stop or should_exit_trend:
                exit_value = shares * bar.close
                cash += exit_value
                pnl = (bar.close - entry_price) * shares
                trades.append(
                    Trade(
                        entry_date=entry_date,
                        exit_date=bar.date,
                        entry_price=entry_price,
                        exit_price=bar.close,
                        shares=shares,
                        pnl=pnl,
                    )
                )
                shares = 0
                entry_price = 0.0
                stop_price = 0.0
                entry_date = ""
            continue

        highest_close_20 = max(closes[index - 20 : index])
        trend_ok = bar.close > ma20[index] and bar.close > ma60[index] and ma20[index] > ma60[index]
        breakout = bar.close > highest_close_20

        if trend_ok and breakout:
            stop_price = bar.close * (1 - STOP_LOSS)
            risk_cash = equity * RISK_PER_TRADE
            risk_per_share = bar.close - stop_price
            target_shares = round_to_lot(int(risk_cash / risk_per_share))
            affordable_shares = round_to_lot(int(cash / bar.close))
            shares = min(target_shares, affordable_shares)

            if shares > 0:
                entry_price = bar.close
                entry_date = bar.date
                cash -= shares * entry_price

    if shares > 0:
        last = bars[-1]
        cash += shares * last.close
        trades.append(
            Trade(
                entry_date=entry_date,
                exit_date=last.date,
                entry_price=entry_price,
                exit_price=last.close,
                shares=shares,
                pnl=(last.close - entry_price) * shares,
            )
        )
        equity_curve[-1] = cash

    return equity_curve, trades


def print_report(equity_curve: list[float], trades: list[Trade]) -> None:
    final_equity = equity_curve[-1]
    total_return = final_equity / INITIAL_CASH - 1
    wins = [trade for trade in trades if trade.pnl > 0]
    win_rate = len(wins) / len(trades) if trades else 0.0

    print("Backtest result")
    print(f"Initial cash : {INITIAL_CASH:,.2f}")
    print(f"Final equity : {final_equity:,.2f}")
    print(f"Total return : {total_return:.2%}")
    print(f"Max drawdown : {max_drawdown(equity_curve):.2%}")
    print(f"Trades       : {len(trades)}")
    print(f"Win rate     : {win_rate:.2%}")

    if trades:
        print("\nTrades")
        for trade in trades:
            print(
                f"{trade.entry_date} -> {trade.exit_date} | "
                f"{trade.entry_price:.2f} -> {trade.exit_price:.2f} | "
                f"{trade.shares} shares | PnL {trade.pnl:,.2f}"
            )


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python backtest.py data/sample_600000.csv")
        return 1

    csv_path = Path(sys.argv[1])
    bars = load_bars(csv_path)
    equity_curve, trades = run_backtest(bars)
    print_report(equity_curve, trades)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
