// components/ClusterViz/ClusterViz.tsx
import { type Component, createResource, type JSX, Show } from "solid-js";

import { CONFIG } from "../../config";
import {
	type ClusterVizApiPayload,
	type ClusterVizPayload,
	normalisePointCustom,
} from "../../types/cluster-viz";
import { CopyBar } from "./CopyBar";
import { FilterBar } from "./FilterBar";
import { PlotCanvas } from "./PlotCanvas";
import { useClusterFilters } from "./useClusterFilters";
import { useCopy } from "./useCopy";

import "./ClusterViz.css";

async function fetchViz(runId: string): Promise<ClusterVizPayload> {
	const res = await fetch(
		`${CONFIG.apiBase}/target-runs/${runId}/visualization`,
	);

	if (!res.ok) throw new Error(await res.text());

	const payload: ClusterVizApiPayload = await res.json();

	return {
		...payload,
		traces: payload.traces.map((trace) => ({
			...trace,
			customdata: trace.customdata.map(normalisePointCustom),
		})),
	};
}

export const ClusterViz: Component<{
	runId: string;
	runSelector?: JSX.Element;
}> = (props) => {
	console.log("Enter ClusterViz");
	const [payload] = createResource(() => {
		console.log("Resource source:", props.runId);
		return props.runId;
	}, fetchViz);

	return (
		<Show
			when={payload()}
			fallback={
				<Show
					when={!payload.error}
					fallback={<div class="text-error">{payload.error.message}</div>}
				>
					<progress />
					<div class="loading">Loading visualisation…</div>
				</Show>
			}
		>
			{(data) => (
				<ClusterVizInner
					runId={props.runId}
					data={data()}
					runSelector={props.runSelector}
				/>
			)}
		</Show>
	);
};

function ClusterVizInner(props: {
	runId: string;
	data: ClusterVizPayload;
	runSelector?: JSX.Element;
}) {
	const filters = useClusterFilters(props.data);
	const copy = useCopy(props.data, filters);

	return (
		<div id="clusterviz-container">
			<nav>
				<div style="font-size: 10pt">
					{props.runSelector ?? <span title="Run ID">{props.data.runId}</span>}
					{/* <span>
						{props.data.n_points.toLocaleString()} points
						{" "}&middot;{" "}
						{props.data.n_clusters} clusters
					</span> */}
				</div>
				<FilterBar filters={filters} yearBounds={props.data.yearBounds} />
				<CopyBar copy={copy} />
			</nav>

			<PlotCanvas
				traces={props.data.traces}
				filtered={filters.filteredTraces()}
				onHover={copy.setHovered}
				onClick={copy.handleClick}
				onRightClick={copy.handleClick}
			/>
		</div>
	);
}
