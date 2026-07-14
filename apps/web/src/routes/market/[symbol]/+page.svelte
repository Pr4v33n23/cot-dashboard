<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { api } from '$api/client';
	import type { AnaloguesResponse, BiasDetail, MarketDetail, NewsItem, SeasonalityResponse, ZoneKey } from '$api/types';
	import { ZONE_NAMES } from '$api/types';
	import BiasGauge from '$components/bias/BiasGauge.svelte';
	import FactorWaterfall from '$components/bias/FactorWaterfall.svelte';
	import Chart from '$components/chart/Chart.svelte';
	import NewsRail from '$components/news/NewsRail.svelte';
	import ZoneBadge from '$components/zone/ZoneBadge.svelte';
	import ZoneTimeline from '$components/zone/ZoneTimeline.svelte';
	import EmptyState from '$components/primitives/EmptyState.svelte';
	import Skeleton from '$components/primitives/Skeleton.svelte';

	let symbol = $derived(page.params.symbol!);
	let detail = $state<MarketDetail | null>(null);
	let news = $state<NewsItem[]>([]);
	let analogues = $state<AnaloguesResponse | null>(null);
	let seasonal = $state<SeasonalityResponse | null>(null);
	let bias = $state<BiasDetail | null>(null);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let range = $state<'1y' | '3y' | '5y' | 'max'>('3y');

	function fromDateForRange(r: '1y' | '3y' | '5y' | 'max'): string | undefined {
		if (r === 'max') return undefined;
		const yrs = { '1y': 1, '3y': 3, '5y': 5 }[r];
		const d = new Date();
		d.setFullYear(d.getFullYear() - yrs);
		return d.toISOString().slice(0, 10);
	}

	async function load() {
		loading = true;
		error = null;
		try {
			const from = fromDateForRange(range);
			const [m, n] = await Promise.all([
				api.market(symbol, from ? { from } : undefined),
				api.newsForSymbol(symbol, { from: from ?? '2024-01-01', limit: 300 })
			]);
			detail = m;
			news = n.items;
			api.analogues(symbol).then((a) => { analogues = a; }).catch(() => {});
			api.seasonality(symbol).then((s) => { seasonal = s; }).catch(() => {});
			api.biasDetail(symbol).then((b) => { bias = b; }).catch(() => { bias = null; });
		} catch (e) {
			error = (e as Error).message;
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		void symbol;
		void range;
		load();
	});

	const lastBar = $derived(detail?.bars?.at(-1));
	const activeZones = $derived.by(() => {
		if (!lastBar) return [] as ZoneKey[];
		return (['A1', 'A2', 'A3', 'A4', 'A5'] as const).filter((z) => lastBar[z]);
	});

	// bias history → inline SVG polyline (viewBox 600×80, y=40 is zero)
	const biasPath = $derived.by(() => {
		const pts = bias?.history ?? [];
		if (pts.length < 2) return '';
		const step = 600 / (pts.length - 1);
		return pts
			.map((p, i) => `${(i * step).toFixed(1)},${(40 - p.score * 0.4).toFixed(1)}`)
			.join(' ');
	});
	const eventImminent = $derived(
		bias?.next_event != null &&
			bias.next_event.days_until != null &&
			bias.next_event.days_until <= 3 &&
			bias.next_event.impact === 'high'
	);
</script>

<svelte:head>
	<title>{symbol} · COT_LENS</title>
</svelte:head>

