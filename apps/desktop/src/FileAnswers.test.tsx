import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import {
  answerState,
  FileAnswer,
  FileAsk,
  taskTitle,
  FilePicker,
  followUpOf,
  questionRequest,
  type Verification,
} from "./FileAnswers";
import { Composer, Messages } from "./Conversation";
import type { Task } from "./state";

const verification: Verification = {
  kind: "question",
  question: "What port does the primary database use?",
  outcome: "complete",
  fields: [
    {
      source: "cfg/db.json",
      key: "primary/port",
      value: "5432",
      state: "found",
      match: "named",
    },
  ],
  computed: null,
  candidates: [],
  unresolved: [],
  sources: [
    {
      path: "cfg/db.json",
      sha256: "ab".repeat(32),
      lines: [1, 7],
      complete: true,
    },
  ],
};

function task(
  change: Partial<Verification> = {},
  over: Partial<Task> = {},
): Task {
  return {
    task_id: "t1",
    session_id: "s",
    request_id: "r",
    status: "succeeded",
    input: { content: "compiled prompt", question: verification.question },
    result: {
      text: "cfg/db.json#/primary/port = 5432",
      provider: "local",
      model: "m",
      finalization: "broker-verified-read",
      verification: { ...verification, ...change },
    },
    ...over,
  };
}

const html = (value: Task) => renderToStaticMarkup(<FileAnswer task={value} />);

