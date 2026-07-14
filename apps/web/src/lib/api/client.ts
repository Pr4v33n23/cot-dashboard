/**
 * Typed fetch client for the COT_LENS_v1 origin server.
 *
 * Goes through Vite's /api proxy in dev (-> http://127.0.0.1:8000),
 * and through a Cloudflare worker in prod (deferred to Phase 3).
 */

import type {
	AlertRule,
	AlertTrigger,
	AnaloguesResponse,
	ArticleResponse,
	ChatMessage,
	ChatResponse,
	ContractMeta,
	CorrelationResponse,
	DivergenceRow,
	ExtremesRow,
	HeatmapResponse,
	MarketDetail,
	NewsResponse,
	SeasonalityResponse,
	StatusResponse,
	TodayRow,
	RetailSentimentResponse, RegimeResponse, SynthesisResponse, DigestResponse,
	BiasRow, BiasDetail, EventOut, EvidenceResponse,
} from './types';

const BASE = '/api';

class ApiError extends Error {
	constructor(public status: number, message: string) {
		super(message);
	}
}

async function get<T>(path: string): Promise<T> {
	const res = await fetch(`${BASE}${path}`, { headers: { Accept: 'application/json' } });
	if (!res.ok) throw new ApiError(res.status, `${res.status} ${res.statusText} on ${path}`);
	return (await res.json()) as T;
}

async function post<T>(path: string, body: unknown): Promise<T> {
	const res = await fetch(`${BASE}${path}`, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
		body: JSON.stringify(body),
	});
	if (!res.ok) throw new ApiError(res.status, `${res.status} ${res.statusText} on POST ${path}`);
	return (await res.json()) as T;
}

export const api = {
	status: () => get<StatusResponse>('/status'),
	universe: () => get<ContractMeta[]>('/universe'),
	today: () => get<TodayRow[]>('/today'),
	market: (symbol: string, opts?: { from?: string; to?: string }) => {
		const qs = new URLSearchParams();
		if (opts?.from) qs.set('from', opts.from);
		if (opts?.to) qs.set('to', opts.to);
		const suffix = qs.toString() ? `?${qs}` : '';
		return get<MarketDetail>(`/market/${symbol}${suffix}`);
	},
	heatmap: (weekOf?: string) =>
		get<HeatmapResponse>(`/heatmap${weekOf ? `?week_of=${weekOf}` : ''}`),
	divergence: (week: string) => get<DivergenceRow[]>(`/divergence/${week}`),
	newsForSymbol: (symbol: string, opts?: { from?: string; to?: string; limit?: number }) => {
		const qs = new URLSearchParams();
		if (opts?.from) qs.set('from', opts.from);
		if (opts?.to) qs.set('to', opts.to);
		if (opts?.limit) qs.set('limit', String(opts.limit));
		const suffix = qs.toString() ? `?${qs}` : '';
		return get<NewsResponse>(`/news/${symbol}${suffix}`);
	},
	news: (opts?: { from?: string; to?: string; limit?: number }) => {
		const qs = new URLSearchParams();
		if (opts?.from) qs.set('from', opts.from);
		if (opts?.to) qs.set('to', opts.to);
		if (opts?.limit) qs.set('limit', String(opts.limit));
		const suffix = qs.toString() ? `?${qs}` : '';
		return get<NewsResponse>(`/news${suffix}`);
	},
	article: (url: string) =>
		get<ArticleResponse>(`/article?url=${encodeURIComponent(url)}`),
	retailSentiment: (symbol: string) =>
		get<RetailSentimentResponse>(`/retail-sentiment/${symbol}`),
	regime: (symbol: string) =>
		get<RegimeResponse>(`/regime/${symbol}`),
	synthesis: (symbol: string) =>
		get<SynthesisResponse>(`/synthesis/${symbol}`),
	digest: () =>
		get<DigestResponse>('/intelligence/digest'),
	newsAllMacro: (opts?: { limit?: number }) => {
		const qs = new URLSearchParams();
		qs.set('macro_only', 'true');
		if (opts?.limit) qs.set('limit', String(opts.limit));
		return get<NewsResponse>(`/news?${qs}`);
	},
	chat: (messages: ChatMessage[]) =>
		post<ChatResponse>('/chat', { messages }),
	extremes: () => get<ExtremesRow[]>('/extremes'),
	analogues: (symbol: string) => get<AnaloguesResponse>(`/analogues/${symbol}`),
	alerts: {
		list: () => get<AlertRule[]>('/alerts'),
		create: (rule: AlertRule) => post<AlertRule>('/alerts', rule),
		delete: (id: string) => fetch(`${BASE}/alerts/${id}`, { method: 'DELETE' }),
		check: () => post<AlertTrigger[]>('/alerts/check', {}),
	},
	seasonality: (symbol: string) => get<SeasonalityResponse>(`/seasonality/${symbol}`),
	correlation: (window?: number) =>
		get<CorrelationResponse>(`/correlation${window ? `?window=${window}` : ''}`),
	bias: () => get<BiasRow[]>('/bias'),
	biasDetail: (symbol: string) => get<BiasDetail>(`/bias/${symbol}`),
	calendar: (opts?: { from?: string; to?: string; symbol?: string }) => {
		const qs = new URLSearchParams();
		if (opts?.from) qs.set('from', opts.from);
		if (opts?.to) qs.set('to', opts.to);
		if (opts?.symbol) qs.set('symbol', opts.symbol);
		const suffix = qs.toString() ? `?${qs}` : '';
		return get<EventOut[]>(`/calendar${suffix}`);
	},
	evidence: () => get<EvidenceResponse>('/evidence'),
};

export { ApiError };