<div class="page">
	{#if loading && !detail}
		<div class="sk-page">
			<div class="sk-header">
				<div class="sk-titleblock">
					<Skeleton width="80px" height="11px" />
					<Skeleton width="320px" height="32px" />
					<Skeleton width="280px" height="11px" />
				</div>
				<div class="sk-stats">
					{#each Array(3) as _}
						<div class="sk-stat">
							<Skeleton width="70px" height="11px" />
							<Skeleton width="90px" height="20px" />
						</div>
					{/each}
				</div>
			</div>
			<Skeleton width="100%" height="560px" radius="var(--r-md)" />
			<Skeleton width="100%" height="90px" radius="var(--r-md)" />
		</div>
	{:else if error}
		<EmptyState variant="error" title={`Couldn't load ${symbol}`} body={error} retry={load} />
	{:else if detail}
		<header class="header">
			<div class="title-block">
				<div class="eyebrow">{detail.contract.sector}</div>
				<h1 class="title">
					<span class="num">{detail.contract.symbol}</span>
					<span class="name">{detail.contract.name}</span>
				</h1>
				<div class="meta num">
					CFTC {detail.contract.cftc_code} · ${detail.contract.point_value.toLocaleString()}/pt ·
					tick {detail.contract.tick_size}
				</div>
			</div>

			<div class="stats">
				{#if bias}
					<div class="stat bias-stat">
						<div class="stat-label">williams bias</div>
						<BiasGauge score={bias.score} label={bias.label} confidence={bias.confidence} size="lg" />
					</div>
				{/if}
				{#if lastBar}
					<div class="stat">
						<div class="stat-label">last close</div>
						<div class="stat-val num">{lastBar.close?.toFixed(2) ?? '—'}</div>
					</div>
					<div class="stat">
						<div class="stat-label">COT index</div>
						<div class="stat-val num">{lastBar.cot_index_comm?.toFixed(1) ?? '—'}</div>
					</div>
					<div class="stat">
						<div class="stat-label">zones today</div>
						<div class="stat-val num">{lastBar.n_zones}</div>
					</div>
				{/if}
				<div class="range">
					{#each ['1y', '3y', '5y', 'max'] as const as r}
						<button
							class:active={range === r}
							onclick={() => (range = r)}>{r}</button
						>
					{/each}
				</div>
			</div>
		</header>

		{#if activeZones.length}
			<section class="zones-bar">
				<span class="zb-label">active</span>
				{#each activeZones as z}
					<ZoneBadge zone={z} magnitude={0.8} />
					<span class="zb-text">{ZONE_NAMES[z]}</span>
				{/each}
				<button class="export-btn" onclick={() => window.print()} title="Export as PDF"
					>⬇ Export PDF</button
				>
				{#if seasonal?.deviation != null}
					<div
						class="seasonal-badge"
						title="Current COT vs seasonal average for week {seasonal.current_week}"
					>
						<span class="sb-label">vs seasonal</span>
						<span
							class="sb-val num"
							style:color={Math.abs(seasonal.deviation) > 10
								? seasonal.deviation > 0
									? 'var(--long)'
									: 'var(--short)'
								: 'var(--ink-muted)'}
						>
							{seasonal.deviation > 0 ? '+' : ''}{seasonal.deviation.toFixed(1)}
						</span>
					</div>
				{/if}
			</section>
		{/if}

		<div class="layout">
			<div class="chart-col">
				<Chart bars={detail.bars} {news} height={560} />
				<ZoneTimeline bars={detail.bars} />
				{#if biasPath}
					<section class="bias-history">
						<div class="section-label">Williams Bias Score · history</div>
						<svg viewBox="0 0 600 80" preserveAspectRatio="none" class="bias-svg">
							<line x1="0" y1="40" x2="600" y2="40" class="zero-line" />
							<polyline
								points={biasPath}
								fill="none"
								stroke={bias && bias.score >= 0 ? 'var(--long)' : 'var(--short)'}
								stroke-width="1.5"
							/>
						</svg>
						<div class="bias-scale num"><span>+100</span><span>0</span><span>−100</span></div>
					</section>
				{/if}
				{#if analogues && analogues.analogues.length > 0}
					<section class="analogues-section">
						<div class="section-label">Historical Analogues · {analogues.analogues.length} closest matches</div>
						<div class="analogue-note">Times when this market's COT profile was most similar to today. Historical context only.</div>
						<table class="analogue-table">
							<thead>
								<tr><th>Date</th><th>Wks ago</th><th>Similarity</th><th>COT idx then</th><th>+4w</th><th>+8w</th><th>+12w</th></tr>
							</thead>
							<tbody>
								{#each analogues.analogues as a}
									<tr>
										<td class="num">{a.date}</td>
										<td class="num muted">{a.weeks_ago}</td>
										<td class="num" style:color="var(--zone-a2)">{(a.similarity * 100).toFixed(0)}%</td>
										<td class="num">{a.cot_index_then.toFixed(1)}</td>
										{#each [a.fwd_4w_pct, a.fwd_8w_pct, a.fwd_12w_pct] as pct}
											<td class="num" style:color={pct == null ? 'var(--ink-faint)' : pct > 0 ? 'var(--long)' : 'var(--short)'}>
												{pct == null ? '—' : `${pct > 0 ? '+' : ''}${pct.toFixed(1)}%`}
											</td>
										{/each}
									</tr>
								{/each}
							</tbody>
						</table>
					</section>
				{/if}
			</div>
			<div class="news-col">
				{#if bias}
					<section class="factors-card">
						<div class="section-label">Williams Factors</div>
						<FactorWaterfall factors={bias.factors} score={bias.score} />
						{#if bias.next_event}
							<div class="event-note" class:imminent={eventImminent}>
								{eventImminent ? '⚠ confidence reduced: ' : 'next: '}{bias.next_event.name}
								{#if bias.next_event.days_until != null}in {bias.next_event.days_until}d{/if}
							</div>
						{/if}
					</section>
				{/if}
				<NewsRail items={news} title="News · {symbol}" />
			</div>
		</div>
	{/if}
</div>

<style>
	.page {
		display: flex;
		flex-direction: column;
		gap: var(--sp-4);
		padding: var(--sp-6) var(--sp-8);
		height: 100%;
		min-height: 0;
		overflow: hidden; /* Market route pins to viewport; inner panels scroll */
	}
	.header {
		display: flex;
		justify-content: space-between;
		align-items: flex-end;
		gap: var(--sp-8);
		padding-bottom: var(--sp-3);
		border-bottom: 1px solid var(--border-soft);
	}
	.eyebrow {
		text-transform: uppercase;
		letter-spacing: 0.14em;
		font-size: var(--fs-11);
		color: var(--ink-muted);
	}
	.title {
		font-size: var(--fs-28);
		margin: 2px 0 4px;
		font-weight: 600;
		letter-spacing: -0.01em;
		display: flex;
		gap: var(--sp-3);
		align-items: baseline;
	}
	.title .name {
		color: var(--ink-muted);
		font-weight: 400;
		font-size: var(--fs-20);
	}
	.meta {
		font-size: var(--fs-11);
		color: var(--ink-faint);
		letter-spacing: 0.04em;
	}

	.stats {
		display: flex;
		gap: var(--sp-6);
		align-items: flex-end;
	}
	.stat {
		text-align: right;
	}
	.stat-label {
		font-size: var(--fs-11);
		color: var(--ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.08em;
	}
	.stat-val {
		font-size: var(--fs-20);
		color: var(--ink);
	}
	.range {
		display: flex;
		gap: 2px;
		background: var(--bg-panel);
		border: 1px solid var(--border-soft);
		border-radius: var(--r-sm);
		padding: 2px;
	}
	.range button {
		padding: 4px 10px;
		font-size: var(--fs-11);
		color: var(--ink-muted);
		border-radius: 4px;
		font-family: var(--font-mono);
	}
	.range button:hover {
		color: var(--ink);
	}
	.range button.active {
		background: var(--bg-active);
		color: var(--ink);
	}

	.zones-bar {
		display: flex;
		align-items: center;
		gap: var(--sp-3);
		flex-wrap: wrap;
	}
	.seasonal-badge {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		padding: 3px 9px;
		border-radius: var(--r-sm);
		background: var(--bg-panel);
		border: 1px solid var(--border);
		font-size: 11px;
	}
	.sb-label {
		color: var(--ink-faint);
		font-size: 10px;
	}
	.sb-val {
		font-weight: 700;
	}
	.export-btn {
		padding: 4px 10px;
		border-radius: var(--r-sm);
		font-size: var(--fs-11);
		color: var(--ink-muted);
		background: var(--bg-panel);
		border: 1px solid var(--border);
		cursor: pointer;
		transition: color 0.12s;
	}
	.export-btn:hover {
		color: var(--ink);
		border-color: var(--ink-muted);
	}

	@media print {
		.export-btn {
			display: none;
		}
		.page {
			overflow: visible !important;
			padding: 0 !important;
		}
		.header {
			padding-bottom: 12pt;
			border-bottom: 2px solid #ccc;
			margin-bottom: 12pt;
		}
		.title {
			font-size: 18pt;
		}
	}
	.zb-label {
		font-size: var(--fs-11);
		color: var(--ink-faint);
		text-transform: uppercase;
		letter-spacing: 0.08em;
	}
	.zb-text {
		font-size: var(--fs-12);
		color: var(--ink-muted);
		margin-right: var(--sp-4);
	}

	.layout {
		display: grid;
		grid-template-columns: 1fr 340px;
		grid-template-rows: minmax(0, 1fr);
		gap: var(--sp-4);
		flex: 1;
		min-height: 0;
	}
	.chart-col {
		display: flex;
		flex-direction: column;
		gap: var(--sp-3);
		min-width: 0;
		min-height: 0;
		overflow-y: auto;
		scrollbar-width: thin;
		scrollbar-color: var(--border) transparent;
	}
	.analogues-section {
		display: flex;
		flex-direction: column;
		gap: 6px;
		padding-bottom: var(--sp-4);
	}
	.section-label {
		font-size: var(--fs-12);
		font-weight: 600;
		color: var(--ink-muted);
		text-transform: uppercase;
		letter-spacing: 0.06em;
	}
	.analogue-note {
		font-size: 11px;
		color: var(--ink-faint);
		font-style: italic;
	}
	.analogue-table {
		width: 100%;
		border-collapse: collapse;
		background: var(--bg-panel);
		border: 1px solid var(--border);
		border-radius: var(--r-md);
		overflow: hidden;
	}
	.analogue-table th {
		padding: 6px 10px;
		font-size: 10px;
		text-transform: uppercase;
		color: var(--ink-faint);
		border-bottom: 1px solid var(--border-soft);
		text-align: left;
	}
	.analogue-table td {
		padding: 6px 10px;
		font-size: var(--fs-12);
		border-bottom: 1px solid var(--border-soft);
	}
	.analogue-table tr:last-child td {
		border-bottom: none;
	}
	.analogue-table tr:hover td {
		background: var(--bg-hover);
	}
	.muted {
		color: var(--ink-muted);
	}
	.news-col {
		min-height: 0;
		min-width: 0;
		display: flex;
		flex-direction: column;
		gap: var(--sp-3);
		overflow: hidden;
	}
	.factors-card {
		background: var(--bg-panel);
		border: 1px solid var(--border-soft);
		border-radius: var(--r-md);
		padding: var(--sp-4);
		display: flex;
		flex-direction: column;
		gap: var(--sp-3);
		flex-shrink: 0;
	}
	.event-note {
		font-size: var(--fs-12);
		color: var(--ink-muted);
	}
	.event-note.imminent {
		color: var(--pending);
	}
	.bias-stat {
		min-width: 170px;
	}
	.bias-history {
		background: var(--bg-panel);
		border: 1px solid var(--border-soft);
		border-radius: var(--r-md);
		padding: var(--sp-3) var(--sp-4);
		position: relative;
	}
	.bias-svg {
		width: 100%;
		height: 80px;
		display: block;
	}
	.zero-line {
		stroke: var(--border);
		stroke-width: 1;
		stroke-dasharray: 4 4;
	}
	.bias-scale {
		position: absolute;
		right: var(--sp-2);
		top: var(--sp-6);
		bottom: var(--sp-2);
		display: flex;
		flex-direction: column;
		justify-content: space-between;
		font-size: 9px;
		color: var(--ink-faint);
		pointer-events: none;
	}
	.news-col :global(.rail) {
		flex: 1;
		min-height: 0;
		max-height: 100%;
	}

	.sk-page {
		display: flex;
		flex-direction: column;
		gap: var(--sp-3);
	}
	.sk-header {
		display: flex;
		justify-content: space-between;
		align-items: flex-end;
		gap: var(--sp-8);
		padding-bottom: var(--sp-3);
		border-bottom: 1px solid var(--border-soft);
	}
	.sk-titleblock {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	.sk-stats {
		display: flex;
		gap: var(--sp-6);
	}
	.sk-stat {
		display: flex;
		flex-direction: column;
		gap: 4px;
		align-items: flex-end;
	}

	@media (max-width: 1100px) {
		.page {
			padding: var(--sp-4) var(--sp-6);
			overflow-y: auto; /* allow page scroll when chart + news stack */
			scrollbar-width: thin;
			scrollbar-color: var(--border) transparent;
		}
		.layout {
			grid-template-columns: 1fr;
			grid-template-rows: auto auto;
		}
		.news-col {
			max-height: 380px;
		}
	}
	@media (max-width: 760px) {
		.header {
			flex-direction: column;
			align-items: flex-start;
			gap: var(--sp-3);
		}
		.title {
			font-size: var(--fs-20);
		}
		.title .name {
			font-size: var(--fs-14);
		}
		.stats {
			width: 100%;
			justify-content: space-between;
			flex-wrap: wrap;
		}
		.sk-header {
			flex-direction: column;
			align-items: flex-start;
		}
	}
</style>
