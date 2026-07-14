<script lang="ts">
	import type { FactorOut } from '$lib/api/types';
	import { FACTOR_ORDER, FACTOR_LABELS, biasColor } from './factors';

	let { factors }: { factors: Record<string, FactorOut> } = $props();
</script>

<div class="strip">
	{#each FACTOR_ORDER as key (key)}
		{@const f = factors[key]}
		<div
			class="cell"
			style="background:{f ? biasColor(f.value) : 'var(--bg-panel-2)'}"
			title="{FACTOR_LABELS[key]}: {f ? f.value.toFixed(2) : '—'} (w {f ? f.weight : 0})"
		></div>
	{/each}
</div>

<style>
	.strip {
		display: inline-flex;
		gap: 2px;
	}
	.cell {
		width: 14px;
		height: 14px;
		border-radius: 3px;
		border: 1px solid var(--border-soft);
	}
</style>
