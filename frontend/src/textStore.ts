import { createStore } from "solid-js/store";
import { CONFIG, DEFAULT_END_YEAR, DEFAULT_START_YEAR } from "./config";
import type { LastRequest, SearchHit } from "./store";

type TextStatus = "idle" | "loading" | "ok" | "error";

interface TextForm {
	query: string;
	startYear: string;
	endYear: string;
	limit: string;
	windowTokens: string;
}

interface TextStore {
	form: TextForm;
	filter: string;
	status: TextStatus;
	error: string;
	warnings: string[];
	hits: SearchHit[];
	elapsedMs: number;
	lastRequest: LastRequest | null;
}

// Import SearchHit from its defining module, if it is not defined here.

const TEXT_KEY = `${CONFIG.storageKey}:text`;

function loadTextForm(): TextForm {
	try {
		const raw: unknown = JSON.parse(localStorage.getItem(TEXT_KEY) || "null");

		if (raw && typeof raw === "object") {
			const form = raw as Record<string, unknown>;

			return {
				query: String(form.query ?? ""),
				startYear: String(form.startYear ?? DEFAULT_START_YEAR),
				endYear: String(form.endYear ?? DEFAULT_END_YEAR),
				limit: String(form.limit ?? "30"),
				windowTokens: String(form.windowTokens ?? "40"),
			};
		}
	} catch {
		/* ignore */
	}

	return {
		query: "",
		startYear: String(DEFAULT_START_YEAR),
		endYear: String(DEFAULT_END_YEAR),
		limit: "30",
		windowTokens: "40",
	};
}

export const [textStore, setTextStore] = createStore<TextStore>({
	form: loadTextForm(),
	filter: "",
	status: "idle",
	error: "",
	warnings: [],
	hits: [],
	elapsedMs: 0,
	lastRequest: null,
});

export function persistTextForm(): void {
	try {
		localStorage.setItem(TEXT_KEY, JSON.stringify({ ...textStore.form }));
	} catch {
		/* ignore */
	}
}
