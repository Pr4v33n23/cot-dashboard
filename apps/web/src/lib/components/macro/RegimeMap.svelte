<script lang="ts">
	import type { BiasRow } from '$lib/api/types';

	let { rows }: { rows: BiasRow[] } = $props();

	const sectorGroups = $derived.by(() => {
		const groups = new Map<string, BiasRow[]>();
		for (const r of rows) {
			if (!groups.has(r.sector)) groups.set(r.sector, []);
			groups.get(r.sector)!.push(r);
		}
		return [...groups.entries()];
	});
</script>

<div class="regime-map">
	{#each sectorGroups as [sector, group] (sector)}
		<div class="sector-block">
			<div class="sector-label">
				<span class="dot" style:background={`var(--sec-${sector}, var(--ink-faint))`}></span>
				{sector}
			</div>
			<div class="tiles">
				{#each group as r (r.symbol)}
					<a class="tile" href={`/market/${r.symbol}`} data-regime={r.regime}>
						<span class="sym num">{r.symbol}</span>
						<span class="score num" class:pos={r.score >= 25} class:neg={r.score <= -25}>
							{r.score > 0 ? '+' : ''}{r.score.toFixed(0)}
						</span>
						<span class="regime-name">{r.regime ?? '?'}</span>
					</a>
				{/each}
			</div>
		</div>
	{/each}
</div>

<style>
	.regime-map {
		display: flex;
		flex-direction: column;
		gap: var(--sp-4);
	}
	.sector-block {
		display: flex;
		flex-direction: column;
		gap: var(--sp-2);
	}
	.sector-label {
		display: flex;
		align-items: center;
		gap: var(--sp-2);
		font-size: var(--fs-11);
		text-transform: uppercase;
		letter-spacing: 0.1em;
		color: var(--ink-muted);
	}
	.dot {
		width: 8px;
		height: 8px;
		border-radius: 2px;
	}
	.tiles {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(96px, 1fr));
		gap: var(--sp-2);
	}
	.tile {
		display: flex;
		flex-direction: column;
		gap: 2px;
		padding: var(--sp-2) var(--sp-3);
		background: var(--bg-panel);
		border: 1px solid var(--border-soft);
		border-radius: var(--r-md);
		text-decoration: none;
		color: inherit;
		transition: filter 0.12s ease;
	}
	.tile:hover {
		filter: brightness(1.25);
	}
	.tile[data-regime='accumulation'] {
		background: color-mix(in oklab, var(--long) 12%, var(--bg-panel));
		border-color: color-mix(in oklab, var(--long) 30%, var(--border-soft));
	}
	.tile[data-regime='distribution'] {
		background: color-mix(in oklab, var(--short) 12%, var(--bg-panel));
		border-color: color-mix(in oklab, var(--short) 30%, var(--border-soft));
	}
	.tile[data-regime='trending'] {
		background: color-mix(in oklab, var(--pending) 10%, var(--bg-panel));
		border-color: color-mix(in oklab, var(--pending) 25%, var(--border-soft));
	}
	.sym {
		font-weight: 700;
		font-size: var(--fs-12);
		color: var(--ink);
	}
	.score {
		font-size: var(--fs-13);
		color: var(--ink-muted);
	}
	.score.pos {
		color: var(--long);
	}
	.score.neg {
		color: var(--short);
	}
	.regime-name {
		font-size: var(--fs-11);
		color: var(--ink-faint);
		text-transform: capitalize;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
</style>
