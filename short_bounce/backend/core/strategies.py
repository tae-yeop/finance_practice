"""
Strategy abstractions and registry
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, Any, Callable, Optional, List


@dataclass
class Strategy:
    """A backtestable strategy with default parameters and an apply hook.

    name: unique id, label: human-friendly name, params: default param dict.
    apply: function that takes a parameter dict and returns a dict usable by engine.
    """
    name: str
    label: str
    description: str = ""
    params: Dict[str, Any] = field(default_factory=dict)
    apply: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None


class StrategyRegistry:
    _reg: Dict[str, Strategy] = {}

    @classmethod
    def register(cls, strat: Strategy) -> None:
        cls._reg[strat.name] = strat

    @classmethod
    def get(cls, name: str) -> Optional[Strategy]:
        return cls._reg.get(name)

    @classmethod
    def list(cls) -> List[Dict[str, Any]]:
        return [
            {
                "name": s.name,
                "label": s.label,
                "description": s.description,
                "params": s.params,
            }
            for s in cls._reg.values()
        ]


# Concrete strategy based on current bounce rules
def _bounce_apply(user_params: Dict[str, Any]) -> Dict[str, Any]:
    """Return engine kwargs merging defaults with overrides."""
    return {**BounceRSI2.params, **(user_params or {})}


BounceRSI2 = Strategy(
    name="bounce_rsi2",
    label="Bounce RSI(2) with ATR/Bollinger Stability",
    description=(
        "RSI(2) oversold bounce with volume spike and volatility stability filters. "
        "Exits by RSI>=80 and/or time or ATR-based TP/SL."
    ),
    params={
        "rsi_period": 2,
        "rsi_oversold": 10.0,
        "rsi_exit": 80.0,
        "vol_mult": 1.8,
        "atr_period": 14,
        "atr_proxy_window": 5,
        "atr_stability_band": 0.05,
        "exit_mode": "hybrid",
        "hold_days": 2,
        "tp_atr": 1.5,
        "sl_atr": 1.0,
        "fees_bps": 1.0,
        "slip_bps": 5.0,
        "min_price": 2.0,
        "min_dollar_vol_mn": 5.0,
    },
    apply=_bounce_apply,
)


# Register defaults
StrategyRegistry.register(BounceRSI2)
