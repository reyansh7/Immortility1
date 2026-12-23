import { useEffect, useState } from "react";
import type { Task } from "./state";

export interface FileChoice {
  id: string;
  name: string;
}
export interface Verification {
  kind: "question";
  question: string;
  outcome:
    | "complete"
    | "derived"
    | "inferred"
    | "partial"
    | "unknown"
    | "ambiguous"
    | "not_found"
    | "unsupported";
  fields: {
    source: string;
    key: string;
    value: string;
    state: "found" | "unknown";
    match: "named" | "inferred";
  }[];
  computed: { operation: string; result: string } | null;
  candidates: string[];
  unresolved: { source: string; reason: string }[];
  sources: {
    path: string;
    sha256: string;
    lines: [number, number];
    complete: boolean;
  }[];
}

export const MAX_FILES = 4;

type Tone = "verified" | "partial" | "open" | "stopped";

const outcomes: Record<Verification["outcome"], [Tone, string]> = {
  complete: ["verified", "Verified"],
  derived: ["partial", "Values verified, check the working"],
  inferred: ["partial", "Values verified, field is a best guess"],
  partial: ["partial", "Partly verified"],
  unknown: ["open", "Not verified"],
  ambiguous: ["open", "Which one do you mean?"],
  not_found: ["open", "Not found in these files"],
  unsupported: ["open", "Cannot check this"],
};

const running = new Set([
  "created",
  "queued",
  "running",
  "verifying",
  "stopping",
  "awaiting_approval",
]);

export const isFileQuestion = (task: Task) =>
  typeof task.input.question === "string";

/** What the person asked. A file task's content is the compiled read instruction. */
export const taskTitle = (task: Task) =>
  task.input.question ?? task.input.content;

/** The badge comes from the stored final task only. Anything unproven is unverified. */
export function answerState(task: Task): { tone: Tone; label: string } {
  if (running.has(task.status))
    return { tone: "open", label: "Reading the selected files…" };
  if (task.status === "cancelled")
    return { tone: "stopped", label: "Cancelled. Nothing was verified." };
  if (task.status !== "succeeded") {
    const code = task.error?.code;
    return {
      tone: "stopped",
      label:
        code === "read_stale"
          ? "A file changed while it was being read"
          : code === "tool_denied" || code === "read_scope"
            ? "Not allowed"
            : "Could not answer",
    };
  }
  const result = task.result;
  if (
    result?.finalization !== "broker-verified-read" ||
    result.verification?.kind !== "question"
  )
    return { tone: "open", label: "Not verified" };
  const [tone, label] = outcomes[result.verification.outcome] ?? [
    "open",
    "Not verified",
  ];
  return { tone, label };
}

/** ABSENT and UNKNOWN are markers only for a field that was not found. */
function shown(value: string, state = "unknown"): string {
  if (state !== "unknown") return value;
  if (value === "ABSENT") return "not present";
  if (value === "UNKNOWN") return "could not be read";
  return value;
}

