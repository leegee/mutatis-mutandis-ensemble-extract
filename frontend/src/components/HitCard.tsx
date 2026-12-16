
import { Show } from "solid-js";
import { findSimilar, toggleNegative } from "../actions.js";
import { scoreLabel, scoreTitle, shortId } from "../helpers";
import { overlaps } from "../overlaps";
import { pane, type SearchHit } from "../store";
import { copyText } from "../toast";
import { FilterMark } from "./FilterMark";
import { Highlight } from "./Highlight";

import styles from "./HitCard.module.css";

interface HitCarProps {
	paneId: string;
	hit: SearchHit;
}

export function HitCard(props: HitCarProps) {
	const id = props.paneId;
	const hit = props.hit;
	const p = () => pane(id);
	const isNeg = () => !!p()?.negatives.some((n) => n.id === hit.passage_id);
	const isSrc = () => p()?.lastRequest?.vector_id === hit.passage_id;
	const also = () => overlaps(id, hit);

	return (
		<li
			class={styles.hit}
			classList={{
				"is-neg": isNeg(),
				"is-src": isSrc(),
			}}
		>
			<div class={styles["hit-head"]}>
				<span class={styles.rank}>{hit.rank}</span>
				<span class={styles.year}>{hit.pub_year}</span>

				<Show when={hit.scale}>
					<span class={styles.tag} title="Passage scale">
						{hit.scale}
					</span>
				</Show>

				<span title={scoreTitle(hit)}>{scoreLabel(hit)}</span>

				<Show when={isSrc()}>
					<span class={styles.tag}>query passage</span>
				</Show>

				<Show when={isNeg()}>
					<span class={`${styles.tag} ${styles.neg}`}>excluded</span>
				</Show>

				<Show when={also().length > 0}>
					<span
						class={`${styles.tag} ${styles.also}`}
						title="A passage from the same document overlaps in the other pane(s)"
					>
						also in {also().join(", ")}
					</span>
				</Show>
			</div>

			<p class={styles.text}>
				<Highlight paneId={id} text={hit.text ?? "[text unavailable]"} />
			</p>

			<div class={styles.src}>
				<span class={styles.title}>
					<a
						title="View corpus text in a new window"
						class={styles["corpus-text"]}
						href={`/texts/${encodeURIComponent(hit.corpus)}/${(
							hit.filepath ?? ""
						)
							.split("/")
							.map(encodeURIComponent)
							.join("/")}`}
						target="_blank"
						rel="noopener noreferrer"
					>
						<FilterMark text={hit.title ?? "(untitled)"} filter={p()?.filter} />
					</a>
				</span>

				<span>
					<FilterMark
						text={hit.author ?? "(unknown author)"}
						filter={p()?.filter}
					/>
				</span>

				<span>
					{hit.corpus} / {hit.doc_id} · tokens {hit.token_start}:{hit.token_end}
				</span>
			</div>

			<div class={styles.actions}>
				<button
					class="btn small"
					type="button"
					title="Search for passages similar to this one"
					onClick={() => findSimilar(id, hit)}
				>
					Find similar
				</button>

				<button
					type="button"
					classList={{
						btn: true,
						small: true,
						on: isNeg(),
					}}
					onClick={() => toggleNegative(id, hit)}
				>
					{isNeg() ? "Undo exclude" : "Not relevant"}
				</button>

				<button
					class="btn small ghost"
					type="button"
					title={hit.passage_id}
					onClick={() => copyText(hit.passage_id)}
				>
					Copy ID {shortId(hit.passage_id)}
				</button>
			</div>
		</li>
	);
}
