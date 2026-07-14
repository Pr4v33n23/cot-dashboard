<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '$api/client';
	import type { BiasRow, EventOut, DigestResponse } from '$api/types';
	import RegimeMap from '$components/macro/RegimeMap.svelte';
	import CorrelationMatrix from '$components/macro/CorrelationMatrix.svelte';
	import EmptyState from '$components/primitives/EmptyState.svelte';
	import Skeleton from '$components/primitives/Skeleton.svelte';

	let rows = $state<BiasRow[]>([]);
	let events = $state<EventOut[]>([]);
	let digest = $state<DigestResponse | null>(null);
	let loading = $state(true);
	let error = $state<string | null>(null);
	let digestError = $state<string | null>(null);

	function isoDate(d: Date): string {
		return d.toISOString().slice(0, 10);
	}

	async function load() {
		loading = true;
		error = null;
		try {
			const to = new Date();
			to.setDate(to.getDate() + 60);
			[rows, events] = await Promise.all([
				api.bias(),
				api.calendar({ from: isoDate(new Date()), to: isoDate(to) })
			]);
		} catch (e) {
			error = (e as Error).message;
		} finally {
			loading = false;
		}
		try {
			digest = await api.digest();
		} catch (e) {
			digestError = (e as Error).message;
		}
	}

	onMount(load);

	function signalClass(signal: string) {
		if (signal === 'bullish') return 'sig-bull';
		if (signal === 'bearish') return 'sig-bear';
		return 'sig-neu';
	}
</script>

<svelte:head><title>Macro & Regime · COT_LENS</title></svelte:head>

<div class="page">
	<header class="header">
		<div>
			<div class="eyebrow">context</div>
			<h1 class="title">Macro &amp; Regime</h1>
			<div class="subtitle">
				Market regimes, the economic calendar, cross-market correlation, and the weekly digest
			</div>
		</div>
	</header>

	{#if loading}
		<div class="skeleton-stack">
			{#each Array(8) as _, i (i)}
				<Skeleton width="100%" height="18px" />
			{/each}
		</div>
	{:else if error}
		<EmptyState variant="error" title="Couldn't load macro view" body={error} retry={load} />
	{:else}
		<section class="section">
			<h2 class="section-title">Regime map</h2>
			<RegimeMap {rows} />
		</section>

		<section class="section">
			<h2 class="section-title">Economic calendar · next 60 days</h2>
			{#if events.length === 0}
				<div class="empty-text">No scheduled events in window.</div>
			{:else}
				<div class="cal-table">
					{#each events as ev (ev.date + ev.name)}
						<div class="cal-row">
							<span class="cal-date num">{ev.date}</span>
							<span class="cal-impact" class:high={ev.impact === 'high'}>{ev.impact}</span>
							<span class="cal-name">{ev.name}</span>
							<span class="cal-markets">
								{#each (ev.markets ?? []).slice(0, 8) as m (m)}
									<a class="mkt-link num" href={`/market/${m}`}>{m}</a>
								{/each}
								{#if (ev.markets?.length ?? 0) > 8}
									<span class="more num">+{(ev.markets?.length ?? 0) - 8}</span>
								{/if}
							</span>
						</div>
					{/each}
				</div>
			{/if}
		</section>

		<section class="section">
			<CorrelationMatrix />
		</section>

		<section class="section">
			<h2 class="section-title">AI weekly digest</h2>
			{#if digest}
				<div class="digest-card">
					<div class="card-label">This week's macro narrative</div>
					<p class="narrative">{digest.macro_narrative || '—'}</p>
				</div>
				{#if digest.sector_signals?.length}
					<div class="digest-card">
						<div class="card-label">Sector signals</div>
						{#each digest.sector_signals as s (s.sector)}
							<div class="sector-row">
								<span class="sec-dot" style:background={`var(--sec-${s.sector})`}></span>
								<span class="sec-name">{s.sector}</span>
								<span class="sec-summary">{s.summary}</span>
								<span class="sec-signal {signalClass(s.signal)}">
									{s.signal === 'bullish' ? '↑' : s.signal === 'bearish' ? '↓' : '→'}
									{s.signal}
								</span>
							</div>
						{/each}
					</div>
				{/if}
			{:else if digestError}
				<div class="empty-text">Digest unavailable: {digestError}</div>
			{:else}
				<div class="empty-text">No digest generated yet.</div>
			{/if}
		</section>
	{/if}
</div>

<style>
	.page {
		padding: var(--sp-8) var(--sp-6) var(--sp-12);
		max-width: 1300px;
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
	}
	.skeleton-stack {
		display: flex;
		flex-direction: column;
		gap: var(--sp-3);
	}
	.empty-text {
		color: var(--ink-faint);
		font-size: var(--fs-13);
	}

	.cal-table {
		display: flex;
		flex-direction: column;
	}
	.cal-row {
		display: grid;
		grid-template-columns: 92px 64px minmax(180px, 1fr) 2fr;
		gap: var(--sp-4);
		align-items: center;
		padding: var(--sp-2) var(--sp-3);
		border-bottom: 1px solid var(--border-soft);
		font-size: var(--fs-13);
	}
	.cal-date {
		color: var(--ink-numeric);
	}
	.cal-impact {
		font-size: var(--fs-11);
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--ink-faint);
	}
	.cal-impact.high {
		color: var(--pending);
	}
	.cal-name {
		color: var(--ink-muted);
	}
	.cal-markets {
		display: flex;
		gap: var(--sp-2);
		flex-wrap: wrap;
	}
	.mkt-link {
		color: var(--ink);
		text-decoration: none;
		font-size: var(--fs-12);
		padding: 1px 6px;
		border: 1px solid var(--border-soft);
		border-radius: 999px;
	}
	.mkt-link:hover {
		border-color: var(--attn-high);
		color: var(--attn-high);
	}
	.more {
		color: var(--ink-faint);
		font-size: var(--fs-12);
	}

	.digest-card {
		background: var(--bg-panel);
		border: 1px solid var(--border-soft);
		border-radius: var(--r-md);
		padding: var(--sp-4);
		display: flex;
		flex-direction: column;
		gap: var(--sp-3);
	}
	.card-label {
		font-size: var(--fs-11);
		text-transform: uppercase;
		letter-spacing: 0.1em;
		color: var(--ink-faint);
	}
	.narrative {
		font-size: var(--fs-14);
		line-height: 1.6;
		color: var(--ink);
		margin: 0;
	}
	.sector-row {
		display: grid;
		grid-template-columns: 8px 80px 1fr auto;
		gap: var(--sp-3);
		align-items: center;
		font-size: var(--fs-13);
	}
	.sec-dot {
		width: 8px;
		height: 8px;
		border-radius: 2px;
	}
	.sec-name {
		text-transform: capitalize;
		color: var(--ink);
	}
	.sec-summary {
		color: var(--ink-muted);
		font-size: var(--fs-12);
	}
	.sec-signal {
		font-size: var(--fs-12);
	}
	.sig-bull {
		color: var(--long);
	}
	.sig-bear {
		color: var(--short);
	}
	.sig-neu {
		color: var(--ink-faint);
	}
</style>
