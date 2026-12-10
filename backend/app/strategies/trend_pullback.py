"""Buy the dip, but only in an uptrend. The trend is EMA 50 above EMA 200
with the price above the slow one; the dip is RSI falling under 40 and
turning back up through it. Mirrored for downtrends (RSI over 60 turning
down), which on spot just closes the holding and on perps opens a short.

It trades less than the others and never against the long trend, which is
where most of a crossover's losing trades come from.
"""

from __future__ import annotations

from app.tools.indicators import ema, rsi

from .base import Action, Signal, Strategy


class TrendPullback(Strategy):
    name = "trend_pullback"
    description = (
        "Solo opera a favor de la tendencia larga (EMA 50 frente a EMA 200): compra cuando el RSI(14) cae por "
        "debajo de 40 y vuelve a subir; en tendencia bajista vende cuando el RSI pasa de 60 y se gira."
    )

    def __init__(self, fast: int = 50, slow: int = 200, period: int = 14, dip: float = 40.0, rally: float = 60.0,
                 lookback: int = 3) -> None:
        self.fast, self.slow, self.period = fast, slow, period
        self.dip, self.rally, self.lookback = dip, rally, lookback
        self.min_candles = slow + lookback

    def evaluate(self, symbol: str, closes: list[float]) -> Signal:
        if len(closes) < self.min_candles:
            return self.hold(symbol, f"faltan velas: {len(closes)}/{self.min_candles}")

        fast, slow = ema(closes, self.fast)[-1], ema(closes, self.slow)[-1]
        recent = rsi(closes, self.period)[-self.lookback - 1:]
        if fast is None or slow is None or any(v is None for v in recent):
            return self.hold(symbol, "indicadores aún calentando")
        price, now = closes[-1], recent[-1]
        indicators = {f"ema_{self.fast}": fast, f"ema_{self.slow}": slow, f"rsi_{self.period}": now}
        # How far apart the two averages are: 2% reads as a trend at full confidence.
        confidence = min(1.0, abs(fast - slow) / slow * 50)

        if fast > slow and price > slow:
            if min(recent[:-1]) < self.dip <= now:
                return Signal(strategy=self.name, symbol=symbol, action=Action.BUY, confidence=confidence,
                              reason=f"tendencia alcista y RSI recuperando {self.dip:.0f} tras el retroceso",
                              indicators=indicators)
            return self.hold(symbol, "tendencia alcista, sin retroceso que comprar", **indicators)
        if fast < slow and price < slow:
            if max(recent[:-1]) > self.rally >= now:
                return Signal(strategy=self.name, symbol=symbol, action=Action.SELL, confidence=confidence,
                              reason=f"tendencia bajista y RSI perdiendo {self.rally:.0f} tras el rebote",
                              indicators=indicators)
            return self.hold(symbol, "tendencia bajista, sin rebote que vender", **indicators)
        return self.hold(symbol, "sin tendencia clara", **indicators)
