<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '$api/client';
	import type { BiasRow, EventOut } from '$api/types';
	import BiasGauge from '$components/bias/BiasGauge.svelte';
	import FactorStrip from '$components/bias/FactorStrip.svelte';
	import EmptyState from '$components/primitives/EmptyState.svelte';
	import Skeleton from '$components/primitives/Skeleton.svelte';

	let rows = $state<BiasRow[]>([]);
	let events = $state<EventOut[]>([]);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let weekOf = $state<string | null>(null);
	let marketFilter = $state<'all' | 'physical' | 'financial'>('all');
	let sortBy = $state<'score' | 'confidence' | 'symbol'>('score');

	const filtered = $derived.by(() => {
		let r = marketFilter === 'all' ? rows : rows.filter((x) => x.market_type === marketFilter);
		if (sortBy === 'confidence') r = [...r].sort((a, b) => b.confidence - a.confidence);
		else if (sortBy === 'symbol') r = [...r].sort((a, b) => a.symbol.localeCompare(b.symbol));
		else r = [...r].sort((a, b) => Math.abs(b.score) - Math.abs(a.score));
		return r;
	});

	// sectors ordered by their strongest |score|
	const sectorGroups = $derived.by(() => {
		const groups = new Map<string, BiasRow[]>();
		for (const r of filtered) {
			if (!groups.has(r.sector)) groups.set(r.sector, []);
			groups.get(r.sector)!.push(r);
		}
		return [...groups.entries()].sort(
			(a, b) =>
				Math.max(...b[1].map((r) => Math.abs(r.score))) -
				Math.max(...a[1].map((r) => Math.abs(r.score)))
		);
	});

	const summary = $derived.by(() => {
		const bull = rows.filter((r) => r.score >= 25).length;
		const bear = rows.filter((r) => r.score <= -25).length;
		return { bull, bear, neutral: rows.length - bull - bear, total: rows.length };
	});

	function isoDate(d: Date): string {
		return d.toISOString().slice(0, 10);
	}

	async function load() {
		loading = true;
		error = null;
		try {
			const to = new Date();
			to.setDate(to.getDate() + 14);
			[rows, events] = await Promise.all([
				api.bias(),
				api.calendar({ from: isoDate(new Date()), to: isoDate(to) })
			]);
			weekOf = rows[0]?.date ?? null;
		} catch (e) {
			error = (e as Error).message;
		} finally {
			loading = false;
		}
	}

	onMount(load);
</script>

<svelte:head>
	<title>Command Center · COT_LENS</title>
</svelte:head>

