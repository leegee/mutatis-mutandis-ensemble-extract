import { For, Show } from "solid-js";

import { clearNegatives, removeNegative } from "../actions";
import { snippet } from "../helpers";
import { pane } from "../store";

interface NegativesProps {
	id: string;
}

export function Negatives(props: NegativesProps) {
	const id = props.id;
	const p = () => pane(id);
	return (
		<Show when={(p()?.negatives.length ?? 0) > 0}>
			<div class="negs">
				<span class="label">Excluding:</span>
				<For each={p()?.negatives ?? []}>
					{(n) => (
						<span class="chip" title={n.snippet}>
							<span>
								{n.year} · {snippet(n.snippet, 36)}
							</span>
							<button
								class="x"
								type="button"
								aria-label="Remove"
								onClick={() => removeNegative(id, n.id)}
							>
								×
							</button>
						</span>
					)}
				</For>
				<button
					class="btn small ghost"
					type="button"
					onClick={() => clearNegatives(id)}
				>
					Clear all
				</button>
			</div>
		</Show>
	);
}
