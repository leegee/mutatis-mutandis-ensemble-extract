// types/cluster-viz.ts

export interface DocMeta {
	corpus: string;
	doc_id: string;
	author: string;
	title: string;
}

export interface PointCustom {
	yearText: string;
	heading: string;
	source: string;
	passageHtml: string;
	occurrenceId: string;
	membership: number;
	year: number | null;
	docIndex: number;
	hitIdx: number | null;
}

export type PointCustomRow = [
	yearText: string,
	heading: string,
	source: string,
	passageHtml: string,
	occurrenceId: string,
	membership: number,
	year: number | null,
	docIndex: number,
	hitIdx: number | null,
];

export interface ClusterTrace {
	cluster: number;
	label: string;
	category: string;
	meta: {
		cluster: number;
		label: string;
		category: string;
	};
	x: number[];
	y: number[];
	customdata: PointCustom[]; // Normalised objects
	color: string;
	isNoise: boolean;
}

export type ClusterTraceApi = Omit<ClusterTrace, "customdata"> & {
	customdata: PointCustomRow[]; // Raw API tuples
};

export interface ClusterVizPayload {
	runId: string;
	n_points: number;
	n_clusters: number;
	yearBounds: [number, number] | null;
	docs: DocMeta[];
	traces: ClusterTrace[];
	seedTerms?: string[];
}

export type ClusterVizApiPayload = Omit<ClusterVizPayload, "traces"> & {
	traces: ClusterTraceApi[];
};

export function normalisePointCustom(p: PointCustomRow): PointCustom {
	return {
		yearText: p[0],
		heading: p[1],
		source: p[2],
		passageHtml: p[3],
		occurrenceId: p[4],
		membership: p[5],
		year: p[6],
		docIndex: p[7],
		hitIdx: p[8],
	};
}