<div class="page">
	<header class="header">
		<div class="title-block">
			<div class="eyebrow">williams framework</div>
			<h1 class="title">Command Center</h1>
			<div class="subtitle">
				Markets ranked by Williams Bias Score — commercials, OI, seasonality, trend, macro
				{#if weekOf}· week of <span class="num">{weekOf}</span>{/if}
			</div>
		</div>
		<div class="summary">
			<div class="summary-cell">
				<div class="cell-num num" data-tone="bull">{summary.bull}</div>
				<div class="cell-label">bullish bias</div>
			</div>
			<div class="summary-cell">
				<div class="cell-num num" data-tone="bear">{summary.bear}</div>
				<div class="cell-label">bearish bias</div>
			</div>
			<div class="summary-cell">
				<div class="cell-num num" data-tone="low">{summary.neutral}</div>
				<div class="cell-label">neutral</div>
			</div>
			<div class="summary-cell">
				<div class="cell-num num">{summary.total}</div>
				<div class="cell-label">markets</div>
			</div>
		</div>
	</header>

	{#if events.length > 0}
		<section class="calendar-strip" aria-label="upcoming macro events">
			{#each events as ev (ev.date + ev.name)}
				<div class="event-chip" class:high={ev.impact === 'high'}>
					<span class="ev-date num">{ev.date.slice(5)}</span>
					<span class="ev-name">{ev.name}</span>
					<span class="ev-markets num">{ev.markets?.length ?? 0} mkts</span>
				</div>
			{/each}
		</section>
	{/if}

	<div class="controls">
		<div class="filter-group">
			{#each ['all', 'physical', 'financial'] as const as f (f)}
				<button class="ctl-btn" class:active={marketFilter === f} onclick={() => (marketFilter = f)}
					>{f}</button
				>
			{/each}
		</div>
		<div class="filter-group">
			<span class="ctl-label">sort</span>
			{#each ['score', 'confidence', 'symbol'] as const as s (s)}
				<button class="ctl-btn" class:active={sortBy === s} onclick={() => (sortBy = s)}
					>{s}</button
				>
			{/each}
		</div>
	</div>

	{#if loading}
		<div class="skeleton-grid">
			{#each Array(10) as _, i (i)}
				<div class="sk-row">
					<Skeleton width="60px" height="14px" />
					<Skeleton width="130px" height="24px" radius="4px" />
					<Skeleton width="96px" height="14px" radius="4px" />
					<Skeleton width="80px" height="14px" radius="999px" />
				</div>
			{/each}
		</div>
	{:else if error}
		<EmptyState variant="error" title="Couldn't load bias table" body={error} retry={load} />
	{:else if rows.length === 0}
		<EmptyState
			variant="empty"
			title="No bias data"
			body="The data bundle is empty. Try refreshing."
		/>
	{:else}
		{#each sectorGroups as [sector, group] (sector)}
			<section class="sector">
				<div class="sector-head">
					<span class="sector-dot" style:--c={`var(--sec-${sector}, var(--ink-faint))`}></span>
					<span class="sector-name">{sector}</span>
					<span class="sector-count num">{group.length}</span>
				</div>
				<div class="table">
					{#each group as r (r.symbol)}
						<a class="row" href={`/market/${r.symbol}`}>
							<div class="cell-market">
								<span class="sym num">{r.symbol}</span>
								<span class="name">{r.name}</span>
							</div>
							<BiasGauge score={r.score} label={r.label} confidence={r.confidence} />
							<FactorStrip factors={r.factors} />
							<span class="regime" data-regime={r.regime}>{r.regime ?? '—'}</span>
							<span class="conf num">{Math.round(r.confidence * 100)}%</span>
							<span class="event">
								{#if r.next_event && r.next_event.days_until != null && r.next_event.days_until <= 14}
									<span class="event-pill" class:imminent={r.next_event.days_until <= 3}>
										{r.next_event.category} in {r.next_event.days_until}d
									</span>
								{/if}
							</span>
						</a>
					{/each}
				</div>
			</section>
		{/each}
	{/if}
</div>

<style>
	.page {
		padding: var(--sp-8) var(--sp-12) var(--sp-12);
		max-width: 1480px;
		margin: 0 auto;
		display: flex;
		flex-direction: column;
		gap: var(--sp-6);
		overflow-y: auto;
		scrollbar-width: thin;
		scrollbar-color: var(--border) transparent;
	}

	.header {
		display: flex;
		justify-content: space-between;
		align-items: flex-end;
		gap: var(--sp-8);
		padding-bottom: var(--sp-4);
		border-bottom: 1px solid var(--border-soft);
	}
	.eyebrow {
		text-transform: uppercase;
		letter-spacing: 0.14em;
		font-size: var(--fs-11);
		color: var(--attn-high);
	}
	.title {
		font-size: var(--fs-40);
		line-height: 1;
		letter-spacing: -0.02em;
		margin: 4px 0 var(--sp-2);
		font-weight: 600;
	}
	.subtitle {
		color: var(--ink-muted);
		font-size: var(--fs-13);
	}

	.summary {
		display: grid;
		grid-template-columns: repeat(4, minmax(80px, auto));
		gap: var(--sp-6);
	}
	.summary-cell {
		text-align: right;
	}
	.cell-num {
		font-size: var(--fs-28);
		font-weight: 500;
	}
	.cell-num[data-tone='bull'] {
		color: var(--long);
	}
	.cell-num[data-tone='bear'] {
		color: var(--short);
	}
	.cell-num[data-tone='low'] {
		color: var(--ink-faint);
	}
	.cell-label {
		font-size: var(--fs-11);
		text-transform: uppercase;
		letter-spacing: 0.1em;
		color: var(--ink-muted);
		margin-top: 2px;
	}

	.calendar-strip {
		display: flex;
		gap: var(--sp-2);
		overflow-x: auto;
		padding: var(--sp-2) 0;
		scrollbar-width: thin;
		flex-shrink: 0;
		min-height: 44px;
	}
	.event-chip {
		flex-shrink: 0;
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
		padding: var(--sp-2) var(--sp-3);
		background: var(--bg-panel);
		border: 1px solid var(--border-soft);
		border-radius: var(--r-md);
		font-size: var(--fs-12);
		white-space: nowrap;
	}
	.event-chip.high {
		border-color: var(--pending);
	}
	.ev-date {
		color: var(--ink-numeric);
	}
	.ev-name {
		color: var(--ink-muted);
	}
	.ev-markets {
		color: var(--ink-faint);
		font-size: var(--fs-11);
	}

	.controls {
		display: flex;
		justify-content: space-between;
		gap: var(--sp-4);
		flex-wrap: wrap;
	}
	.filter-group {
		display: flex;
		gap: var(--sp-1);
		align-items: center;
	}
	.ctl-label {
		font-size: var(--fs-11);
		text-transform: uppercase;
		letter-spacing: 0.1em;
		color: var(--ink-faint);
		margin-right: var(--sp-2);
	}
	.ctl-btn {
		padding: 4px 10px;
		font-size: var(--fs-12);
		background: transparent;
		color: var(--ink-muted);
		border: 1px solid var(--border-soft);
		border-radius: var(--r-sm);
		cursor: pointer;
	}
	.ctl-btn.active {
		background: var(--bg-active);
		color: var(--ink);
		border-color: var(--border);
	}

	.sector {
		display: flex;
		flex-direction: column;
		gap: var(--sp-2);
	}
	.sector-head {
		display: flex;
		align-items: center;
		gap: var(--sp-2);
		font-size: var(--fs-12);
		text-transform: uppercase;
		letter-spacing: 0.1em;
		color: var(--ink-muted);
	}
	.sector-dot {
		width: 8px;
		height: 8px;
		border-radius: 2px;
		background: var(--c);
	}
	.sector-count {
		color: var(--ink-faint);
	}

	.table {
		display: flex;
		flex-direction: column;
		gap: var(--sp-1);
	}
	.row {
		display: grid;
		grid-template-columns: 200px 150px auto 110px 48px 1fr;
		gap: var(--sp-5);
		align-items: center;
		padding: var(--sp-3) var(--sp-4);
		background: var(--bg-panel);
		border: 1px solid var(--border-soft);
		border-radius: var(--r-md);
		text-decoration: none;
		color: inherit;
		transition: background 0.12s ease;
	}
	.row:hover {
		background: var(--bg-hover);
	}
	.cell-market {
		display: flex;
		flex-direction: column;
		gap: 1px;
		min-width: 0;
	}
	.sym {
		font-weight: 700;
		color: var(--ink);
		font-size: var(--fs-13);
	}
	.name {
		color: var(--ink-muted);
		font-size: var(--fs-12);
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.regime {
		font-size: var(--fs-12);
		color: var(--ink-muted);
		text-transform: capitalize;
	}
	.regime[data-regime='accumulation'] {
		color: var(--long);
	}
	.regime[data-regime='distribution'] {
		color: var(--short);
	}
	.regime[data-regime='trending'] {
		color: var(--pending);
	}
	.conf {
		color: var(--ink-faint);
		font-size: var(--fs-12);
		text-align: right;
	}
	.event {
		text-align: right;
	}
	.event-pill {
		font-size: var(--fs-11);
		padding: 2px 8px;
		border-radius: 999px;
		border: 1px solid var(--border);
		color: var(--ink-muted);
		white-space: nowrap;
	}
	.event-pill.imminent {
		border-color: var(--pending);
		color: var(--pending);
	}

	.skeleton-grid {
		display: flex;
		flex-direction: column;
		gap: var(--sp-2);
	}
	.sk-row {
		display: grid;
		grid-template-columns: 200px 150px 120px 1fr;
		gap: var(--sp-5);
		align-items: center;
		padding: var(--sp-3) var(--sp-4);
		background: var(--bg-panel);
		border: 1px solid var(--border-soft);
		border-radius: var(--r-md);
	}

	@media (max-width: 1100px) {
		.page {
			padding: var(--sp-6);
		}
		.header {
			flex-direction: column;
			align-items: flex-start;
			gap: var(--sp-4);
		}
		.summary {
			grid-template-columns: repeat(4, 1fr);
			width: 100%;
		}
		.summary-cell {
			text-align: left;
		}
		.row {
			grid-template-columns: 150px 140px auto 1fr;
		}
		.conf,
		.event {
			display: none;
		}
	}
	@media (max-width: 700px) {
		.page {
			padding: var(--sp-4);
		}
		.title {
			font-size: var(--fs-28);
		}
		.summary {
			grid-template-columns: repeat(2, 1fr);
			gap: var(--sp-3);
		}
		.row {
			grid-template-columns: 110px 1fr;
		}
		.regime {
			display: none;
		}
	}
</style>