export function FileAnswer({ task }: { task: Task }) {
  const state = answerState(task);
  const proof =
    task.status === "succeeded" &&
    task.result?.finalization === "broker-verified-read"
      ? task.result.verification
      : undefined;
  const conditions = proof
    ? (task.result?.text ?? "")
        .split("\n")
        .filter((line) => line.startsWith("condition "))
    : [];
  const refused =
    proof && ["unsupported", "not_found", "ambiguous"].includes(proof.outcome)
      ? (task.result?.text ?? "").split("\n")[0]
      : "";
  return (
    <div className={`file-answer ${state.tone}`}>
      <p className="file-answer-state" role="status">
        {state.label}
      </p>
      {state.tone === "stopped" && task.error?.message && (
        <p className="hint">{task.error.message}</p>
      )}
      {refused && <p className="file-answer-note">{refused}</p>}
      {proof && (
        <>
          {conditions.map((line) => (
            <p key={line} className="file-answer-note">
              {line}
            </p>
          ))}
          {proof.fields.length > 0 && (
            <dl>
              {proof.fields.map((field) => (
                <div key={`${field.source}#${field.key}`}>
                  <dt>
                    {field.key} in {field.source}
                  </dt>
                  <dd>{shown(field.value, field.state)}</dd>
                  {field.match === "inferred" && (
                    <dd className="file-answer-note">
                      Matched by meaning; check this is the field you meant.
                    </dd>
                  )}
                </div>
              ))}
            </dl>
          )}
          {proof.computed && (
            <p className="file-answer-total">
              {proof.computed.operation}: {shown(proof.computed.result)}
            </p>
          )}
          {proof.candidates.length > 0 && (
            <ul>
              {proof.candidates.map((candidate) => (
                <li key={candidate}>{candidate}</li>
              ))}
            </ul>
          )}
          {proof.unresolved.map((item) => (
            <p key={item.source} className="file-answer-note">
              {item.source}{" "}
              {item.reason === "not_read"
                ? "was not read"
                : "could not be read completely or is not in a supported format"}
              .
            </p>
          ))}
          {proof.sources.length > 0 && (
            <details>
              <summary>Sources, as they were when read</summary>
              <ul>
                {proof.sources.map((source) => (
                  <li key={source.path}>
                    {source.path}, lines {source.lines[0]}–{source.lines[1]},
                    version {source.sha256.slice(0, 8)}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}
    </div>
  );
}

export function FilePicker({
  files,
  selected,
  onChange,
}: {
  files: FileChoice[];
  selected: string[];
  onChange: (ids: string[]) => void;
}) {
  if (!files.length)
    return (
      <p className="hint">
        No files to offer. Choose a project folder that holds .txt (key=value)
        or .json files.
      </p>
    );
  const full = selected.length >= MAX_FILES;
  return (
    <fieldset className="file-picker">
      <legend>
        {selected.length} of {MAX_FILES} selected
      </legend>
      {files.map((file) => {
        const checked = selected.includes(file.id);
        return (
          <label key={file.id}>
            <input
              type="checkbox"
              checked={checked}
              disabled={full && !checked}
              onChange={() =>
                onChange(
                  checked
                    ? selected.filter((id) => id !== file.id)
                    : [...selected, file.id],
                )
              }
            />
            {file.name}
          </label>
        );
      })}
    </fieldset>
  );
}

export function FileAsk({
  on,
  files,
  selected,
  following,
  busy = false,
  onToggle,
  onChange,
}: {
  on: boolean;
  files: FileChoice[];
  selected: string[];
  following: boolean;
  busy?: boolean;
  onToggle: () => void;
  onChange: (ids: string[]) => void;
}) {
  // Choosing needs room; reading an answer needs it more.
  const [open, setOpen] = useState(selected.length === 0);
  useEffect(() => {
    if (busy) setOpen(false);
  }, [busy]);
  const names = files.filter((f) => selected.includes(f.id)).map((f) => f.name);
  return (
    <div className="file-ask">
      <button type="button" aria-pressed={on} onClick={onToggle}>
        Ask about files
      </button>
      {on && (
        <>
          <details
            className="file-choice"
            open={open}
            onToggle={(event) => setOpen(event.currentTarget.open)}
          >
            <summary>
              {names.length
                ? `${names.length} ${names.length === 1 ? "file" : "files"}: ${names.join(", ")}`
                : "Choose files"}
            </summary>
            <FilePicker files={files} selected={selected} onChange={onChange} />
            <p className="hint">
              Only the files you tick are read, by the local model. Answers and
              the values in them are kept in this conversation.
            </p>
          </details>
          {following && (
            <p className="hint">
              Follows your last file question. Files are read again.
            </p>
          )}
        </>
      )}
    </div>
  );
}

/** A follow-up refers to the latest turn only when that turn was a file answer. */
export function followUpOf(tasks: Task[]): string | null {
  const last = tasks.at(-1);
  return last &&
    last.status === "succeeded" &&
    last.result?.verification?.kind === "question"
    ? last.task_id
    : null;
}

export function questionRequest(
  session: string,
  requestId: string,
  question: string,
  fileIds: string[],
  followUp: string | null,
) {
  return {
    session_id: session,
    request_id: requestId,
    question,
    file_ids: fileIds,
    ...(followUp ? { follow_up_of: followUp } : {}),
  };
}
