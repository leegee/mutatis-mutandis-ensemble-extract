import { createStore } from "solid-js/store";
import { CONFIG, DEFAULT_END_YEAR, DEFAULT_START_YEAR } from "./config";
import type { CorpusRecord } from "./helpers";

export type Representation = "l8" | "mean4";

export type SourceMode = "text" | "vector";

export type PaneStatus = "idle" | "loading" | "ok" | "error";

export type SearchSource = {
	mode: SourceMode;
	text: string;
	vectorId: string;
	vectorLabel: string;
};

export type PaneForm = {
	representation: Representation;
	scale: string;
	startYear: number;
	endYear: number;
	limit: string;
	beta: string;
	overfetch: string;
	exact: boolean;
};

export type Negative = {
	id: string;
	year: number;
	snippet: string;
};

// Placeholder: refine against the actual API response schema.
export type SearchHit = {
	// [key: string]: unknown;
	distance: number;
	id: string;
	passage_id: string;
	rank: number;
	score: number;
	snippet: string;
	year: number; // ?
	sim_q: number;
	sim_neg: number;
	match_start: number;
	match_end: number;
} & CorpusRecord;

// TODO: refine against the actual API request schema.
export type LastRequest = {
	vector_id: string;
	query: string;
};

export type Pane = {
	id: string;
	label: string;
	source: SearchSource;
	form: PaneForm;
	negatives: Negative[];
	filter: string;
	status: PaneStatus;
	error: string;
	warnings: string[];
	hits: SearchHit[];
	elapsedMs: number;
	lastRequest: LastRequest | null;
};

export type PaneSeed = Omit<Partial<Pane>, "source" | "form"> & {
	source?: Partial<SearchSource>;
	form?: Partial<PaneForm>;
};

export type AppStore = {
	panes: Pane[];
	representations: Representation[];
	scales: string[];
	apiOk: boolean | null;
	apiError: string;
};

/*
 * Pane creation
 */

let paneSeq = 0;

export function newPane(seed: PaneSeed = {}): Pane {
	const n = ++paneSeq;

	return {
		id: `p${n}`,
		label: seed.label ?? String.fromCharCode(65 + ((n - 1) % 26)),

		// What we are searching for: free text, or "passages like this one".
		source: {
			mode: "text",
			text: "",
			vectorId: "",
			vectorLabel: "",
			...seed.source,
		},

		form: {
			representation: "l8",
			scale: "", // "" = all scales
			startYear: Number(DEFAULT_START_YEAR),
			endYear: Number(DEFAULT_END_YEAR),
			limit: "30",
			beta: "0.5",
			overfetch: "5",
			exact: true,
			...seed.form,
		},

		negatives: seed.negatives ?? [], // [{id, year, snippet}]
		filter: "", // client-side results filter (not persisted, not in URL)

		// Results of the last request:
		status: "idle",
		error: "",
		warnings: [],
		hits: [],
		elapsedMs: 0,
		lastRequest: null,
	};
}

/*
 *  Persistence
 */

function loadSaved(): Pane[] | null {
	try {
		const arr: unknown = JSON.parse(
			localStorage.getItem(CONFIG.storageKey) || "null",
		);

		if (!Array.isArray(arr) || !arr.length) return null;

		return (arr as PaneSeed[]).slice(0, CONFIG.maxPanes).map(newPane);
	} catch {
		return null;
	}
}

/*
 * Store
 */

export const [store, setStore] = createStore<AppStore>({
	panes: loadSaved() ?? [newPane()],
	representations: ["l8", "mean4"],

	// Fallback until /scales answers (see checkApi).
	scales: ["local", "medium", "broad"],

	apiOk: null, // null = unknown, true/false after the health check
	apiError: "",
});

export const pane = (id: string): Pane | undefined =>
	store.panes.find((p) => p.id === id);

/**
 * Shallow-merge into one pane (or into pane.<key> when a path is given).
 *
 * Examples:
 *   update(id, { label: "B" });
 *   update(id, "form", "limit", "50");
 */
export function update(
	id: string,
	...args: [Partial<Pane>] | [keyof Pane, unknown]
): void {
	if (args.length === 1) {
		setStore("panes", (p) => p.id === id, args[0]);
	} else {
		const [key, value] = args;
		// biome-ignore lint/suspicious/noExplicitAny: <Whyever not>
		setStore("panes", (p) => p.id === id, key, value as unknown as any);
	}
}
