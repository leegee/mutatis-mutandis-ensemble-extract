import type { SearchHit } from "./store";

export const shortId = (id: string | Array<string>) =>
	id ? id.slice(0, 8) : "";

export const snippet = (text: string, n = 90) => {
	const t = (text ?? "").replace(/\s+/g, " ").trim();
	return t.length > n ? `${t.slice(0, n - 1)}…` : t;
};

export function toInt(s: string, name: string) {
	const t = String(s ?? "").trim();
	if (t === "" || !Number.isInteger(Number(t)))
		throw new Error(`${name} must be a whole number`);
	return Number(t);
}

export function toNum(s: string, name: string) {
	const t = String(s ?? "").trim();
	if (t === "" || !Number.isFinite(Number(t)))
		throw new Error(`${name} must be a number`);
	return Number(t);
}

export interface RequestBodyWithDetail {
	detail: ResponseDetail;
}
export interface ResponseDetail {
	loc?: string[];
	status: string;
	statusText: string;
}

export function formatDetail(body: RequestBodyWithDetail, res: ResponseDetail) {
	const d = body?.detail;
	if (typeof d === "string") return d;
	if (Array.isArray(d)) {
		return d
			.map((x) => `${(x.loc || []).slice(1).join(".") || "request"}: ${x.msg}`)
			.join("; ");
	}
	return `HTTP ${res.status} ${res.statusText}`.trim();
}

const STOP = new Set(
	(
		"the and for with from that this was were are his her its not but you all can had has have " +
		"him who what when will one our out their they them then than there these those into over upon shall unto"
	).split(" "),
);

export const queryTerms = (q: string) => [
	...new Set(
		(q.toLowerCase().match(/[\p{Script=Latin}']+/gu) ?? []).filter(
			(w) => w.length >= 3 && !STOP.has(w),
		),
	),
];

export const escapeRe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

export function splitHighlight(text: string, terms: string[]) {
	if (!terms.length) return [{ t: text, m: false }];
	const re = new RegExp(`\\b(${terms.map(escapeRe).join("|")})\\b`, "gi");
	const out = [];
	let last = 0;
	let m: RegExpExecArray | null;
	// biome-ignore lint/suspicious/noAssignInExpressions: <let's disable this rule globally!>
	while ((m = re.exec(text))) {
		if (m.index > last) out.push({ t: text.slice(last, m.index), m: false });
		out.push({ t: m[0], m: true });
		last = m.index + m[0].length;
	}
	if (last < text.length) out.push({ t: text.slice(last), m: false });
	return out;
}

export interface CorpusRecordSet {
	hits: CorpusRecord[];
}

export interface YearBin {
	start: number;
	end: number;
	count: number;
}

export interface CorpusRecord {
	author: string;
	corpus: string;
	doc_id: string;
	filepath: string;
	passage_id: string;
	pub_year: number;
	scale: string;
	text: string;
	title: string;
	token_end: number;
	token_start: number;
}

export function computeBins(hits: readonly CorpusRecord[] = []): YearBin[] {
	if (!hits.length) return [];

	const years = hits.map((h) => h.pub_year);
	const min = Math.min(...years);
	const max = Math.max(...years);

	const size =
		[1, 5, 10, 25, 50, 100, 250].find((s) => (max - min) / s <= 40) ?? 500;

	const first = Math.floor(min / size) * size;

	const bins: YearBin[] = [];

	for (let s = first; s <= max; s += size) {
		bins.push({ start: s, end: s + size - 1, count: 0 });
	}

	for (const y of years) {
		bins[Math.floor((y - first) / size)].count++;
	}

	return bins;
}

export const scoreLabel = (h: SearchHit) =>
	h.score != null
		? `score ${h.score.toFixed(3)}`
		: `dist ${h.distance.toFixed(4)}`;

export const scoreTitle = (h: SearchHit) =>
	`distance ${h.distance.toFixed(4)}` +
	(h.sim_q != null
		? ` · sim(query) ${h.sim_q.toFixed(4)} · sim(negatives) ${h.sim_neg.toFixed(4)}`
		: "");

export const csvCell = (v: string | number) => {
	const s = v == null ? "" : String(v);
	return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

export const CSV_COLS = [
	"rank",
	"passage_id",
	"pub_year",
	"scale",
	"distance",
	"score",
	"sim_q",
	"sim_neg",
	"corpus",
	"doc_id",
	"title",
	"author",
	"filepath",
	"char_start",
	"char_end",
	"word_start",
	"word_end",
	"token_start",
	"token_end",
	"text",
];

// ---- Client-side result filter -------------------------------------------
// Case-insensitive substring match on passage text, title or author; any run of whitespace in
// the needle matches any run of whitespace in the text (passages can contain
// newlines).
const filterRe = (needle: string, flags = "i") => {
	const n = (needle ?? "").trim();
	return n ? new RegExp(escapeRe(n).replace(/\s+/g, "\\s+"), flags) : null;
};

export function filterHits(hits: SearchHit[], needle: string) {
	const re = filterRe(needle);
	return re
		? hits.filter((h) =>
				[h.text, h.title, h.author].some((v) => re.test(v ?? "")),
			)
		: hits;
}

/** Split text into [{t, m}] segments where m marks a filter match. */
export function splitFilter(text: string, needle: string) {
	const re = filterRe(needle, "gi");
	if (!re) return [{ t: text, m: false }];
	const out = [];
	let last = 0;
	let m: RegExpExecArray | null;

	// biome-ignore lint/suspicious/noAssignInExpressions: <update global rule to allow this>
	while ((m = re.exec(text))) {
		if (!m[0]) {
			re.lastIndex++;
			continue;
		}
		if (m.index > last) {
			out.push({ t: text.slice(last, m.index), m: false });
		}
		out.push({ t: m[0], m: true });
		last = m.index + m[0].length;
	}

	if (last < text.length) {
		out.push({ t: text.slice(last), m: false });
	}
	return out;
}
