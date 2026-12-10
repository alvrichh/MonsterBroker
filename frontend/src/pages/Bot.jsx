import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import Backtest from '../components/Backtest.jsx';
import BotVsHodl from '../components/BotVsHodl.jsx';
import Notice from '../components/Notice.jsx';
import Performance from '../components/Performance.jsx';
import RangeField from '../components/RangeField.jsx';
import StatCard from '../components/StatCard.jsx';
import TimeMachine from '../components/TimeMachine.jsx';
import { PlayIcon, RefreshIcon } from '../components/icons.jsx';
import Loading from '../components/Loading.jsx';
import { TIMEFRAMES } from '../data/coins.js';
import { usePolling } from '../hooks/usePolling.js';
import SignInGate from '../components/SignInGate.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { useI18n } from '../i18n/I18nContext.jsx';
import { api } from '../lib/api.js';
import { amount, dateTime, money, percent } from '../lib/format.js';

const asPercent = (fraction) => `${Math.round(Number(fraction) * 100)} %`;
const asFinePercent = (fraction) => `${(Number(fraction) * 100).toFixed(1)} %`;

export default function Bot() {
  const { t } = useI18n();
  // visitors watch; only signed-in users can tick, configure or reset the shared bot
  const { user } = useAuth();
  const canDrive = Boolean(user);
  const status = usePolling(() => api.bot.status(), 0);
  const strategies = usePolling(() => api.bot.strategies(), 0);
  const [form, setForm] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (status.data && !form) {
      const c = status.data.config;
      setForm({ ...c, symbols: c.symbols.join(', ') });
    }
  }, [status.data, form]);

  const run = async (action) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const result = await action();
      await status.refresh();
      return result;
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
    return null;
  };

  const tick = async () => {
    const result = await run(() => api.bot.tick());
    if (!result) return;
    let text = t('bot.tickResult', { decisions: result.decisions.length, trades: result.trades.length });
    if (result.errors.length) text += ` ${t('bot.tickErrors')} ${result.errors.join('; ')}`;
    setMessage(text);
  };

  const reset = async () => {
    if (!window.confirm(t('bot.resetConfirm'))) return;
    await run(() => api.bot.reset());
    setForm(null);
  };

  const save = async (event) => {
    event.preventDefault();
    const body = {
      ...form,
      symbols: form.symbols.split(',').map((s) => s.trim().toUpperCase()).filter(Boolean),
      trade_fraction: Number(form.trade_fraction),
      min_confidence: Number(form.min_confidence),
      leverage: Number(form.leverage),
      stop_atr: Number(form.stop_atr),
      target_r: Number(form.target_r),
      risk_per_trade: Number(form.risk_per_trade),
      daily_loss_limit: Number(form.daily_loss_limit),
      max_entries_per_day: Number(form.max_entries_per_day),
    };
    const result = await run(() => api.bot.config(body));
    if (result) setMessage(t('bot.saved'));
  };

  const s = status.data;

  return (
    <div className="wrap">
      <header className="page__head">
        <h1>{t('bot.title')}</h1>
        <p>{t('bot.lead')}</p>
      </header>

      {status.error && <Notice tone="error" onRetry={status.refresh} retryLabel={t('common.retry')}>{status.error.message}</Notice>}
      {!s && !status.error && <Loading />}

      {s && (
        <>
          <div className="stats">
            <StatCard label={t('bot.equity')} value={`${money(s.equity, { digits: 2 })} USDT`} tone="accent" />
            <StatCard label={t('bot.cash')} value={`${money(s.portfolio.cash, { digits: 2 })} USDT`} />
            <StatCard label={t('bot.positions')} value={Object.keys(s.portfolio.positions).length + Object.keys(s.perp_positions || {}).length} />
            <StatCard label={t('bot.ticks')} value={s.ticks} hint={`${t('bot.lastTick')}: ${s.last_tick ? dateTime(s.last_tick) : t('bot.never')}`} />
            <StatCard label={t('bot.mode')} value={t('bot.paper')} hint={`${s.market === 'perp' ? `${t('bot.perp')} ${s.config.leverage}x` : 'spot'} · ${s.llm_review_available ? 'Claude ✓' : 'Claude —'}`} />
          </div>

          <BotVsHodl status={s} />
          <Performance stamp={`${s.ticks}-${s.portfolio.trades.length}`} benchmark={s.benchmark} />

          {canDrive ? (
            <div className="actions">
              <button type="button" className="btn btn--primary" onClick={tick} disabled={busy}>
                <PlayIcon /> {busy ? t('bot.running') : t('bot.run')}
              </button>
              <button type="button" className="btn btn--ghost" onClick={reset} disabled={busy}><RefreshIcon /> {t('bot.reset')}</button>
            </div>
          ) : (
            <div className="spectator card">
              <span className="pulse__dot" aria-hidden="true" />
              <p>{t('bot.spectator')}</p>
              <div className="spectator__actions">
                <Link to="/login" state={{ from: '/bot' }} className="btn btn--primary btn--sm">{t('nav.login')}</Link>
                <Link to="/register" state={{ from: '/bot' }} className="btn btn--ghost btn--sm">{t('nav.register')}</Link>
              </div>
            </div>
          )}
          <Notice tone="error">{error}</Notice>
          <Notice tone="ok">{message}</Notice>

          <div className="bot-grid">
            <form className="card form" onSubmit={save}>
              <h2>{t('bot.config')}</h2>
              {form && (
                // visitors see the settings, locked
                <fieldset className="form__fieldset" disabled={!canDrive}>
                  <label className="field">
                    <span>{t('bot.strategy')}</span>
                    <select className="input" value={form.strategy} onChange={(e) => setForm({ ...form, strategy: e.target.value })}>
                      {(strategies.data || []).map((st) => <option key={st.name} value={st.name}>{st.name}</option>)}
                    </select>
                    <small>{strategies.data?.find((st) => st.name === form.strategy)?.description}</small>
                  </label>
                  <label className="field">
                    <span>{t('bot.symbols')}</span>
                    <input className="input" value={form.symbols} onChange={(e) => setForm({ ...form, symbols: e.target.value })} />
                  </label>
                  <div className="field-row">
                    <label className="field">
                      <span>{t('bot.timeframe')}</span>
                      <select className="input" value={form.timeframe} onChange={(e) => setForm({ ...form, timeframe: e.target.value })}>
                        {TIMEFRAMES.map((tf) => <option key={tf} value={tf}>{tf}</option>)}
                      </select>
                    </label>
                    <label className="field">
                      <span>{t('bot.market')}</span>
                      <select className="input" value={form.market} onChange={(e) => setForm({ ...form, market: e.target.value })}>
                        <option value="spot">{t('bot.market.spot')}</option>
                        <option value="perp">{t('bot.market.perp')}</option>
                      </select>
                    </label>
                  </div>
                  <div className="range-group">
                    <RangeField
                      label={t('bot.fraction')}
                      hint={t('bot.fractionHint')}
                      min={0.05}
                      max={1}
                      step={0.05}
                      value={form.trade_fraction}
                      format={asPercent}
                      onChange={(v) => setForm({ ...form, trade_fraction: v })}
                    />
                    <RangeField
                      label={t('bot.minConfidence')}
                      hint={t('bot.minConfidenceHint')}
                      min={0}
                      max={1}
                      step={0.05}
                      value={form.min_confidence}
                      format={asPercent}
                      onChange={(v) => setForm({ ...form, min_confidence: v })}
                    />
                    {form.market === 'perp' && (
                      <RangeField
                        label={t('bot.leverage')}
                        hint={t('bot.leverageHint')}
                        min={1}
                        max={20}
                        step={1}
                        value={form.leverage}
                        format={(v) => `${Math.round(Number(v))}x`}
                        onChange={(v) => setForm({ ...form, leverage: v })}
                      />
                    )}
                  </div>
                  <h3 className="form__sub">{t('bot.risk')}</h3>
                  <div className="range-group">
                    <RangeField
                      label={t('bot.stopAtr')}
                      hint={t('bot.stopAtrHint')}
                      min={0}
                      max={5}
                      step={0.5}
                      value={form.stop_atr}
                      format={(v) => (Number(v) === 0 ? t('bot.off') : `${Number(v)} ATR`)}
                      onChange={(v) => setForm({ ...form, stop_atr: v })}
                    />
                    {Number(form.stop_atr) > 0 && (
                      <>
                        <RangeField
                          label={t('bot.targetR')}
                          hint={t('bot.targetRHint')}
                          min={0.5}
                          max={5}
                          step={0.5}
                          value={form.target_r}
                          format={(v) => `${Number(v)}R`}
                          onChange={(v) => setForm({ ...form, target_r: v })}
                        />
                        <RangeField
                          label={t('bot.riskPerTrade')}
                          hint={t('bot.riskPerTradeHint')}
                          min={0.001}
                          max={0.05}
                          step={0.001}
                          value={form.risk_per_trade}
                          format={asFinePercent}
                          onChange={(v) => setForm({ ...form, risk_per_trade: v })}
                        />
                        <label className="check">
                          <input type="checkbox" checked={Boolean(form.trailing_stop)} onChange={(e) => setForm({ ...form, trailing_stop: e.target.checked })} />
                          <span>{t('bot.trailing')}</span>
                        </label>
                      </>
                    )}
                    <RangeField
                      label={t('bot.dailyLoss')}
                      hint={t('bot.dailyLossHint')}
                      min={0}
                      max={0.2}
                      step={0.01}
                      value={form.daily_loss_limit}
                      format={(v) => (Number(v) === 0 ? t('bot.off') : asPercent(v))}
                      onChange={(v) => setForm({ ...form, daily_loss_limit: v })}
                    />
                    <RangeField
                      label={t('bot.maxEntries')}
                      hint={t('bot.maxEntriesHint')}
                      min={0}
                      max={20}
                      step={1}
                      value={form.max_entries_per_day}
                      format={(v) => (Number(v) === 0 ? t('bot.off') : String(Number(v)))}
                      onChange={(v) => setForm({ ...form, max_entries_per_day: v })}
                    />
                  </div>
                  {form.market === 'perp' && (
                    <>
                      <label className="check">
                        <input type="checkbox" checked={form.allow_shorts} onChange={(e) => setForm({ ...form, allow_shorts: e.target.checked })} />
                        <span>{t('bot.allowShorts')}</span>
                      </label>
                      <small className="muted">{t('bot.perpNote')}</small>
                    </>
                  )}
                  <label className="check">
                    <input type="checkbox" checked={Boolean(form.auto)} onChange={(e) => setForm({ ...form, auto: e.target.checked })} />
                    <span>{t('bot.auto')}</span>
                  </label>
                  <small className="muted">{t('bot.autoHint')}</small>
                  <label className="check">
                    <input type="checkbox" checked={form.use_llm_review} onChange={(e) => setForm({ ...form, use_llm_review: e.target.checked })} />
                    <span>{t('bot.llm')}</span>
                  </label>
                  {!s.llm_review_available && <small className="muted">{t('bot.llmOff')}</small>}
                  {canDrive && <button type="submit" className="btn btn--primary btn--sm" disabled={busy}>{t('bot.save')}</button>}
                </fieldset>
              )}
            </form>

            <section className="card">
              {(s.market !== 'perp' || Object.keys(s.portfolio.positions).length > 0) && (
                <>
                  <h2>{t('bot.positions')}</h2>
                  {Object.keys(s.portfolio.positions).length === 0 ? <p className="muted">—</p> : (
                    <table className="table">
                      <thead><tr><th>{t('common.symbol')}</th><th>{t('common.amount')}</th><th>{t('bot.avgPrice')}</th><th>{t('bot.value')}</th><th>{t('bot.exits')}</th></tr></thead>
                      <tbody>
                        {Object.values(s.portfolio.positions).map((p) => (
                          <tr key={p.symbol}>
                            <td>{p.symbol}</td>
                            <td className="mono">{amount(p.amount)}</td>
                            <td className="mono">{money(p.avg_price)}</td>
                            <td className="mono">{money(p.amount * (s.last_prices[p.symbol] ?? p.avg_price), { digits: 2 })}</td>
                            <td className="mono"><Exits stop={p.stop} target={p.target} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </>
              )}

              {(s.market === 'perp' || Object.keys(s.perp_positions || {}).length > 0) && (
                <>
                  <h2>{t('bot.perpPositions')}</h2>
                  {Object.keys(s.perp_positions || {}).length === 0 ? <p className="muted">—</p> : (
                    <div className="table-scroll">
                      <table className="table">
                        <thead>
                          <tr><th>{t('common.symbol')}</th><th>{t('common.side')}</th><th>{t('bot.size')}</th><th>{t('bot.entry')}</th><th>{t('bot.markPrice')}</th><th>{t('bot.upnl')}</th><th>{t('bot.liqPrice')}</th><th>{t('bot.exits')}</th><th>{t('bot.fundingPaid')}</th></tr>
                        </thead>
                        <tbody>
                          {Object.values(s.perp_positions).map((p) => (
                            <tr key={p.symbol}>
                              <td>{p.symbol} <span className="muted mono">{p.leverage}x</span></td>
                              <td><span className={`badge badge--${p.side}`}>{t(`common.${p.side}`)}</span></td>
                              <td className="mono">{amount(p.size)}</td>
                              <td className="mono">{money(p.entry_price)}</td>
                              <td className="mono">{money(p.mark_price)}</td>
                              <td className={`mono ${p.unrealized_pnl >= 0 ? 'up' : 'down'}`}>{money(p.unrealized_pnl, { digits: 2 })} <span className="muted">({percent(p.roe, 1)})</span></td>
                              <td className="mono">{money(p.liquidation_price)}</td>
                              <td className="mono"><Exits stop={p.stop} target={p.target} /></td>
                              <td className="mono muted">{money(p.funding_paid, { digits: 2 })}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </>
              )}

              <h2>{t('bot.decisions')}</h2>
              {s.recent_decisions.length === 0 ? <p className="muted">{t('bot.noDecisions')}</p> : (
                <ul className="decisions">
                  {(canDrive ? s.recent_decisions : s.recent_decisions.slice(0, 3)).map((d, i) => (
                    <li key={`${d.time}-${d.symbol}-${i}`} className={`decision decision--${d.action}`}>
                      <div className="decision__head">
                        <span className={`badge badge--${d.action}`}>{t(`common.${d.action}`)}</span>
                        <strong>{d.symbol}</strong>
                        <span className="mono muted">{money(d.price)}</span>
                        <span className="muted">{percent(d.confidence * 100, 0).replace('+', '')}</span>
                        <time className="muted">{dateTime(d.time)}</time>
                      </div>
                      <p>{d.reason}{d.executed ? ` · ${t('common.executed')}` : ''}</p>
                      {d.review && <p className="decision__review">{d.review}</p>}
                    </li>
                  ))}
                </ul>
              )}
              {!canDrive && s.recent_decisions.length > 3 && <SignInGate compact text={t('gate.decisions')} />}
            </section>
          </div>

          <Backtest symbols={s.config.symbols} current={s.config.strategy} />
          <TimeMachine symbols={s.config.symbols} timeframe={s.config.timeframe} />

          <section className="card">
            <h2>{t('bot.trades')}</h2>
            {s.portfolio.trades.length === 0 ? <p className="muted">{t('bot.noTrades')}</p> : (
              <div className="table-scroll">
                <table className="table">
                  <thead>
                    <tr><th>{t('common.time')}</th><th>{t('common.side')}</th><th>{t('common.symbol')}</th><th>{t('common.amount')}</th><th>{t('common.price')}</th><th>{t('bot.value')}</th><th>{t('bot.pnl')}</th><th>{t('common.reason')}</th></tr>
                  </thead>
                  <tbody>
                    {[...s.portfolio.trades].reverse().map((tr) => (
                      <tr key={tr.id}>
                        <td>{dateTime(tr.time)}</td>
                        <td>
                          {tr.position_side ? (
                            <span className={`badge badge--${tr.position_side}`}>{t(`common.${tr.position_side}`)} · {t(`bot.action.${tr.action}`)}</span>
                          ) : (
                            <span className={`badge badge--${tr.side}`}>{t(`common.${tr.side}`)}</span>
                          )}
                        </td>
                        <td>{tr.symbol}{tr.leverage ? <span className="muted mono"> {tr.leverage}x</span> : null}</td>
                        <td className="mono">{amount(tr.amount)}</td>
                        <td className="mono">{money(tr.price)}</td>
                        <td className="mono">{money(tr.value, { digits: 2 })}</td>
                        <td className={`mono ${tr.pnl === null || tr.pnl === undefined ? 'muted' : tr.pnl >= 0 ? 'up' : 'down'}`}>{tr.pnl === null || tr.pnl === undefined ? '—' : money(tr.pnl, { digits: 2 })}</td>
                        <td className="muted">{tr.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}

// Stop and target of an open position, or a dash when it has none.
function Exits({ stop, target }) {
  if (stop == null && target == null) return <span className="muted">—</span>;
  return (
    <>
      <span className="down">{money(stop)}</span>
      <span className="muted"> / </span>
      <span className="up">{money(target)}</span>
    </>
  );
}
