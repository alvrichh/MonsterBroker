"""MACD crossover: buy when the MACD line crosses above its signal line,
sell when it crosses below. Slower to turn than the SMA cross, so it gets
whipsawed less in a sideways market and arrives later to a real move.

Like the SMA cross, the cross is looked for in the last few candles: the
agent ticks once per candle at best.
"""

from __future__ import annotations

from itertools import pairwise

from app.tools.indicators import macd

from .base import Action, Signal, Strategy


class MacdCross(Strategy):
    name = "macd_cross"
    description = (
        "Compra cuando el MACD (12, 26) cruza por encima de su señal (9) en las últimas 3 velas; "
        "vende en el cruce contrario. Más lenta que el cruce de medias y con menos señales falsas en lateral."
    )

    def __init__(self, fast: int = 12, slow: int = 26, signal: int = 9, lookback: int = 3) -> None:
        self.fast, self.slow, self.signal, self.lookback = fast, slow, signal, lookback
        self.min_candles = slow + signal + lookback

    def evaluate(self, symbol: str, closes: list[float]) -> Signal:
        if len(closes) < self.min_candles:
            return self.hold(symbol, f"faltan velas: {len(closes)}/{self.min_candles}")

        line, signal_line, hist = macd(closes, self.fast, self.slow, self.signal)
        window = hist[-self.lookback - 1:]
        if any(v is None for v in window):
            return self.hold(symbol, "MACD aún calentando")
        indicators = {"macd": line[-1], "macd_signal": signal_line[-1], "macd_hist": hist[-1]}
        # Histogram as a share of price: 0.2% reads as full confidence.
        confidence = min(1.0, abs(window[-1]) / closes[-1] * 500)

        cross = Action.HOLD
        for prev, now in pairwise(window):
            if prev <= 0 < now:
                cross = Action.BUY
            elif prev >= 0 > now:
                cross = Action.SELL
        if cross == Action.BUY and window[-1] > 0:
            return Signal(strategy=self.name, symbol=symbol, action=cross, confidence=confidence,
                          reason="MACD cruza por encima de su señal", indicators=indicators)
        if cross == Action.SELL and window[-1] < 0:
            return Signal(strategy=self.name, symbol=symbol, action=cross, confidence=confidence,
                          reason="MACD cruza por debajo de su señal", indicators=indicators)
        side = "por encima" if window[-1] > 0 else "por debajo"
        return self.hold(symbol, f"sin cruce reciente, MACD {side} de su señal", **indicators)