describe("file answers", () => {
  it("shows a verified value with its file, field and lines", () => {
    const view = html(task());
    expect(view).toContain("Verified");
    expect(view).toContain("cfg/db.json");
    expect(view).toContain("primary/port");
    expect(view).toContain("5432");
    expect(view).toContain("lines 1–7");
  });

  it.each([
    ["inferred", "Values verified, field is a best guess"],
    ["derived", "Values verified, check the working"],
    ["partial", "Partly verified"],
    ["unknown", "Not verified"],
    ["ambiguous", "Which one do you mean?"],
    ["not_found", "Not found in these files"],
    ["unsupported", "Cannot check this"],
  ] as const)("labels a %s outcome as %s", (outcome, label) => {
    expect(answerState(task({ outcome })).label).toBe(label);
  });

  it("never calls an answer verified without the stored broker label", () => {
    const unlabelled = task();
    delete unlabelled.result!.finalization;
    expect(answerState(unlabelled).label).toBe("Not verified");
    const bare = task();
    delete bare.result!.verification;
    expect(answerState(bare).label).toBe("Not verified");
    expect(html(bare)).not.toContain(">Verified<");
  });

  it.each([
    ["cancelled", undefined, "Cancelled"],
    ["failed", "read_stale", "A file changed"],
    ["failed", "read_revoked", "Could not answer"],
    ["blocked", "tool_denied", "Not allowed"],
  ] as const)("shows %s (%s) as %s with no values", (status, code, label) => {
    const value = task(
      {},
      {
        status,
        error: code ? { code, message: "why" } : undefined,
      },
    );
    expect(answerState(value).label).toContain(label);
    expect(html(value)).not.toContain("5432");
  });

  it("shows nothing from a task that is still running", () => {
    const view = html(task({}, { status: "running" }));
    expect(view).not.toContain("5432");
    expect(view).toContain("Reading the selected files");
  });

  it("flags a field matched by meaning and lists what could be meant", () => {
    const inferred = task({
      fields: [{ ...verification.fields[0], match: "inferred" }],
    });
    expect(html(inferred)).toContain("check this is the field you meant");
    const ambiguous = task({
      outcome: "ambiguous",
      fields: [],
      candidates: ["a.json#/port", "b.json#/port"],
    });
    expect(html(ambiguous)).toContain("a.json#/port");
  });

  it.each(["unsupported", "not_found", "ambiguous"] as const)(
    "says why a %s question was not answered",
    (outcome) => {
      const refused = task({ outcome, fields: [] });
      refused.result!.text = "This is the reason.\na.json#/port";
      expect(html(refused)).toContain("This is the reason.");
    },
  );

  it("renders file values as text, never as markup or links", () => {
    const value = task({
      fields: [
        {
          ...verification.fields[0],
          value: '"<img src=x> [a](http://evil)"',
        },
      ],
    });
    const view = html(value);
    expect(view).not.toContain("<img");
    expect(view).not.toContain("<a ");
  });

  it.each(["inferred", "derived"] as const)(
    "does not colour a %s answer as verified",
    (outcome) => {
      expect(answerState(task({ outcome })).tone).not.toBe("verified");
    },
  );

  it("shows a file value that happens to read ABSENT as it is", () => {
    const view = html(
      task({ fields: [{ ...verification.fields[0], value: "ABSENT" }] }),
    );
    expect(view).toContain(">ABSENT<");
  });

  it("says when a field is absent and when a file was not read", () => {
    const view = html(
      task({
        outcome: "partial",
        fields: [
          { ...verification.fields[0], value: "ABSENT", state: "unknown" },
        ],
        unresolved: [{ source: "other.txt", reason: "not_read" }],
      }),
    );
    expect(view).toContain("not present");
    expect(view).toContain("other.txt was not read");
  });

  it("appears in the conversation under the question, not the compiled prompt", () => {
    const view = renderToStaticMarkup(
      <Messages
        tasks={[task()]}
        transcripts={{}}
        ready
        reduced
        onError={() => {}}
        onSpeak={() => {}}
      />,
    );
    expect(view).toContain("What port does the primary database use?");
    expect(view).not.toContain("compiled prompt");
    expect(view).not.toContain("Read aloud");
  });

  it("builds a local request and follows up only on a file answer", () => {
    expect(followUpOf([task()])).toBe("t1");
    expect(followUpOf([task({}, { status: "failed" })])).toBeNull();
    expect(followUpOf([])).toBeNull();
    const request = questionRequest("s", "r", "q?", ["a"], "t1");
    expect(request).toEqual({
      session_id: "s",
      request_id: "r",
      question: "q?",
      file_ids: ["a"],
      follow_up_of: "t1",
    });
    expect(request).not.toHaveProperty("cloud_consent");
  });

  it("offers files only when switched on, and says what happens to them", () => {
    const props = {
      files: [{ id: "1", name: "a.txt" }],
      selected: [],
      onToggle: () => {},
      onChange: () => {},
      following: false,
    };
    const off = renderToStaticMarkup(<FileAsk {...props} on={false} />);
    expect(off).toContain('aria-pressed="false"');
    expect(off).not.toContain("a.txt");
    const on = renderToStaticMarkup(<FileAsk {...props} on following />);
    expect(on).toContain("a.txt");
    expect(on).toContain("local model");
    expect(on).toContain("kept in this conversation");
    expect(on).toContain("Follows your last file question");
  });

  it("folds the picker to one line so that answers stay visible", () => {
    const props = {
      on: true,
      files: [
        { id: "1", name: "a.txt" },
        { id: "2", name: "b.json" },
      ],
      onToggle: () => {},
      onChange: () => {},
      following: false,
    };
    const choosing = renderToStaticMarkup(<FileAsk {...props} selected={[]} />);
    expect(choosing).toContain('open=""');
    // After a restart nothing is ticked, so the list must be there to tick.
    const reopened = renderToStaticMarkup(
      <FileAsk {...props} following selected={[]} />,
    );
    expect(reopened).toContain('open=""');
    for (const state of [{ following: true }, { busy: true }]) {
      const folded = renderToStaticMarkup(
        <FileAsk {...props} {...state} selected={["1", "2"]} />,
      );
      expect(folded).not.toContain('open=""');
      expect(folded).toContain("<summary>2 files: a.txt, b.json</summary>");
    }
  });

  it("turns the composer into a question box without cloud permissions", () => {
    const view = renderToStaticMarkup(
      <Composer
        input=""
        setInput={() => {}}
        running={false}
        canSend
        onSend={() => {}}
        onStop={() => {}}
        toolsAvailable
        setToolConsent={() => {}}
        onPace={() => {}}
        quickActions
        fileMode
      />,
    );
    expect(view).toContain("Ask about the selected files");
    expect(view).not.toContain("checkbox");
    expect(view).not.toContain("Response pace");
    expect(view).not.toContain("Prompt starters");
  });

  it("titles a file task by its question", () => {
    expect(taskTitle(task())).toBe(verification.question);
    expect(taskTitle({ ...task(), input: { content: "hi" } })).toBe("hi");
  });

  it("limits the picker to four files and says why it is empty", () => {
    const files = [1, 2, 3, 4, 5].map((n) => ({
      id: `${n}`,
      name: `${n}.txt`,
    }));
    const view = renderToStaticMarkup(
      <FilePicker
        files={files}
        selected={["1", "2", "3", "4"]}
        onChange={() => {}}
      />,
    );
    expect(view).toContain("4 of 4 selected");
    expect(view.match(/disabled=""/g)).toHaveLength(1);
    expect(
      renderToStaticMarkup(
        <FilePicker files={[]} selected={[]} onChange={() => {}} />,
      ),
    ).toContain("Choose a project folder");
  });
});
