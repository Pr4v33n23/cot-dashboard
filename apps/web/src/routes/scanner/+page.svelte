<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '$api/client';
	import type { BiasRow } from '$api/types';
	import BiasGauge from '$components/bias/BiasGauge.svelte';
	import { biasColor } from '$components/bias/factors';

	type FilterKey = 'extreme' | 'divergence' | 'oi' | 'seasonal' | 'confident';

	const FILTERS: { key: FilterKey; label: string; hint: string }[] = [
		{ key: 'extreme', label: 'Extreme positioning', hint: '|Commercials| ≥ 0.8' },
		{ key: 'divergence', label: 'Momentum/Divergence', hint: '|Momentum| ≥ 0.4' },
		{ key: 'oi', label: 'OI anomaly', hint: '|OI Quality| ≥ 0.5' },
		{ key: 'seasonal', label: 'Seasonal window', hint: '|Seasonality| ≥ 0.5' },
		{ key: 'confident', label: 'High confidence', hint: 'confidence ≥ 0.8' }
	];

	let rows = $state<BiasRow[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let active = $state<Set<FilterKey>>(new Set());

	function toggle(key: FilterKey) {
		const next = new Set(active);
		if (next.has(key)) next.delete(key);
		else next.add(key);
		active = next;
	}

	function fv(r: BiasRow, key: string): number {
		return r.factors[key]?.value ?? 0;
	}

	function matches(r: BiasRow): boolean {
		for (const key of active) {
			if (key === 'extreme' && Math.abs(fv(r, 'f1_commercial')) < 0.8) return false;
			if (key === 'divergence' && Math.abs(fv(r, 'f6_momentum_divergence')) < 0.4) return false;
			if (key === 'oi' && Math.abs(fv(r, 'f3_oi_quality')) < 0.5) return false;
			if (key === 'seasonal' && Math.abs(fv(r, 'f4_seasonality')) < 0.5) return false;
			if (key === 'confident' && r.confidence < 0.8) return false;
		}
		return true;
	}

	const filtered = $derived(rows.filter(matches));

	async function load() {
		loading = true;
		error = null;
		try {
			rows = await api.bias();
		} catch (e) {
			error = (e as Error).message;
		} finally {
			loading = false;
		}
	}

	onMount(load);
</script>

<svelte:head><title>Scanner · COT_LENS</title></svelte:head>

<div class="page">
	<header class="header">
		<div>
			<div class="eyebrow">williams framework</div>
			<h1 class="title">Scanner</h1>
			<div class="subtitle">
				Filter the universe by factor conditions — extremes, divergences, OI anomalies, seasonal
				windows
			</div>
		</div>
	</header>

	<div class="filters">
		{#each FILTERS as f (f.key)}
			<button
				class="filter-btn"
				class:active={active.has(f.key)}
				title={f.hint}
				onclick={() => toggle(f.key)}>{f.label}</button
			>
		{/each}
		{#if active.size > 0}
			<button class="filter-btn clear" onclick={() => (active = new Set())}>clear</button>
		{/if}
	</div>

	{#if loading}
		<div class="sk-list">
			{#each Array(10) as _, i (i)}
				<div class="sk-row">
					{#each Array(7) as __, j (j)}
						<div class="sk-cell"></div>
					{/each}
				</div>
			{/each}
		</div>
	{:else if error}
		<div class="error-state">
			<div class="error-title">Couldn't load scanner</div>
			<div class="error-body">{error}</div>
			<button class="retry-btn" onclick={load}>Retry</button>
		</div>
	{:else if filtered.length === 0}
		<div class="empty">No markets match this filter combination.</div>
	{:else}
		<div class="table-wrap">
			<table class="grid">
				<thead>
					<tr>
						<th>Market</th>
						<th>Sector</th>
						<th>Bias</th>
						<th>Commercials</th>
						<th>OI Quality</th>
						<th>Seasonality</th>
						<th>Momentum</th>
						<th>Regime</th>
						<th>Conf</th>
					</tr>
				</thead>
				<tbody>
					{#each filtered as r (r.symbol)}
						<tr
							onclick={() => (window.location.href = `/market/${r.symbol}`)}
							style:cursor="pointer"
						>
							<td class="sym-cell">
								<span class="sym num">{r.symbol}</span>
								<span class="name">{r.name}</span>
							</td>
							<td>
								<span class="sector-dot" style:background={`var(--sec-${r.sector})`}
								></span>{r.sector}
							</td>
							<td><BiasGauge score={r.score} label={r.label} confidence={r.confidence} /></td>
							{#each ['f1_commercial', 'f3_oi_quality', 'f4_seasonality', 'f6_momentum_divergence'] as fk (fk)}
								{@const v = fv(r, fk)}
								<td>
									<span class="factor-cell num" style:background={biasColor(v)}>
										{v >= 0 ? '+' : ''}{v.toFixed(2)}
									</span>
								</td>
							{/each}
							<td class="muted">{r.regime ?? '—'}</td>
							<td class="num muted">{Math.round(r.confidence * 100)}%</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{/if}
</div>

<style>
	.page {
		padding: var(--sp-8) var(--sp-6) var(--sp-12);
		max-width: 1300px;
		margin: 0 auto;
		display: flex;
		flex-direction: column;
		gap: var(--sp-6);
		overflow-y: auto;
		scrollbar-width: thin;
	}
	.eyebrow {
		font-size: var(--fs-11);
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-faint);
	}
	.title {
		font-size: var(--fs-28);
		font-weight: 600;
		margin: 4px 0 2px;
	}
	.subtitle {
		font-size: var(--fs-13);
		color: var(--ink-muted);
	}
	.header {
		display: flex;
		justify-content: space-between;
		align-items: flex-end;
	}
	.filters {
		display: flex;
		gap: 4px;
		flex-wrap: wrap;
	}
	.filter-btn {
		padding: 5px 12px;
		border-radius: var(--r-sm);
		border: 1px solid var(--border);
		background: var(--bg-panel);
		font-size: var(--fs-12);
		color: var(--ink-muted);
		cursor: pointer;
	}
	.filter-btn.active {
		border-color: var(--attn-high);
		color: var(--attn-high);
		background: rgba(183, 148, 246, 0.08);
	}
	.filter-btn.clear {
		border-style: dashed;
	}
	.table-wrap {
		background: var(--bg-panel);
		border: 1px solid var(--border);
		border-radius: var(--r-md);
		overflow-x: auto;
	}
	table {
		width: 100%;
		border-collapse: collapse;
	}
	th {
		text-align: left;
		font-size: var(--fs-11);
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-faint);
		padding: var(--sp-3) var(--sp-4);
		border-bottom: 1px solid var(--border);
		white-space: nowrap;
	}
	td {
		padding: var(--sp-3) var(--sp-4);
		border-bottom: 1px solid var(--border-soft);
		font-size: var(--fs-13);
		vertical-align: middle;
	}
	tr:hover td {
		background: var(--bg-hover);
	}
	.sym-cell {
		display: flex;
		flex-direction: column;
	}
	.sym {
		font-weight: 700;
	}
	.name {
		color: var(--ink-muted);
		font-size: var(--fs-12);
	}
	.sector-dot {
		display: inline-block;
		width: 8px;
		height: 8px;
		border-radius: 2px;
		margin-right: 6px;
	}
	.factor-cell {
		display: inline-block;
		min-width: 52px;
		text-align: center;
		padding: 3px 6px;
		border-radius: var(--r-sm);
		font-size: var(--fs-12);
	}
	.muted {
		color: var(--ink-muted);
	}
	.empty {
		padding: var(--sp-8);
		text-align: center;
		color: var(--ink-faint);
	}
	.error-state {
		padding: var(--sp-8);
		text-align: center;
	}
	.error-title {
		font-weight: 600;
		margin-bottom: var(--sp-2);
	}
	.error-body {
		color: var(--ink-muted);
		font-size: var(--fs-13);
		margin-bottom: var(--sp-4);
	}
	.retry-btn {
		padding: 6px 16px;
		border-radius: var(--r-sm);
		border: 1px solid var(--border);
		background: var(--bg-panel);
		color: var(--ink);
		cursor: pointer;
	}
	.sk-list {
		display: flex;
		flex-direction: column;
		gap: var(--sp-1);
	}
	.sk-row {
		display: grid;
		grid-template-columns: repeat(7, 1fr);
		gap: var(--sp-3);
		padding: var(--sp-3) var(--sp-4);
		background: var(--bg-panel);
		border: 1px solid var(--border-soft);
		border-radius: var(--r-md);
	}
	.sk-cell {
		height: 14px;
		border-radius: 4px;
		background: var(--bg-panel-2);
	}
</style>
