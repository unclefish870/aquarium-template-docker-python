// The external programs of the tool directory (DAT-07), as the pages "Status" and "About" show them: the colour of a
// tool's state; the state itself is said in words, the text `vue.status.tool_<state>` (UI-14).
import type { StatusReport } from "../api/generated";
import type { Tone } from "../components/tone";

/** One external program as the last start of the program found it. */
export type Tool = StatusReport["tools"][number];

/** Ready is good; a tool that is missing or does not answer stops its jobs; one that does not fit warns. */
export const TOOL_TONE: Record<Tool["state"], Tone> = {
  ok: "success",
  missing: "danger",
  failed: "danger",
  unfit: "warning",
};
