"""Channel breakout (Donchian, the Turtles' rule): buy a close above the
highest close of the last N candles, sell a close below the lowest of the
last M. It buys strength and sells weakness: many small losses in a range,
and the big trends pay for them. Works on closes, like every strategy here.
"""

from __future__ import annotations

from .base import Action, Signal, Strategy


class DonchianBreakout(Strategy):
    name = "donchian_breakout"
    description = (
        "Compra cuando el cierre supera el máximo de las 20 velas anteriores; vende cuando pierde el mínimo "
        "de las 10 anteriores. Sigue tendencias: muchas pérdidas pequeñas en lateral, pocas ganancias grandes."
    )

    def __init__(self, entry: int = 20, exit: int = 10) -> None:
        self.entry, self.exit = entry, exit
        self.min_candles = max(entry, exit) + 1

    def evaluate(self, symbol: str, closes: list[float]) -> Signal:
        if len(closes) < self.min_candles:
            return self.hold(symbol, f"faltan velas: {len(closes)}/{self.min_candles}")

        price = closes[-1]
        top = max(closes[-self.entry - 1:-1])
        bottom = min(closes[-self.exit - 1:-1])
        indicators = {f"max_{self.entry}": top, f"min_{self.exit}": bottom}
        if price > top:
            # 1% through the channel reads as full confidence.
            return Signal(strategy=self.name, symbol=symbol, action=Action.BUY,
                          confidence=min(1.0, (price - top) / top * 100),
                          reason=f"cierre por encima del máximo de {self.entry} velas", indicators=indicators)
        if price < bottom:
            return Signal(strategy=self.name, symbol=symbol, action=Action.SELL,
                          confidence=min(1.0, (bottom - price) / bottom * 100),
                          reason=f"cierre por debajo del mínimo de {self.exit} velas", indicators=indicators)
        return self.hold(symbol, "dentro del canal", **indicators)
