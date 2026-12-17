import { Show } from "solid-js";

import { removePane } from "../actions.js";
import { pane, store } from "../store.js";

import { Histogram } from "./Histogram.jsx";
import { Negatives } from "./Negatives.tsx";
import { Results } from "./Results";
import { SearchForm } from "./SearchForm";
import { StatusBar } from "./StatusBar";

interface PaneProps {
	id: string;
}

export function Pane(props: PaneProps) {
	const id = props.id;
	return (
		<section class="pane">
			<Show when={store.panes.length > 1}>
				<div class="pane-head">
					<span class="badge">{pane(id)?.label}</span>
					<span class="spacer" />
					<button
						class="btn small ghost"
						type="button"
						onClick={() => removePane(id)}
					>
						Remove
					</button>
				</div>
			</Show>
			<SearchForm id={id} />
			<Negatives id={id} />
			<StatusBar id={id} />
			<Histogram id={id} />
			<Results id={id} />
		</section>
	);
}
