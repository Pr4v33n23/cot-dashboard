<script lang="ts">
	import type { FactorOut } from '$lib/api/types';
	import { FACTOR_ORDER, FACTOR_LABELS, biasColor, scoreColor } from './factors';

	let { factors, score }: { factors: Record<string, FactorOut>; score: number } = $props();

	const rows = $derived(
		FACTOR_ORDER.map((key) => {
			const f = factors[key];
			const contribution = f ? f.value * f.weight * 100 : 0;
			return { key, label: FACTOR_LABELS[key], value: f?.value ?? 0, contribution };
		})
	);
	const maxAbs = $derived(Math.max(10, ...rows.map((r) => Math.abs(r.contribution))));
</script>

<div class="waterfall">
	{#each rows as r (r.key)}
		<div class="row">
			<span class="name">{r.label}</span>
			<div class="barzone">
				<div
					class="bar"
					style="width:{(Math.abs(r.contribution) / maxAbs) * 50}%;
						background:{biasColor(r.value)};
						{r.contribution >= 0 ? 'left:50%' : 'right:50%'}"
				></div>
				<div class="center"></div>
			</div>
			<span class="val">{r.contribution >= 0 ? '+' : ''}{r.contribution.toFixed(1)}</span>
		</div>
	{/each}
	<div class="row total">
		<span class="name">Bias Score</span>
		<div class="barzone empty"></div>
		<span class="val" style="color:{scoreColor(score)}"
			>{score > 0 ? '+' : ''}{score.toFixed(0)}</span
		>
	</div>
</div>

<style>
	.waterfall {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.row {
		display: grid;
		grid-template-columns: 110px 1fr 48px;
		gap: 8px;
		align-items: center;
		font-size: var(--fs-12);
	}
	.name {
		color: var(--ink-muted);
	}
	.barzone {
		position: relative;
		height: 10px;
		background: var(--bg-panel-2);
		border-radius: 3px;
	}
	.barzone.empty {
		background: transparent;
	}
	.bar {
		position: absolute;
		top: 0;
		bottom: 0;
		border-radius: 2px;
	}
	.center {
		position: absolute;
		left: 50%;
		top: 0;
		bottom: 0;
		width: 1px;
		background: var(--ink-faint);
	}
	.val {
		text-align: right;
		font-family: var(--font-mono);
		font-variant-numeric: tabular-nums;
		color: var(--ink-numeric);
	}
	.total {
		border-top: 1px solid var(--border);
		padding-top: 6px;
		font-weight: 700;
	}
</style>
