<script lang="ts">
	import { onMount } from 'svelte';
	import { api, ApiError } from '$api/client';
	import type { EvidenceResponse, EvidenceRow } from '$api/types';
	import { FACTOR_ORDER, FACTOR_LABELS, biasColor } from '$components/bias/factors';
	import CompareTool from '$components/macro/CompareTool.svelte';
	import Skeleton from '$components/primitives/Skeleton.svelte';

	let evidence = $state<EvidenceResponse | null>(null);
	let loading = $state(true);
	let notRun = $state(false);
	let error = $state<string | null>(null);
	let selectedFactor = $state<string>('f1_commercial');
	let compareOpen = $state(false);

	const HORIZONS = [4, 8, 13];
	const factorNames = [...FACTOR_ORDER, 'composite'];

	function label(f: string): string {
		return f === 'composite' ? 'Composite Score' : (FACTOR_LABELS[f] ?? f);
	}

	function pooled(factor: string, split: string, horizon: number): EvidenceRow | undefined {
		return evidence?.rows.find(
			(r) =>
				r.factor === factor && r.market === 'ALL' && r.split === split &&
				r.horizon_weeks === horizon
		);
	}

	const perMarket = $derived.by(() => {
		if (!evidence) return [];
		return evidence.rows
			.filter(
				(r) =>
					r.factor === selectedFactor && r.market !== 'ALL' && r.split === 'holdout' &&
					r.horizon_weeks === 8 && r.ic != null
			)
			.sort((a, b) => (b.ic ?? 0) - (a.ic ?? 0));
	});

	const maxAbsIC = $derived(Math.max(0.05, ...perMarket.map((r) => Math.abs(r.ic ?? 0))));

	function icColor(ic: number | null | undefined): string {
		return biasColor((ic ?? 0) * 8);
	}

	function fmtIC(ic: number | null | undefined): string {
		if (ic == null) return '—';
		return (ic >= 0 ? '+' : '') + ic.toFixed(3);
	}

	function fmtHit(factor: string): string {
		const hr = pooled(factor, 'holdout', 8)?.hit_rate;
		return hr != null ? (hr * 100).toFixed(1) + '%' : '—';
	}

	async function load() {
		loading = true;
		error = null;
		notRun = false;
		try {
			evidence = await api.evidence();
		} catch (e) {
			if (e instanceof ApiError && e.status === 404) notRun = true;
			else error = (e as Error).message;
		} finally {
			loading = false;
		}
	}

	onMount(load);
</script>

<svelte:head><title>Research · COT_LENS</title></svelte:head>

