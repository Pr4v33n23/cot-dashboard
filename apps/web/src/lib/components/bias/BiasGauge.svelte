<script lang="ts">
	let {
		score,
		label,
		confidence,
		size = 'sm'
	}: {
		score: number;
		label: string;
		confidence: number;
		size?: 'sm' | 'lg';
	} = $props();

	const pct = $derived(Math.min(50, Math.abs(score) / 2)); // % of half-track
	const positive = $derived(score >= 0);
</script>

<div class="gauge {size}" title="confidence {Math.round(confidence * 100)}%">
	<div class="track">
		<div
			class="fill"
			class:positive
			style="width:{pct}%; {positive ? 'left:50%' : 'right:50%'}"
		></div>
		<div class="center"></div>
	</div>
	<div class="meta">
		<span class="score" class:positive>{score > 0 ? '+' : ''}{score.toFixed(0)}</span>
		<span class="label">{label}</span>
		<span class="conf" style="opacity:{0.35 + 0.65 * confidence}">●</span>
	</div>
</div>

<style>
	.gauge {
		display: flex;
		flex-direction: column;
		gap: 3px;
		min-width: 130px;
	}
	.track {
		position: relative;
		height: 6px;
		border-radius: 3px;
		background: var(--bg-panel-2);
		overflow: hidden;
	}
	.fill {
		position: absolute;
		top: 0;
		bottom: 0;
		background: var(--short);
	}
	.fill.positive {
		background: var(--long);
	}
	.center {
		position: absolute;
		left: 50%;
		top: -1px;
		bottom: -1px;
		width: 1px;
		background: var(--ink-faint);
	}
	.meta {
		display: flex;
		gap: 6px;
		align-items: baseline;
		font-size: var(--fs-12);
	}
	.score {
		font-weight: 700;
		color: var(--short);
		font-family: var(--font-mono);
		font-variant-numeric: tabular-nums;
	}
	.score.positive {
		color: var(--long);
	}
	.label {
		color: var(--ink-muted);
		white-space: nowrap;
	}
	.conf {
		font-size: 8px;
		color: var(--pending);
	}
	.gauge.lg .track {
		height: 10px;
		border-radius: 5px;
	}
	.gauge.lg .meta {
		font-size: var(--fs-14);
	}
</style>
