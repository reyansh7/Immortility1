# Phase 6: verified local reads

Status: **integrated** behind an opt-in gate and **disabled by default**. Live results are in
[PHASE6_HERMES_E2E.md](PHASE6_HERMES_E2E.md) and [PHASE6_CONFIRMATION.md](PHASE6_CONFIRMATION.md).

## Decision

For a lookup in files the user selected, the model drives the reads and the broker writes the
answer. The broker builds it only from content it observed in its own tool call. Model prose
is never released on this path.

Rejected alternatives:

- **Release the model's answer.** Phase 5 showed correct reads followed by placeholder,
  swapped-slot or unsourced answers.
- **Reformat or validate the model's answer.** Validation needs the deterministic extraction
  anyway, so the model text can only lose information. The pilot measures this (arms B, C).
- **Let the renderer open files.** This would hide a read Hermes failed to perform and would
  add a second executor beside the canonical runtime.

## Flow

```
POST /v1/tasks (LocalReadRequest)
  -> gate: isolated gateway, local Qwen, project read enabled, no paid or simulated path
  -> contract: resolve each field to exactly one selected file, or ask to clarify
  -> EvidenceFence: capture file versions; refuse unsupported types
  -> pin the files the fields name, and their ancestors (Windows share mode), for the whole task
  -> Hermes + local Qwen -> project.read.v1 through the broker bridge
       each call: authorization -> check path and grant -> observe the result
  -> delivery: confirm route, run, no denied call, liveness, versions
  -> extract -> render -> result.text and result.verification
```

## Contract

Request: `session_id`, `request_id`, `cloud_consent: false`, `selected` (up to 4 paths),
`fields` (1 to 6 of `{source, keys}`), `compare` (exactly two fields), `method`
(`extract`, or `native` for evaluation).

A `source` containing `/` must equal a selected path. A bare name must match exactly one
selected file name. Anything else is a clarification or a refusal before any file is read.

Result: one line per field, `path#/key/key = value`, plus `difference = n` for two integers (JSON
numbers, or integers written in a text file; quoted JSON strings are not subtracted).

| Value | Meaning |
|---|---|
| a JSON literal | observed in that file; numbers keep the file's own spelling |
| `ABSENT` | the whole file was read and the key is not there |
| `UNKNOWN` | not established: unread, incomplete, redacted, conflicting or unsupported |

`result.verification` carries `outcome` (`complete`, `partial`, `unknown`), each unresolved
field with a reason, and for each source its path, SHA-256, line range and completeness.

## Invariants

1. A value is attached only to the file whose observation produced it.
2. A file counts as read only if the observed text reproduces the reader's SHA-256, starts at
   line 1, is not truncated or redacted, and is within 100 lines and 8000 characters.
3. A value can never start a line of its own in the answer: non-printable characters are
   escaped.
4. A changed, replaced or relinked file ends the task. So does a cancel, an expired grant, a
   route other than the reviewed local model, or any refused authorized tool call.
5. These tasks use no history, memory, recall, identity or cloud fallback, and leave nothing
   for later recall. Hermes keeps messages and tool results under its home, so an isolated
   read runs in a home of its own that is deleted when the gateway stops; one left by a crash
   is deleted at the next gateway start. The broker's own task record keeps the delivered
   answer.

## Scope

Supported: `key=value` text and JSON objects with string, finite number, boolean and null
leaves; nested object keys; several files and fields; verified partial answers.

Not supported: array indexing, YAML, INI, folder search, finding files from natural language,
checking arbitrary claims, writing files.

## Limitations

- One verified read per broker and gateway lifetime; the next needs a restart. This is the
  approved isolated single-task gateway, not a general feature.
- A second read of the same file fails the task.
- A file over 100 lines or 8000 characters yields `UNKNOWN`; there is no paging.
- Windows only: the version lock relies on Windows share modes.
- There is no desktop UI for this request.
- "Local" is checked by model name, not digest. See
  [PHASE6_SECURITY_REVIEW.md](PHASE6_SECURITY_REVIEW.md) for this and the other conditions on enabling.

## Reversal

The read path exists only when the supervisor is started with `isolated_read`, which the
product never sets. The gateway lifecycle changes in `hermes_gateway.py` (sweeping left-over
state at start, tearing down a failed or cancelled start, deleting state on stop) also apply
with the feature off. Removing the feature means reverting the Phase 6 commits; the stored
`local_read_json` is only read for request replay.
