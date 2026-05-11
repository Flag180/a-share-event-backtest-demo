from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path


INITIAL_EQUITY = 100_000.0
PROBE_WEIGHT = 0.20
CONFIRMED_TOTAL_WEIGHT = 0.60
MIN_ANCHOR_MOVE_PCT = 150.0
MIN_DAYS_AFTER_ANCHOR_PEAK = 15
MAX_DAYS_AFTER_ANCHOR_PEAK = 160
MIN_MARKET_ACTIVITY_COUNT = 40
MIN_GROUP_STRENGTH_SCORE = 0.60
CONFIRM_LEVEL = 4
DEFAULT_TARGET_MULTIPLE = 1.8


@dataclass
class EventSample:
    case_id: str
    event_date: str
    anchor_name: str
    anchor_code: str
    anchor_move_pct: float
    days_after_anchor_peak: int
    candidate_name: str
    candidate_code: str
    signal_type: str
    signal_passed: bool
    signal_price: float
    market_activity_count: int
    group_strength_score: float
    confirm_date: str
    confirm_level: int
    confirm_price: float
    peak_date: str
    peak_price: float
    exit_date: str
    exit_price: float
    fail_exit_date: str
    fail_exit_price: float
    target_multiple: float
    note: str


@dataclass
class TradeResult:
    case_id: str
    candidate_name: str
    event_date: str
    status: str
    entry_value: float
    exit_value: float
    pnl: float
    return_pct: float
    reason: str


def parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y"}


def parse_float(value: str, default: float = 0.0) -> float:
    value = value.strip()
    return float(value) if value else default


def parse_int(value: str, default: int = 0) -> int:
    value = value.strip()
    return int(float(value)) if value else default


def load_events(path: Path) -> list[EventSample]:
    events: list[EventSample] = []
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            events.append(
                EventSample(
                    case_id=row["case_id"],
                    event_date=row["event_date"],
                    anchor_name=row["anchor_name"],
                    anchor_code=row["anchor_code"],
                    anchor_move_pct=parse_float(row["anchor_move_pct"]),
                    days_after_anchor_peak=parse_int(row["days_after_anchor_peak"]),
                    candidate_name=row["candidate_name"],
                    candidate_code=row["candidate_code"],
                    signal_type=row["signal_type"],
                    signal_passed=parse_bool(row["signal_passed"]),
                    signal_price=parse_float(row["signal_price"]),
                    market_activity_count=parse_int(row["market_activity_count"]),
                    group_strength_score=parse_float(row["group_strength_score"]),
                    confirm_date=row["confirm_date"],
                    confirm_level=parse_int(row["confirm_level"]),
                    confirm_price=parse_float(row["confirm_price"]),
                    peak_date=row["peak_date"],
                    peak_price=parse_float(row["peak_price"]),
                    exit_date=row["exit_date"],
                    exit_price=parse_float(row["exit_price"]),
                    fail_exit_date=row["fail_exit_date"],
                    fail_exit_price=parse_float(row["fail_exit_price"]),
                    target_multiple=parse_float(row["target_multiple"], DEFAULT_TARGET_MULTIPLE),
                    note=row.get("note", ""),
                )
            )
    return events


def signal_filter(event: EventSample) -> tuple[bool, list[str]]:
    reasons: list[str] = []

    if event.anchor_move_pct < MIN_ANCHOR_MOVE_PCT:
        reasons.append("anchor move below threshold")
    if event.days_after_anchor_peak < MIN_DAYS_AFTER_ANCHOR_PEAK:
        reasons.append("event is too close to anchor peak")
    if event.days_after_anchor_peak > MAX_DAYS_AFTER_ANCHOR_PEAK:
        reasons.append("event is too late after anchor peak")
    if event.signal_type != "event_signal":
        reasons.append("unsupported signal type")
    if not event.signal_passed:
        reasons.append("event signal failed")
    if event.market_activity_count < MIN_MARKET_ACTIVITY_COUNT:
        reasons.append("market activity below threshold")
    if event.group_strength_score < MIN_GROUP_STRENGTH_SCORE:
        reasons.append("group strength below threshold")

    return len(reasons) == 0, reasons


