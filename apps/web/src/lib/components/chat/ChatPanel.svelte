<script lang="ts">
	import { tick } from 'svelte';
	import { fly, fade } from 'svelte/transition';
	import { api } from '$api/client';
	import type { ChatMessage } from '$api/types';
	import { chatPanel } from '$state/chatPanel.svelte';

	interface Message {
		role: 'user' | 'assistant';
		content: string;
		cited: string[];
		loading?: boolean;
		error?: boolean;
	}

	let messages = $state<Message[]>([]);
	let input = $state('');
	let sending = $state(false);
	let scrollEl: HTMLElement | undefined = $state();
	let inputEl: HTMLTextAreaElement | undefined = $state();
	let contextDate = $state<string | null>(null);

	const QUICK_STARTS = [
		'Which markets have the strongest Williams bias right now?',
		'What are the 3 most interesting setups right now?',
		'Which energy markets have extreme commercial positioning?',
		'Compare the current grain complex COT picture.',
		'Which FX pairs have the biggest institutional divergences?',
		'What macro events this week are most relevant to metals?'
	];

	async function send() {
		const text = input.trim();
		if (!text || sending) return;
		input = '';
		sending = true;

		messages.push({ role: 'user', content: text, cited: [] });
		messages.push({ role: 'assistant', content: '', cited: [], loading: true });
		await scrollToBottom();

		try {
			const history: ChatMessage[] = messages
				.filter((m) => !m.loading)
				.map((m) => ({ role: m.role, content: m.content }));
			history.push({ role: 'user', content: text });

			const resp = await api.chat(history);
			contextDate = resp.context_date;

			const idx = messages.findLastIndex((m) => m.loading);
			if (idx !== -1) {
				messages[idx] = {
					role: 'assistant',
					content: resp.reply,
					cited: resp.cited_markets,
					loading: false
				};
			}
		} catch (e) {
			const idx = messages.findLastIndex((m) => m.loading);
			if (idx !== -1) {
				messages[idx] = {
					role: 'assistant',
					content: `Error: ${(e as Error).message}`,
					cited: [],
					loading: false,
					error: true
				};
			}
		} finally {
			sending = false;
			await scrollToBottom();
			inputEl?.focus();
		}
	}

	async function scrollToBottom() {
		await tick();
		scrollEl?.scrollTo({ top: scrollEl.scrollHeight, behavior: 'smooth' });
	}

	function onKeydown(e: KeyboardEvent) {
		if (e.key === 'Enter' && !e.shiftKey) {
			e.preventDefault();
			send();
		}
	}

	function onGlobalKeydown(e: KeyboardEvent) {
		if (e.key === 'Escape' && chatPanel.open) chatPanel.close();
	}

	function usePrompt(p: string) {
		input = p;
		inputEl?.focus();
	}

	function renderContent(text: string): string {
		let html = text.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
		const known = new Set(['CL','NG','RB','HO','BZ','GC','SI','HG','PL','PA','ALI',
			'ZC','ZS','ZW','KE','ZO','ZM','ZL','ZR','CC','KC','CT','SB','OJ','LBS',
			'LE','GF','HE','ES','NQ','YM','RTY','MES','MNQ','NIY',
			'ZB','ZN','ZF','ZT','FF','SR3',
			'EURUSD','GBPUSD','JPYUSD','AUDUSD','CADUSD','CHFUSD','NZDUSD',
			'MXNUSD','BRLUSD','NOKUSD','SEKUSD']);
		html = html.replace(/\b([A-Z]{2,7})\b/g, (match) =>
			known.has(match)
				? `<a href="/market/${match}" class="sym-chip" data-sveltekit-preload-data="hover">${match}</a>`
				: match
		);
		html = html.replace(/\n/g, '<br>');
		return html;
	}
</script>

<svelte:window onkeydown={onGlobalKeydown} />

