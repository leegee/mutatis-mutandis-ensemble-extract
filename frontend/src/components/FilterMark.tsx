import { splitFilter } from "../helpers.js";

interface FilterMarkProps {
	filter: string | undefined;
	text: string | undefined;
}

/** Plain text with filter matches wrapped in <mark class="filter">. */
export function FilterMark(props: FilterMarkProps) {
	return (
		<>
			{splitFilter(props.text ?? "", props.filter ?? "").map((s) =>
				s.m ? <mark class="filter">{s.t}</mark> : s.t,
			)}
		</>
	);
}
