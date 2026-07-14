export const FACTOR_ORDER = [
	'f1_commercial',
	'f2_smart_dumb',
	'f3_oi_quality',
	'f4_seasonality',
	'f5_trend_regime',
	'f6_momentum_divergence',
] as const;

export const FACTOR_LABELS: Record<string, string> = {
	f1_commercial: 'Commercials',
	f2_smart_dumb: 'Smart/Dumb $',
	f3_oi_quality: 'OI Quality',
	f4_seasonality: 'Seasonality',
	f5_trend_regime: 'Trend/Regime',
	f6_momentum_divergence: 'Momentum',
};

/** Diverging bearish↔bullish ramp. -1..+1 → css color. */
export function biasColor(v: number): string {
	const pct = Math.min(100, Math.round(Math.abs(v) * 100));
	if (v > 0.05) return `color-mix(in oklab, var(--long) ${pct}%, var(--bg-panel-2))`;
	if (v < -0.05) return `color-mix(in oklab, var(--short) ${pct}%, var(--bg-panel-2))`;
	return 'var(--bg-panel-2)';
}

/** Score (-100..+100) → text color. */
export function scoreColor(score: number): string {
	if (score >= 25) return 'var(--long)';
	if (score <= -25) return 'var(--short)';
	return 'var(--ink-muted)';
}
