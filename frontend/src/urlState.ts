import { DEFAULT_END_YEAR, DEFAULT_START_YEAR } from "./config";
import { pane, store, update } from "./store";
import { setTextStore, textStore } from "./textStore";

// Derive types from the existing stores.
type Pane = (typeof store.panes)[number];
type PaneId = Pane["id"];
type PaneForm = Pane["form"];
type Negative = NonNullable<Pane["negatives"]>[number];
type TextForm = typeof textStore.form;

export type SearchMode = "text" | "semantic" | "cluster";
type LeavingMode = SearchMode;

type Navigate = (to: string) => void;

interface SharedParams {
	q?: string;
	from?: string;
	to?: string;
	limit?: string;
}

interface SemanticParams extends SharedParams {
	vid?: string;
	vl?: string;
	rep?: string;
	scale?: string;
	beta?: string;
	overfetch?: string;
	neg?: string[];
}

interface TextParams extends SharedParams {
	window?: string;
}

/** When true, App should not re-apply route params (we just wrote them). */
export const routeSync: { suppressApply: boolean } = {
	suppressApply: false,
};

/** Param names used by both Semantic and Text modes. */
export const SHARED_PARAM_KEYS: readonly string[] = [
	"q",
	"from",
	"to",
	"limit",
];

const DEFAULTS: {
	from: string;
	to: string;
	limit: string;
	rep: string;
	scale: string;
	exact: boolean;
	beta: string;
	overfetch: string;
	window: string;
} = {
	from: String(DEFAULT_START_YEAR),
	to: String(DEFAULT_END_YEAR),
	limit: "30",
	rep: "l8",
	scale: "",
	exact: true,
	beta: "0.5",
	overfetch: "5",
	window: "40",
};

/** Stable string form of URLSearchParams (sorted keys). */
export function canonicalParams(sp: URLSearchParams): string {
	const keys = [...new Set([...sp.keys()])].sort();
	const out = new URLSearchParams();

	for (const k of keys) {
		for (const v of sp.getAll(k)) {
			out.append(k, v);
		}
	}

	return out.toString();
}

function setIfNotDefault(
	sp: URLSearchParams,
	key: string,
	value: unknown,
	defaultValue: unknown,
): void {
	const v = value == null ? "" : String(value).trim();

	if (!v) return;
	if (defaultValue != null && v === String(defaultValue)) return;

	sp.set(key, v);
}

/** Copy only the shared keys from any params object. */
export function pickSharedParams(params: URLSearchParams): URLSearchParams {
	const sp = new URLSearchParams();
	const q = params.get("q")?.trim();

	if (q) sp.set("q", q);

	setIfNotDefault(sp, "from", params.get("from"), DEFAULTS.from);
	setIfNotDefault(sp, "to", params.get("to"), DEFAULTS.to);
	setIfNotDefault(sp, "limit", params.get("limit"), DEFAULTS.limit);

	return sp;
}

/**
 * Shared fields from the mode we're leaving (so current form values win).
 */
export function sharedParamsFromStores(leaving: LeavingMode): URLSearchParams {
	const sp = new URLSearchParams();
	const first = store.panes[0];

	let q = "";
	let from = DEFAULTS.from;
	let to = DEFAULTS.to;
	let limit = DEFAULTS.limit;

	if (leaving === "text") {
		q = (textStore.form.query || "").trim();
		from = textStore.form.startYear || DEFAULTS.from;
		to = textStore.form.endYear || DEFAULTS.to;
		limit = textStore.form.limit || DEFAULTS.limit;

		if (!q && first?.source?.mode === "text") {
			q = (first.source.text || "").trim();
		}
	} else {
		if (first?.source?.mode === "text") {
			q = (first.source.text || "").trim();
		} else if (!(first?.source?.mode === "vector" && first.source.vectorId)) {
			q = (textStore.form.query || "").trim();
		}

		from = String(
			first?.form?.startYear || textStore.form.startYear || DEFAULTS.from,
		);

		to = String(first?.form?.endYear || textStore.form.endYear || DEFAULTS.to);

		limit = first?.form?.limit || textStore.form.limit || DEFAULTS.limit;
	}

	if (q) sp.set("q", q);

	setIfNotDefault(sp, "from", from, DEFAULTS.from);
	setIfNotDefault(sp, "to", to, DEFAULTS.to);
	setIfNotDefault(sp, "limit", limit, DEFAULTS.limit);

	return sp;
}