<div class="page">
	<header class="header">
		<div>
			<div class="eyebrow">evidence</div>
			<h1 class="title">Research</h1>
			<div class="subtitle">
				How the Williams Bias Score is built, weighted, and how each factor holds up out-of-sample
			</div>
		</div>
	</header>

	<section class="section methodology">
		<h2 class="section-title">Methodology</h2>
		<p>
			Each market gets a bias score in −100..+100 from six deterministic factors: commercial
			positioning (WILLCO + COT Index), smart/dumb-money spread, open-interest quality,
			seasonality, trend/regime, and positioning momentum. Factor weights were fit on
			<strong>2010–2019 data only</strong> (pooled Spearman information coefficient vs forward
			8-week returns) and are evaluated untouched on the <strong>2020+ holdout</strong> below.
		</p>
		<p class="disclaimer">
			Bias scores are positioning context, not trade signals. Small ICs are the honest reality of
			COT data after 2010 — treat every score as a lens, not a prediction.
		</p>
	</section>

	{#if loading}
		<div class="skeleton-stack">
			{#each Array(8) as _, i (i)}
				<Skeleton width="100%" height="16px" />
			{/each}
		</div>
	{:else if notRun}
		<section class="section">
			<div class="empty-card">
				Validation study not yet run —
				<code>python research/validate_williams.py</code>
			</div>
		</section>
	{:else if error}
		<section class="section">
			<div class="empty-card">Couldn't load evidence: {error}</div>
		</section>
	{:else if evidence}
		<section class="section">
			<h2 class="section-title">Factor evidence · pooled Spearman IC vs forward returns</h2>
			<div class="table-wrap">
				<table>
					<thead>
						<tr>
							<th>Factor</th>
							<th>Weight</th>
							{#each HORIZONS as h (h)}
								<th class="num-h">train {h}w</th>
							{/each}
							{#each HORIZONS as h (h)}
								<th class="num-h">holdout {h}w</th>
							{/each}
							<th class="num-h">hit (hold, 8w)</th>
						</tr>
					</thead>
					<tbody>
						{#each factorNames as f (f)}
							<tr class:composite={f === 'composite'}>
								<td class="fname">{label(f)}</td>
								<td class="num">
									{f === 'composite' ? '—' : (evidence.weights[f] ?? 0).toFixed(3)}
									{#if f !== 'composite' && (evidence.weights[f] ?? 0) === 0}
										<span class="zero-note">no train edge</span>
									{/if}
								</td>
								{#each ['train', 'holdout'] as split (split)}
									{#each HORIZONS as h (String(h) + split)}
										{@const row = pooled(f, split, h)}
										<td>
											<span class="ic num" style:background={icColor(row?.ic)}>
												{fmtIC(row?.ic)}
											</span>
										</td>
									{/each}
								{/each}
								<td class="num muted">{fmtHit(f)}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
			{#if evidence.generated_at}
				<div class="meta">study generated {evidence.generated_at.slice(0, 10)}</div>
			{/if}
		</section>

		<section class="section">
			<h2 class="section-title">Per-market reliability · holdout IC at 8 weeks</h2>
			<div class="factor-picker">
				{#each factorNames as f (f)}
					<button
						class="pick-btn"
						class:active={selectedFactor === f}
						onclick={() => (selectedFactor = f)}>{label(f)}</button
					>
				{/each}
			</div>
			<div class="market-bars">
				{#each perMarket as r (r.market)}
					<div class="mkt-row">
						<a class="mkt num" href={`/market/${r.market}`}>{r.market}</a>
						<div class="barzone">
							<div
								class="bar"
								style="width:{(Math.abs(r.ic ?? 0) / maxAbsIC) * 50}%;
									background:{icColor(r.ic)};
									{(r.ic ?? 0) >= 0 ? 'left:50%' : 'right:50%'}"
							></div>
							<div class="center"></div>
						</div>
						<span class="num icval">{fmtIC(r.ic)}</span>
						<span class="n muted num">n={r.n}</span>
					</div>
				{/each}
			</div>
		</section>
	{/if}

	<section class="section">
		<button class="collapse-head" onclick={() => (compareOpen = !compareOpen)}>
			<h2 class="section-title">Compare tool</h2>
			<span class="chev">{compareOpen ? '▾' : '▸'}</span>
		</button>
		{#if compareOpen}
			<CompareTool />
		{/if}
	</section>
</div>

<style>
	.page {
		padding: var(--sp-8) var(--sp-6) var(--sp-12);
		max-width: 1200px;
		margin: 0 auto;
		display: flex;
		flex-direction: column;
		gap: var(--sp-8);
		overflow-y: auto;
		scrollbar-width: thin;
		scrollbar-color: var(--border) transparent;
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
	.section {
		display: flex;
		flex-direction: column;
		gap: var(--sp-3);
	}
	.section-title {
		font-size: var(--fs-14);
		font-weight: 600;
		color: var(--ink);
		border-bottom: 1px solid var(--border-soft);
		padding-bottom: var(--sp-2);
		margin: 0;
	}
	.methodology p {
		font-size: var(--fs-13);
		line-height: 1.65;
		color: var(--ink-muted);
		margin: 0;
		max-width: 78ch;
	}
	.methodology strong {
		color: var(--ink);
	}
	.disclaimer {
		border-left: 2px solid var(--pending);
		padding-left: var(--sp-3);
	}
	.skeleton-stack {
		display: flex;
		flex-direction: column;
		gap: var(--sp-3);
	}
	.empty-card {
		padding: var(--sp-6);
		background: var(--bg-panel);
		border: 1px dashed var(--border);
		border-radius: var(--r-md);
		color: var(--ink-muted);
		font-size: var(--fs-13);
		text-align: center;
	}
	code {
		font-family: var(--font-mono);
		background: var(--bg-panel-2);
		padding: 1px 6px;
		border-radius: var(--r-sm);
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
		padding: var(--sp-3) var(--sp-3);
		border-bottom: 1px solid var(--border);
		white-space: nowrap;
	}
	th.num-h {
		text-align: right;
	}
	td {
		padding: var(--sp-2) var(--sp-3);
		border-bottom: 1px solid var(--border-soft);
		font-size: var(--fs-13);
		text-align: right;
	}
	td.fname {
		text-align: left;
		color: var(--ink);
	}
	tr.composite td {
		border-top: 1px solid var(--border);
		font-weight: 600;
	}
	.ic {
		display: inline-block;
		min-width: 58px;
		padding: 2px 6px;
		border-radius: var(--r-sm);
		font-size: var(--fs-12);
	}
	.zero-note {
		display: block;
		font-size: var(--fs-11);
		color: var(--pending);
	}
	.muted {
		color: var(--ink-muted);
	}
	.meta {
		font-size: var(--fs-11);
		color: var(--ink-faint);
	}

	.factor-picker {
		display: flex;
		gap: 4px;
		flex-wrap: wrap;
	}
	.pick-btn {
		padding: 4px 10px;
		border-radius: var(--r-sm);
		border: 1px solid var(--border);
		background: var(--bg-panel);
		font-size: var(--fs-12);
		color: var(--ink-muted);
		cursor: pointer;
	}
	.pick-btn.active {
		border-color: var(--attn-high);
		color: var(--attn-high);
	}
	.market-bars {
		display: flex;
		flex-direction: column;
		gap: 3px;
	}
	.mkt-row {
		display: grid;
		grid-template-columns: 64px 1fr 70px 64px;
		gap: var(--sp-3);
		align-items: center;
		font-size: var(--fs-12);
	}
	.mkt {
		color: var(--ink);
		text-decoration: none;
		font-weight: 700;
	}
	.mkt:hover {
		color: var(--attn-high);
	}
	.barzone {
		position: relative;
		height: 10px;
		background: var(--bg-panel-2);
		border-radius: 3px;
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
	.icval {
		text-align: right;
		color: var(--ink-numeric);
	}
	.n {
		text-align: right;
		font-size: var(--fs-11);
	}

	.collapse-head {
		display: flex;
		justify-content: space-between;
		align-items: center;
		background: transparent;
		border: none;
		cursor: pointer;
		padding: 0;
		color: inherit;
		text-align: left;
	}
	.chev {
		color: var(--ink-faint);
	}
</style>