def confirmed(event: EventSample) -> bool:
    return event.confirm_level >= CONFIRM_LEVEL and event.confirm_price > 0


def run_case(event: EventSample, equity: float) -> TradeResult:
    passed, reasons = signal_filter(event)
    if not passed:
        return TradeResult(
            case_id=event.case_id,
            candidate_name=event.candidate_name,
            event_date=event.event_date,
            status="filtered",
            entry_value=0.0,
            exit_value=0.0,
            pnl=0.0,
            return_pct=0.0,
            reason="; ".join(reasons),
        )

    probe_cash = equity * PROBE_WEIGHT
    probe_units = probe_cash / event.signal_price
    entry_value = probe_cash

    if not confirmed(event):
        exit_price = event.fail_exit_price or event.signal_price * 0.92
        exit_value = probe_units * exit_price
        pnl = exit_value - entry_value
        return TradeResult(
            case_id=event.case_id,
            candidate_name=event.candidate_name,
            event_date=event.event_date,
            status="failed_confirm",
            entry_value=entry_value,
            exit_value=exit_value,
            pnl=pnl,
            return_pct=pnl / entry_value,
            reason="signal passed but confirmation failed",
        )

    add_cash = equity * (CONFIRMED_TOTAL_WEIGHT - PROBE_WEIGHT)
    add_units = add_cash / event.confirm_price
    total_units = probe_units + add_units
    entry_value += add_cash
    average_cost = entry_value / total_units
    target_price = average_cost * event.target_multiple
    reached_target_zone = event.peak_price >= target_price

    if reached_target_zone:
        exit_price = event.exit_price
        exit_reason = "target zone reached; exit by event rule"
    else:
        exit_price = event.fail_exit_price or event.exit_price
        exit_reason = "confirmed but target zone was not reached"

    exit_value = total_units * exit_price
    pnl = exit_value - entry_value
    return TradeResult(
        case_id=event.case_id,
        candidate_name=event.candidate_name,
        event_date=event.event_date,
        status="completed" if reached_target_zone else "under_target",
        entry_value=entry_value,
        exit_value=exit_value,
        pnl=pnl,
        return_pct=pnl / entry_value,
        reason=exit_reason,
    )


def max_drawdown(equity_curve: list[float]) -> float:
    peak = equity_curve[0]
    worst = 0.0
    for equity in equity_curve:
        peak = max(peak, equity)
        drawdown = (equity - peak) / peak
        worst = min(worst, drawdown)
    return abs(worst)


def run_backtest(events: list[EventSample]) -> tuple[list[float], list[TradeResult]]:
    equity = INITIAL_EQUITY
    equity_curve = [equity]
    results: list[TradeResult] = []

    for event in events:
        result = run_case(event, equity)
        results.append(result)
        equity += result.pnl
        equity_curve.append(equity)

    return equity_curve, results


def print_report(equity_curve: list[float], results: list[TradeResult]) -> None:
    actionable = [result for result in results if result.entry_value > 0]
    winners = [result for result in actionable if result.pnl > 0]
    final_equity = equity_curve[-1]
    total_return = final_equity / INITIAL_EQUITY - 1

    print("Event-driven backtest demo")
    print(f"Initial equity : {INITIAL_EQUITY:,.2f}")
    print(f"Final equity   : {final_equity:,.2f}")
    print(f"Total return   : {total_return:.2%}")
    print(f"Max drawdown   : {max_drawdown(equity_curve):.2%}")
    print(f"Cases          : {len(results)}")
    print(f"Actionable     : {len(actionable)}")
    print(f"Win rate       : {len(winners) / len(actionable):.2%}" if actionable else "Win rate       : 0.00%")

    print("\nCase results")
    for result in results:
        print(
            f"{result.event_date} | {result.candidate_name} | {result.status} | "
            f"PnL {result.pnl:,.2f} | return {result.return_pct:.2%} | {result.reason}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Backtest generic event samples.")
    parser.add_argument(
        "events_csv",
        nargs="?",
        default="data/sample_cycle_events.csv",
        help="CSV file containing event samples.",
    )
    args = parser.parse_args()

    events = load_events(Path(args.events_csv))
    equity_curve, results = run_backtest(events)
    print_report(equity_curve, results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
