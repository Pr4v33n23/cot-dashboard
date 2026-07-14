/**
 * Chat slide-over panel state — toggled from the sidebar, available on
 * every page. Svelte 5 runes, same idiom as universe.svelte.ts.
 */

class ChatPanelState {
	open = $state(false);

	toggle() {
		this.open = !this.open;
	}

	close() {
		this.open = false;
	}
}

export const chatPanel = new ChatPanelState();
