# A-share Event Backtest Demo

一个用于展示 A 股交易规则化能力的轻量级 Python 项目。

项目重点不是包装收益，也不是预测市场，而是把主观复盘中的若干事件条件转成结构化数据，再用代码做过滤、确认、仓位、退出和结果统计。

公开版本只保留通用事件回测框架，样例数据已做脱敏处理，不包含完整实盘策略细节。

## 脚本

- `cycle_backtest.py`：事件驱动回测，用于展示事件样本、确认逻辑和仓位模拟。
- `backtest.py`：普通日线趋势回测，用于展示基础 OHLC 回测能力。

## 事件回测口径

这套脚本把一条主观复盘逻辑拆成通用的事件处理流程：

1. 先判断参考对象是否满足前置条件。
2. 再判断事件日的市场活跃度和分组强度。
3. 事件通过后先使用较小仓位试错。
4. 后续达到确认条件后提高目标仓位。
5. 如果不能确认，按试错失败处理。
6. 确认后按照目标区间或退出规则结束交易。
7. 输出资金曲线、最大回撤、交易次数和胜率。

## 运行方法

```bash
python cycle_backtest.py
```

也可以指定事件样本：

```bash
python cycle_backtest.py data/sample_cycle_events.csv
```

## 事件数据格式

`cycle_backtest.py` 使用事件表，而不是单只股票日线。这样更适合表达人工复盘中常见的“事件出现、后续确认、失败处理、退出统计”流程。

核心字段包括：

```csv
event_date,anchor_move_pct,candidate_name,signal_type,signal_passed,market_activity_count,group_strength_score,confirm_level,signal_price,confirm_price,peak_price,exit_price
```

样例数据在 `data/sample_cycle_events.csv`。样例只用于展示代码结构和回测口径，不代表完整历史数据，也不构成收益证明。

## 普通趋势回测数据格式

CSV 文件需要包含以下字段：

```csv
date,open,high,low,close,volume
2024-01-02,10.00,10.30,9.90,10.20,1200000
```

## 使用方法

```bash
python backtest.py data/sample_600000.csv
```

## 策略说明

开仓条件：

- 收盘价站上 20 日和 60 日均线
- 20 日均线高于 60 日均线
- 收盘价突破过去 20 日最高收盘价

仓位控制：

- 单笔交易最多承担账户权益的 1% 风险
- 根据入场价和止损价计算买入股数
- A 股按 100 股一手取整

离场条件：

- 触发 8% 固定止损
- 收盘价跌破 20 日均线

## 说明

本项目只用于学习和展示，不构成投资建议。回测结果会受样本数量、数据质量、复权、手续费、滑点、停牌、涨跌停、除权除息、主观事件标注等因素影响，不能代表实盘收益。
