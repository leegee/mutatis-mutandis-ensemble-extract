import { A, useNavigate, useParams } from "@solidjs/router";
import { type Component, createResource, For, Show } from "solid-js";
import { CONFIG } from "../../config";
import type { RunSummary } from "../../types/cluster-viz";
import { ClusterViz } from "./ClusterViz";

async function fetchRuns(): Promise<RunSummary[]> {
	const res = await fetch(`${CONFIG.apiBase}/target-runs`);
	if (!res.ok) throw new Error(await res.text());
	return res.json();
}

const href = (id: string) => `/cluster/${encodeURIComponent(id)}`;

export const ClusterPage: Component = () => {
	const params = useParams<{ runId?: string }>();
	const navigate = useNavigate();
	const [runs] = createResource(fetchRuns);

	return (
		<Show
			when={params.runId}
			keyed
			fallback={<RunList runs={runs.latest} error={runs.error} />}
		>
			{(runId) => (
				<ClusterViz
					runId={runId}
					runSelector={
						<select
							value={runId}
							onChange={(e) => navigate(href(e.currentTarget.value))}
							title="Choose a run"
						>
							{/* keep the current run selectable even before the list loads */}
							<Show when={!runs()?.some((r) => r.runId === runId)}>
								<option value={runId}>{runId}</option>
							</Show>
							<For each={runs()}>
								{(r) => <option value={r.runId}>{label(r)}</option>}
							</For>
						</select>
					}
				/>
			)}
		</Show>
	);
};

function label(r: RunSummary) {
	const when = new Date(r.createdAt).toLocaleDateString();
	return `${when} · ${r.layer}/${r.role}/${r.centre} · ${r.nClusters ?? "?"} clusters`;
}

const RunList: Component<{ runs?: RunSummary[]; error?: Error }> = (props) => (
	<div style="padding: 1rem">
		<h2>Clustering runs</h2>
		<Show
			when={!props.error}
			fallback={<div class="text-error">{props.error?.message}</div>}
		>
			<Show when={props.runs} fallback={<progress />}>
				{(runs) => (
					<table>
						<thead>
							<tr>
								<th>Created</th>
								<th>Run</th>
								<th>Config</th>
								<th>Points</th>
								<th>Clusters</th>
								<th>Noise</th>
								<th>Labelled</th>
							</tr>
						</thead>
						<tbody>
							<For each={runs()}>
								{(r, i) => (
									<tr>
										<td>{new Date(r.createdAt).toLocaleString()}</td>
										<td>
											<A href={href(r.runId)}>{r.runId}</A>
											<Show when={i() === 0}>
												{" "}
												<small>(latest)</small>
											</Show>
										</td>
										<td>
											{r.layer}/{r.role}/{r.centre} · min {r.minClusterSize} ·{" "}
											{r.selection}
										</td>
										<td>{r.n?.toLocaleString()}</td>
										<td>{r.nClusters}</td>
										<td>
											{r.noiseFraction != null
												? `${(r.noiseFraction * 100).toFixed(1)}%`
												: ""}
										</td>
										<td>
											{r.nLabelled}/{r.nClusters ?? "?"}
										</td>
									</tr>
								)}
							</For>
						</tbody>
					</table>
				)}
			</Show>
		</Show>
	</div>
);
