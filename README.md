# Coinbase Execution Research Lab

Public-safe portfolio version of a crypto execution research system. This repo focuses on paper-trading, backtesting, simulator logic, model controls, risk controls, and safety gates.

## What This Shows

- Python backtesting and signal evaluation
- Simulator-style order execution logic
- Fee, slippage, and fill modeling
- Portfolio risk and kill-switch controls
- Data quality checks for candles, quotes, news, and features
- Machine-learning calibration, thresholding, and model-risk notes
- Walk-forward validation and overfit controls

## Safety Boundary

This public repo intentionally excludes private `.env` files, API keys, wallet details, live exchange adapters, runtime databases, execution logs, and real account state. It is meant to demonstrate engineering structure and research discipline, not to run live trading from GitHub.

## Example Areas

- `cb_exec_bot/backtesting.py`: backtest and performance logic
- `cb_exec_bot/execution/`: simulator-oriented execution components
- `cb_exec_bot/risk/`: risk checks and stress scenarios
- `cb_exec_bot/safety/`: live-trading guardrails and permission gates
- `cb_exec_bot/ml/`: calibration, thresholds, model cards, and model risk
- `cb_exec_bot/validation/`: walk-forward and overfit prevention tools

## Portfolio Note

This project is published to show my ability to build structured Python systems with risk controls, testing, data validation, and AI-assisted development workflows.
