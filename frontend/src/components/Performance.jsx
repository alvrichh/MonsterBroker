import { useEffect, useState } from 'react';
import { usePolling } from '../hooks/usePolling.js';
import { useI18n } from '../i18n/I18nContext.jsx';
import { api } from '../lib/api.js';
import { baseOf, dateTime, money, percent } from '../lib/format.js';
import Notice from './Notice.jsx';
import StatCard from './StatCard.jsx';

const share = (x) => (x === null || x === undefined ? '—' : `${Math.round(x * 100)} %`);
const fixed = (x, suffix = '') => (x === null || x === undefined ? '—' : `${x.toFixed(2)}${suffix}`);
const signedMoney = (x) => (x === null || x === undefined ? '—' : `${x > 0 ? '+' : ''}${money(x, { digits: 2 })}`);

// The bot's record since the last reset: the equity curve next to holding the
// benchmark, and what its closed trades add up to. `stamp` changes when the
// bot ticks, so the panel refetches.
export default function Performance({ stamp, benchmark }) {
  const { t } = useI18n();
  const perf = usePolling(() => api.bot.performance(), 0, [stamp]);
  const p = perf.data;

  return (
    <section className="card perf">
      <h2>{t('perf.title')}</h2>
      <p className="muted">{t('perf.lead')}</p>
      {perf.error && <Notice tone="error">{perf.error.message}</Notice>}
      {p && (
        <>
          <EquityChart points={p.equity} start={p.starting_equity} coin={benchmark ? baseOf(benchmark.symbol) : null} />
          <div className="stats perf__stats">
            <StatCard label={t('perf.closed')} value={p.closed} hint={t('perf.winsLosses', { wins: p.wins, losses: p.losses })} />
            <StatCard label={t('perf.winRate')} value={share(p.win_rate)} />
            <StatCard label={t('perf.totalPnl')} value={signedMoney(p.total_pnl)} tone={p.total_pnl > 0 ? 'up' : p.total_pnl < 0 ? 'down' : undefined} />
            <StatCard label={t('perf.avgR')} value={fixed(p.avg_r, 'R')} hint={t('perf.avgRHint')} />
            <StatCard label={t('perf.profitFactor')} value={fixed(p.profit_factor)} hint={t('perf.profitFactorHint')} />
            <StatCard label={t('perf.maxDrawdown')} value={p.max_drawdown ? `-${(p.max_drawdown * 100).toFixed(1)} %` : '0 %'} hint={t('perf.maxDrawdownHint')} />
            <StatCard
              label={t('perf.streak')}
              value={p.streak === 0 ? '—' : t(p.streak > 0 ? 'perf.streakWins' : 'perf.streakLosses', { n: Math.abs(p.streak) })}
              hint={p.closed ? t('perf.bestWorst', { best: signedMoney(p.best), worst: signedMoney(p.worst) }) : undefined}
            />
          </div>
          {p.closed === 0 ? <p className="muted">{t('perf.noClosed')}</p> : (
            <div className="table-scroll">
              <table className="table">
                <thead><tr><th>{t('common.symbol')}</th><th>{t('perf.closed')}</th><th>{t('perf.winRate')}</th><th>{t('bot.pnl')}</th></tr></thead>
                <tbody>
                  {Object.entries(p.by_symbol).sort((a, b) => b[1].pnl - a[1].pnl).map(([symbol, row]) => (
                    <tr key={symbol}>
                      <td>{symbol}</td>
                      <td className="mono">{row.trades}</td>
                      <td className="mono">{share(row.trades ? row.wins / row.trades : null)}</td>
                      <td className={`mono ${row.pnl >= 0 ? 'up' : 'down'}`}>{signedMoney(row.pnl)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}

// Equity of the bot and of holding the benchmark, both in USDT on one axis.
function EquityChart({ points, start, coin }) {
  const { t } = useI18n();
  const [hover, setHover] = useState(null);
  useEffect(() => setHover(null), [points.length]);

  if (points.length < 2) return <p className="perf__empty muted">{t('perf.noCurve')}</p>;

  const W = 600;
  const H = 180;
  const pad = 8;
  const hold = points.map((q) => q.benchmark);
  const hasHold = hold.some((v) => v !== null && v !== undefined);
  const all = points.map((q) => q.equity).concat(hold.filter((v) => v !== null && v !== undefined), start);
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const x = (i) => pad + (i / (points.length - 1)) * (W - 2 * pad);
  const y = (v) => pad + (1 - (v - lo) / (hi - lo || 1)) * (H - 2 * pad);
  const line = (pick) => points.map((q, i) => (pick(q) === null || pick(q) === undefined ? null : `${x(i)},${y(pick(q))}`)).filter(Boolean).join(' ');
  const last = points[points.length - 1];
  const shown = hover === null ? last : points[hover];
  const change = (v) => (v === null || v === undefined ? '—' : percent((v / start - 1) * 100));

  const move = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (event.clientX - box.left) / box.width));
    setHover(Math.round(ratio * (points.length - 1)));
  };

  return (
    <figure className="perf__chart">
      <ul className="tm__legend">
        <li><span className="tm__swatch perf__swatch--bot" aria-hidden="true" />{t('vs.bot')} <strong className="mono">{money(shown.equity, { digits: 2 })}</strong> <span className="mono muted">{change(shown.equity)}</span></li>
        {hasHold && <li><span className="tm__swatch perf__swatch--hold" aria-hidden="true" />{coin ? t('vs.hodl', { coin }) : t('perf.hold')} <strong className="mono">{money(shown.benchmark, { digits: 2 })}</strong> <span className="mono muted">{change(shown.benchmark)}</span></li>}
        <li className="muted">{dateTime(shown.time)}</li>
      </ul>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={t('perf.chartLabel', { bot: change(last.equity), hold: change(last.benchmark) })}
        onPointerMove={move}
        onPointerDown={move}
        onPointerLeave={() => setHover(null)}
      >
        <line className="perf__base" x1={pad} x2={W - pad} y1={y(start)} y2={y(start)} />
        {hasHold && <polyline className="perf__line perf__line--hold" points={line((q) => q.benchmark)} />}
        <polyline className="perf__line perf__line--bot" points={line((q) => q.equity)} />
        {hover !== null && <line className="perf__cross" x1={x(hover)} x2={x(hover)} y1={pad} y2={H - pad} />}
      </svg>
      <figcaption className="muted">{t('perf.chartNote', { start: money(start, { digits: 0 }) })}</figcaption>
    </figure>
  );
}
