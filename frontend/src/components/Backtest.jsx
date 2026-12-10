import { useEffect, useState } from 'react';
import { useI18n } from '../i18n/I18nContext.jsx';
import { api } from '../lib/api.js';
import { percent, shortDate } from '../lib/format.js';
import Notice from './Notice.jsx';

const share = (x) => (x === null || x === undefined ? '—' : `${Math.round(x * 100)} %`);
const fixed = (x, suffix = '') => (x === null || x === undefined ? '—' : `${x.toFixed(2)}${suffix}`);

// Every strategy over the last candles of one coin, with the bot's own stops
// and sizing, next to buying and holding. History, not a forecast.
export default function Backtest({ symbols, current }) {
  const { t } = useI18n();
  const [symbol, setSymbol] = useState(symbols[0]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!symbols.includes(symbol)) setSymbol(symbols[0]);
  }, [symbols, symbol]);

  const run = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult(await api.bot.backtest(symbol));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card tm">
      <h2>{t('bt.title')}</h2>
      <p className="muted">{t('bt.lead')}</p>
      <form className="tm__controls bt__controls" onSubmit={run}>
        <label className="field">
          <span>{t('common.symbol')}</span>
          <select className="input" value={symbol} onChange={(e) => setSymbol(e.target.value)}>
            {symbols.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <button type="submit" className="btn btn--primary btn--sm" disabled={busy || !symbol}>{busy ? t('bt.running') : t('bt.run')}</button>
      </form>
      <Notice tone="error">{error}</Notice>

      {result && (
        <div className="tm__result" aria-live="polite">
          <p className="tm__line">
            {t('bt.summary', {
              symbol: result.symbol, candles: result.candles, timeframe: result.timeframe,
              from: shortDate(new Date(result.start).toISOString()), to: shortDate(new Date(result.end).toISOString()),
              hold: percent(result.hold_return * 100, 1),
            })}
          </p>
          <div className="table-scroll">
            <table className="table bt__table">
              <thead>
                <tr><th>{t('bot.strategy')}</th><th>{t('bt.return')}</th><th>{t('bt.vsHold')}</th><th>{t('bt.curve')}</th><th>{t('bt.trades')}</th><th>{t('perf.winRate')}</th><th>{t('perf.avgR')}</th><th>{t('perf.profitFactor')}</th><th>{t('perf.maxDrawdown')}</th></tr>
              </thead>
              <tbody>
                {result.rows.map((row) => (
                  <tr key={row.strategy} className={row.strategy === current ? 'bt__row--current' : undefined}>
                    <td title={row.description}>{row.strategy}{row.strategy === current && <span className="badge bt__badge">{t('bt.inUse')}</span>}</td>
                    <td className={`mono ${row.trades === 0 ? 'muted' : row.total_return >= 0 ? 'up' : 'down'}`}>{percent(row.total_return * 100, 1)}</td>
                    <td className="mono">{row.trades ? percent((row.total_return - result.hold_return) * 100, 1) : '—'}</td>
                    <td><Spark values={row.equity} /></td>
                    <td className="mono">{row.trades}</td>
                    <td className="mono">{share(row.win_rate)}</td>
                    <td className="mono">{fixed(row.avg_r, 'R')}</td>
                    <td className="mono">{fixed(row.profit_factor)}</td>
                    <td className="mono">{row.max_drawdown ? `-${(row.max_drawdown * 100).toFixed(1)} %` : '0 %'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <small className="muted">
            {t('bt.fine', {
              stop: result.stop_atr > 0 ? `${result.stop_atr} ATR` : t('bot.off'),
              target: result.stop_atr > 0 ? `${result.target_r}R` : t('bot.off'),
              trailing: t(result.trailing_stop ? 'bt.on' : 'bot.off'),
              fee: (result.fee * 100).toFixed(2),
            })}
          </small>
        </div>
      )}
    </section>
  );
}

// The strategy's equity over the test, as a bare line (decorative: the
// numbers are in the row).
function Spark({ values }) {
  const W = 120;
  const H = 28;
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const points = values.map((v, i) => `${(i / (values.length - 1 || 1)) * W},${2 + (1 - (v - lo) / (hi - lo || 1)) * (H - 4)}`).join(' ');
  return <svg className="bt__spark" viewBox={`0 0 ${W} ${H}`} aria-hidden="true"><polyline points={points} /></svg>;
}