/**
 * Switch Semantic ↔ Text while keeping shared params (q, from, to, limit).
 *
 * @param mode Target mode.
 * @param currentPath Current pathname from useLocation().
 * @param navigate Router navigate function from useNavigate().
 */
export function navigateMode(
	mode: SearchMode,
	currentPath: string,
	navigate: Navigate,
): void {
	const path =
		mode === "text" ? "/text" : mode === "cluster" ? "/cluster" : "/search";

	const leaving: LeavingMode =
		currentPath === "/text"
			? "text"
			: currentPath === "/cluster"
				? "cluster"
				: "semantic";

	const shared = sharedParamsFromStores(leaving);

	// Keep the scale selection when returning to Semantic.
	if (mode === "semantic") {
		const sc = store.panes[0]?.form.scale;
		if (sc) shared.set("scale", sc);
	}

	const query = shared.toString();
	const target = query ? `${path}?${query}` : path;

	// The form already contains the current values, so the route-change
	// effect should not re-apply the URL over them.
	routeSync.suppressApply = true;

	navigate(target);
}

/**
 * Build URL parameters from a semantic pane.
 */
export function semanticParamsFromPane(p: Pane | undefined): URLSearchParams {
	const sp = new URLSearchParams();

	if (!p) return sp;

	if (p.source.mode === "vector" && p.source.vectorId) {
		sp.set("vid", p.source.vectorId);

		if (p.source.vectorLabel) {
			sp.set("vl", p.source.vectorLabel.slice(0, 120));
		}
	} else {
		const q = (p.source.text || "").trim();
		if (q) sp.set("q", q);
	}

	const f = p.form;

	setIfNotDefault(sp, "rep", f.representation, DEFAULTS.rep);
	setIfNotDefault(sp, "scale", f.scale, DEFAULTS.scale);
	setIfNotDefault(sp, "from", f.startYear, DEFAULTS.from);
	setIfNotDefault(sp, "to", f.endYear, DEFAULTS.to);
	setIfNotDefault(sp, "limit", f.limit, DEFAULTS.limit);
	setIfNotDefault(sp, "beta", f.beta, DEFAULTS.beta);
	setIfNotDefault(sp, "overfetch", f.overfetch, DEFAULTS.overfetch);

	for (const n of p.negatives || []) {
		if (n.id) sp.append("neg", n.id);
	}

	return sp;
}

/**
 * Build URL parameters from the text-search form.
 */
export function textParamsFromForm(form: TextForm): URLSearchParams {
	const sp = new URLSearchParams();
	const q = (form.query || "").trim();

	if (q) sp.set("q", q);

	setIfNotDefault(sp, "from", form.startYear, DEFAULTS.from);
	setIfNotDefault(sp, "to", form.endYear, DEFAULTS.to);
	setIfNotDefault(sp, "limit", form.limit, DEFAULTS.limit);
	setIfNotDefault(sp, "window", form.windowTokens, DEFAULTS.window);

	return sp;
}

export function hasSemanticQuery(params: URLSearchParams): boolean {
	return !!(params.get("q")?.trim() || params.get("vid")?.trim());
}

export function hasTextQuery(params: URLSearchParams): boolean {
	return !!params.get("q")?.trim();
}

