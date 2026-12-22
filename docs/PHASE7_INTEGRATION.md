# Ask about files (Phase 7 integration)

A development feature, **off by default**. You tick up to four `.txt` or `.json` files in the authorized project folder, ask a
plain question, and get an answer that shows each value's file and field and says how far it was checked.

## Switching it on

It needs all of:

1. A project folder chosen in the app (read access on).
2. The local model enabled (`local-model.json`), served by the pinned runtime on `127.0.0.1:11434`.
3. `local-file-answers.json` containing exactly `{"enabled": true}` in the data directory, read at startup.
4. The Hermes gateway setting (`hermes-gateway.json`) **not** enabled: file questions start their own isolated gateway and
   refuse to run beside it.

Remove the file in step 3 and restart to switch it off.

## What happens to one question

```
desktop ask box -> broker: resolve ticked ids, check the model digest
  -> fresh isolated Hermes gateway -> project.read.v1 through the read fence
  -> one tool-free local call: question + observed field names and types (never values)
  -> broker checks the references, computes, labels
  -> store the labelled result -> stop the gateway and delete its state
```

Hermes remains the only executor. No gateway, read grant, key or Hermes state is kept between questions. A follow-up carries
earlier questions and field names only; files are read again.

## What the labels mean

| On screen | Meaning |
|---|---|
| Verified | A plain lookup. Each value came from a complete read, and the question names the field. |
| Values verified, check the working | Values came from the files. Which calculation or if/otherwise test to apply is the model's reading. |
| Values verified, field is a best guess | Values came from the files. The model chose the field by meaning. |
| Partly verified | Some file or value could not be read or computed. |
| Which one do you mean? / Not found / Cannot check this | No value is given. |
| Cancelled / Could not answer / Not allowed | No value is given or stored in the answer. |

The label comes only from the stored final result, so it is the same after reload. An answer without one shows as unverified.
"Verified" never means the question was understood: check the field and file shown.

## Scope and limits

- Read-only. It cannot change files or reach outside the authorized folder.
- Lookups, difference, sum, max, min, equality and one if/otherwise test. Anything else is refused.
- Files: at most 8,000 bytes and 100 lines, `key=value` text or a JSON object; arrays are not answerable.
- Listing: at most 200 files, 4 folder levels, 5,000 entries or 3 seconds. Secret-looking names are not offered.
- Answers and the values in them are saved in the conversation. They are not sent to later chat turns, memory or speech.
- The local model server is trusted: its reported digest is checked, but a hostile program already listening on the model port
  could imitate it. The ordinary local chat has the same trust.
- A new gateway per question makes each question slow. In the desktop app, three questions took 53, 67 and 52 seconds from
  send to answer, of which 21 to 39 seconds came after the gateway was up.

## Try it without touching the installed app

Build into a temporary folder and point it at a `canary-*` data folder (`IMMORTILITY_CANARY_DATA`), with
`WEBVIEW2_USER_DATA_FOLDER` set to a temporary folder. The build and launch commands are in `docs/PHASE7_VERIFICATION.md`.