{#if chatPanel.open}
	<div
		class="backdrop"
		transition:fade={{ duration: 150 }}
		onclick={() => chatPanel.close()}
		onkeydown={(e) => e.key === 'Enter' && chatPanel.close()}
		role="button"
		tabindex="-1"
		aria-label="Close chat"
	></div>
	<aside class="panel" transition:fly={{ x: 440, duration: 220 }} aria-label="AI analyst chat">
		<header class="chat-header">
			<div>
				<div class="eyebrow">AI analyst</div>
				<h2 class="title">Chat</h2>
			</div>
			<div class="header-right">
				{#if contextDate}
					<span class="ctx-date num">data: {contextDate}</span>
				{/if}
				<button class="close-btn" onclick={() => chatPanel.close()} aria-label="Close">✕</button>
			</div>
		</header>

		<div class="messages" bind:this={scrollEl}>
			{#if messages.length === 0}
				<div class="welcome">
					<div class="welcome-title">Ask me anything about COT positioning</div>
					<div class="welcome-sub">
						Grounded in live data, including each market's Williams Bias factors.
					</div>
					<div class="quick-starts">
						{#each QUICK_STARTS as p (p)}
							<button class="qs-btn" onclick={() => usePrompt(p)}>{p}</button>
						{/each}
					</div>
				</div>
			{:else}
				{#each messages as msg, i (i)}
					<div
						class="msg"
						class:user={msg.role === 'user'}
						class:assistant={msg.role === 'assistant'}
						class:error-msg={msg.error}
					>
						<div class="msg-body">
							{#if msg.loading}
								<div class="typing-indicator"><span></span><span></span><span></span></div>
							{:else}
								<!-- eslint-disable-next-line svelte/no-at-html-tags -->
								<div class="msg-text">{@html renderContent(msg.content)}</div>
								{#if msg.cited.length > 0 && msg.role === 'assistant'}
									<div class="cited">
										{#each [...new Set(msg.cited)].slice(0, 8) as sym (sym)}
											<a
												href="/market/{sym}"
												class="cited-chip num"
												data-sveltekit-preload-data="hover">{sym}</a
											>
										{/each}
									</div>
								{/if}
							{/if}
						</div>
					</div>
				{/each}
			{/if}
		</div>

		<div class="input-bar">
			<textarea
				bind:this={inputEl}
				bind:value={input}
				onkeydown={onKeydown}
				placeholder="Ask about positioning… (Enter to send)"
				class="input-field"
				rows={2}
				disabled={sending}
			></textarea>
			<button class="send-btn" onclick={send} disabled={sending || !input.trim()}>
				{sending ? '…' : '↑'}
			</button>
		</div>
		<div class="disclaimer">Positioning analysis, not financial advice.</div>
	</aside>
{/if}

<style>
	.backdrop {
		position: fixed;
		inset: 0;
		background: rgba(0, 0, 0, 0.45);
		z-index: 90;
	}
	.panel {
		position: fixed;
		top: 0;
		right: 0;
		bottom: 0;
		width: min(440px, 100vw);
		background: var(--bg-canvas);
		border-left: 1px solid var(--border);
		z-index: 91;
		display: flex;
		flex-direction: column;
		min-height: 0;
	}
	.chat-header {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		padding: var(--sp-4) var(--sp-4) var(--sp-3);
		border-bottom: 1px solid var(--border-soft);
		flex-shrink: 0;
	}
	.eyebrow { font-size: var(--fs-11); text-transform: uppercase; letter-spacing: .06em; color: var(--ink-faint); }
	.title { font-size: var(--fs-16); font-weight: 600; margin: 2px 0 0; }
	.header-right { display: flex; align-items: center; gap: var(--sp-3); }
	.ctx-date { font-size: 10px; color: var(--ink-faint); }
	.close-btn {
		background: transparent;
		border: 1px solid var(--border);
		border-radius: var(--r-sm);
		color: var(--ink-muted);
		width: 26px;
		height: 26px;
		cursor: pointer;
	}
	.close-btn:hover { color: var(--ink); border-color: var(--ink-faint); }
	.messages { flex: 1; overflow-y: auto; padding: var(--sp-4); display: flex; flex-direction: column; gap: var(--sp-3); scrollbar-width: thin; scrollbar-color: var(--border) transparent; }
	.welcome { display: flex; flex-direction: column; gap: var(--sp-4); padding: var(--sp-6) var(--sp-2); text-align: left; }
	.welcome-title { font-size: var(--fs-14); font-weight: 600; }
	.welcome-sub { font-size: var(--fs-12); color: var(--ink-muted); }
	.quick-starts { display: flex; flex-direction: column; gap: var(--sp-2); }
	.qs-btn { padding: 7px 12px; border-radius: var(--r-sm); border: 1px solid var(--border); background: var(--bg-panel); font-size: var(--fs-12); color: var(--ink-muted); cursor: pointer; text-align: left; transition: border-color .12s, color .12s; }
	.qs-btn:hover { border-color: var(--zone-a2); color: var(--ink); }
	.msg { display: flex; }
	.msg.user { justify-content: flex-end; }
	.msg-body { display: flex; flex-direction: column; gap: 6px; max-width: 92%; }
	.msg.user .msg-text { background: var(--zone-a2); color: #0a0a0b; padding: 9px 12px; border-radius: 12px 12px 4px 12px; font-size: var(--fs-12); line-height: 1.55; }
	.msg.assistant .msg-text { background: var(--bg-panel); border: 1px solid var(--border); padding: 10px 12px; border-radius: 4px 12px 12px 12px; font-size: var(--fs-12); line-height: 1.65; color: var(--ink-muted); }
	.msg.assistant .msg-text :global(strong) { color: var(--ink); }
	.msg.assistant .msg-text :global(.sym-chip) { display: inline-flex; align-items: center; padding: 1px 5px; border-radius: 4px; font-size: 10px; font-family: var(--font-mono); font-weight: 700; background: rgba(79,209,197,.12); color: var(--zone-a3); border: 1px solid rgba(79,209,197,.3); text-decoration: none; margin: 0 1px; }
	.error-msg .msg-text { border-color: rgba(255,90,95,.3) !important; background: rgba(255,90,95,.06) !important; color: var(--short) !important; }
	.cited { display: flex; gap: 4px; flex-wrap: wrap; }
	.cited-chip { font-size: 10px; font-family: var(--font-mono); padding: 2px 7px; border-radius: 99px; background: rgba(79,209,197,.08); color: var(--zone-a3); border: 1px solid rgba(79,209,197,.2); text-decoration: none; }
	.typing-indicator { display: flex; gap: 4px; align-items: center; padding: 10px 12px; background: var(--bg-panel); border: 1px solid var(--border); border-radius: 4px 12px 12px 12px; }
	.typing-indicator span { width: 6px; height: 6px; border-radius: 50%; background: var(--ink-faint); animation: bounce 1.2s infinite; }
	.typing-indicator span:nth-child(2) { animation-delay: .2s; }
	.typing-indicator span:nth-child(3) { animation-delay: .4s; }
	@keyframes bounce { 0%,60%,100%{transform:translateY(0)} 30%{transform:translateY(-6px)} }
	.input-bar { display: flex; gap: var(--sp-2); padding: var(--sp-3) var(--sp-4); border-top: 1px solid var(--border-soft); flex-shrink: 0; }
	.input-field { flex: 1; background: var(--bg-panel); border: 1px solid var(--border); border-radius: var(--r-md); color: var(--ink); font: inherit; font-size: var(--fs-12); line-height: 1.5; padding: 8px 12px; resize: none; outline: none; scrollbar-width: thin; }
	.input-field:focus { border-color: var(--zone-a2); }
	.input-field:disabled { opacity: 0.5; }
	.send-btn { width: 38px; height: 38px; border-radius: var(--r-sm); background: var(--zone-a2); color: #0a0a0b; border: none; font-size: 16px; font-weight: 700; cursor: pointer; flex-shrink: 0; align-self: flex-end; }
	.send-btn:disabled { opacity: 0.35; cursor: not-allowed; }
	.disclaimer { text-align: center; font-size: 10px; color: var(--ink-faint); padding: 0 var(--sp-4) var(--sp-3); flex-shrink: 0; }
</style>