/** Keep the other mode's shared form fields aligned with what we just applied. */
function syncSharedToStores(
	{ q, from, to, limit }: SharedParams,
	source: "text" | "semantic",
): void {
	if (source !== "text") {
		const patch: Partial<TextForm> = {};

		if (q !== undefined) patch.query = q;
		if (from != null) patch.startYear = from;
		if (to != null) patch.endYear = to;
		if (limit != null) patch.limit = limit;

		if (Object.keys(patch).length) {
			setTextStore("form", patch);
		}
	}

	if (source !== "semantic") {
		const first = store.panes[0];
		if (!first) return;

		if (q !== undefined && first.source.mode !== "vector") {
			update(first.id, "source", { text: q });
		}

		const formPatch: Partial<PaneForm> = {};

		if (from != null) formPatch.startYear = from;
		if (to != null) formPatch.endYear = to;
		if (limit != null) formPatch.limit = limit;

		if (Object.keys(formPatch).length) {
			update(first.id, "form", formPatch);
		}
	}
}

/**
 * Apply URL params to the first semantic pane.
 * Shared keys (q/from/to/limit) also update the text form.
 */
export function applySemanticParams(
	params: URLSearchParams,
	paneId: PaneId,
): boolean {
	const p = pane(paneId);
	if (!p) return false;

	const before = canonicalParams(semanticParamsFromPane(p));

	const vid = params.get("vid")?.trim() || "";
	const q = params.get("q")?.trim() || "";

	if (vid) {
		update(paneId, "source", {
			mode: "vector",
			vectorId: vid,
			vectorLabel: params.get("vl")?.trim() || vid.slice(0, 8),
		});
	} else {
		update(paneId, "source", {
			mode: "text",
			text: q,
			vectorId: "",
			vectorLabel: "",
		});
	}

	const form: PaneForm = { ...p.form };

	if (params.has("rep")) {
		form.representation = params.get("rep")!;
	}

	// "All scales" is omitted from the URL, so absence means "".
	form.scale = params.get("scale") ?? "";

	if (params.has("from")) form.startYear = params.get("from")!;
	if (params.has("to")) form.endYear = params.get("to")!;
	if (params.has("limit")) form.limit = params.get("limit")!;
	if (params.has("beta")) form.beta = params.get("beta")!;
	if (params.has("overfetch")) form.overfetch = params.get("overfetch")!;

	update(paneId, "form", form);

	if (params.has("neg")) {
		const negIds = params.getAll("neg").filter(Boolean);

		const negatives: Negative[] = negIds.map((id) => {
			const existing = (p.negatives || []).find((n) => n.id === id);

			return (
				existing || {
					id,
					year: "",
					snippet: id.slice(0, 8),
				}
			);
		});

		update(paneId, "negatives", negatives);
	}

	syncSharedToStores(
		{
			q: vid ? undefined : q,
			from: form.startYear,
			to: form.endYear,
			limit: form.limit,
		},
		"semantic",
	);

	const after = canonicalParams(semanticParamsFromPane(pane(paneId)));

	return before !== after || hasSemanticQuery(params);
}

/**
 * Apply URL params to the text-search form.
 * Shared keys also update the first semantic pane (years/limit; q if not vector mode).
 */
export function applyTextParams(params: URLSearchParams): boolean {
	const form: TextForm = {
		query: params.has("q")
			? params.get("q")?.trim() || ""
			: textStore.form.query,

		startYear: params.has("from")
			? params.get("from")!
			: textStore.form.startYear || DEFAULTS.from,

		endYear: params.has("to")
			? params.get("to")!
			: textStore.form.endYear || DEFAULTS.to,

		limit: params.has("limit")
			? params.get("limit")!
			: textStore.form.limit || DEFAULTS.limit,

		windowTokens: params.has("window")
			? params.get("window")!
			: textStore.form.windowTokens || DEFAULTS.window,
	};

	setTextStore("form", form);

	syncSharedToStores(
		{
			q: form.query,
			from: form.startYear,
			to: form.endYear,
			limit: form.limit,
		},
		"text",
	);

	return !!form.query.trim();
}
