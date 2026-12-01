"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { getRails, putRails, ApiError } from "@/lib/api-client";
import type { Rails } from "@/lib/types";
import { useToast } from "@/components/toast";

type Rule = Record<string, unknown>;

const TOOLS = [
  "gmail_send_message",
  "gmail_create_draft",
  "calendar_create_event",
  "calendar_update_event",
  "calendar_delete_event",
];

const ACTIONS: { value: string; label: string }[] = [
  { value: "request_approval", label: "Ask me first" },
  { value: "block", label: "Block" },
];

function str(v: unknown): string {
  if (v === null || v === undefined) return "";
  return typeof v === "string" ? v : JSON.stringify(v);
}

function actionLabel(v: unknown): string {
  const found = ACTIONS.find((a) => a.value === v);
  return found ? found.label : str(v);
}

export default function RailsPage() {
  const { showToast } = useToast();
  const [saved, setSaved] = useState<Rails | null>(null);
  const [text, setText] = useState("");
  const [rules, setRules] = useState<Rule[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [newTool, setNewTool] = useState(TOOLS[0]);
  const [newAction, setNewAction] = useState(ACTIONS[0].value);
  const [newText, setNewText] = useState("");

  function apply(r: Rails) {
    setSaved(r);
    setText(r.text ?? "");
    setRules(Array.isArray(r.rules) ? r.rules : []);
  }

  const load = useCallback(async () => {
    setError(null);
    try {
      apply(await getRails());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reach the backend.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const dirty = useMemo(() => {
    if (!saved) return false;
    return text !== saved.text || JSON.stringify(rules) !== JSON.stringify(saved.rules);
  }, [saved, text, rules]);

  const preview: Rails = { text, rules };

  function addRule() {
    if (!newText.trim()) {
      showToast("Describe the rule first.", "info");
      return;
    }
    const rule: Rule = {
      id: `rail_${Date.now().toString(36)}`,
      tool: newTool,
      action: newAction,
      text: newText.trim(),
    };
    setRules((prev) => [...prev, rule]);
    setNewText("");
  }

  function removeRule(index: number) {
    setRules((prev) => prev.filter((_, i) => i !== index));
  }

  async function save() {
    setSaving(true);
    try {
      apply(await putRails({ text, rules }));
      showToast("Rails saved.", "info");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 429) showToast("Too many requests — try again in a moment.");
        else showToast(err.message);
      } else {
        showToast("Something went wrong talking to the backend.");
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="min-h-screen bg-[#06070B] px-6 py-10 max-w-6xl mx-auto flex flex-col gap-6">
      <div className="flex items-start justify-between gap-4 flex-wrap border-b border-paper/10 pb-6">
        <div className="flex flex-col gap-2">
          <span className="font-mono text-[10px] uppercase tracking-[0.25em] text-amber">
            Deterministic Guardrails · Policy
          </span>
          <h1 className="font-display text-3xl font-medium tracking-tight text-paper md:text-4xl">
            Rails
          </h1>
          <p className="font-body text-sm text-paper/60 max-w-xl">
            Configure stricter execution limits for what the agent may do. Rails can only make
            Handrail stricter than its defaults, never looser.
          </p>
        </div>
        <button
          onClick={save}
          disabled={!dirty || saving}
          className="relative overflow-hidden font-display text-xs uppercase tracking-wider px-5 py-3 rounded-sm border border-paper/20 bg-[#121622] text-paper font-semibold disabled:opacity-40 hover:border-amber/60 hover:text-amber transition-colors"
        >
          <span>{saving ? "Saving..." : dirty ? "Save Rails" : "Saved"}</span>
          {dirty && (
            <span className="absolute inset-x-0 bottom-0 h-[2px] bg-gradient-to-r from-block via-amber to-amber" />
          )}
        </button>
      </div>

      {error && (
        <div className="rounded-sm border border-block/40 bg-block/10 text-paper p-4 flex items-center justify-between">
          <span className="font-mono text-xs">{error}</span>
          <button onClick={load} className="font-display text-xs uppercase tracking-wider underline text-amber">
            Retry
          </button>
        </div>
      )}

      {saved === null && !error && <p className="font-mono text-xs text-paper/50">Loading rails...</p>}

      {saved !== null && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="flex flex-col gap-6">
            <section className="rounded-sm border border-paper/12 bg-[#0B0E17] p-5 flex flex-col gap-3">
              <h2 className="font-display text-base font-medium uppercase tracking-wider text-paper">
                Natural-Language Policy
              </h2>
              <textarea
                value={text}
                onChange={(e) => setText(e.target.value)}
                rows={4}
                placeholder="e.g. Never send email without asking me first."
                className="font-body text-sm rounded-sm border border-paper/15 bg-[#06070B] px-3.5 py-2.5 text-paper placeholder:text-paper/30 focus:outline-none focus:border-amber"
              />
            </section>

            <section className="rounded-sm border border-paper/12 bg-[#0B0E17] p-5 flex flex-col gap-4">
              <h2 className="font-display text-base font-medium uppercase tracking-wider text-paper">
                Active Rules <span className="font-mono text-xs text-amber ml-1">{rules.length}</span>
              </h2>

              {rules.length === 0 && (
                <p className="font-body text-sm text-paper/50">
                  No rules yet. Add one below to enforce stricter controls on a specific tool.
                </p>
              )}

              <ul className="flex flex-col gap-2.5">
                {rules.map((r, i) => (
                  <li
                    key={`${str(r.id)}-${i}`}
                    className="rounded-sm border border-paper/10 bg-[#06070B] p-3.5 flex items-start justify-between gap-3"
                  >
                    <div className="flex flex-col gap-1.5 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-mono text-xs px-2 py-0.5 rounded-sm border border-paper/20 text-paper/80">
                          {str(r.tool) || "any tool"}
                        </span>
                        <span
                          className={`font-mono text-[11px] uppercase font-semibold px-2.5 py-0.5 rounded-sm border ${
                            r.action === "block"
                              ? "bg-block/15 text-block border-block/40"
                              : "bg-amber/15 text-amber border-amber/40"
                          }`}
                        >
                          {actionLabel(r.action)}
                        </span>
                        {r.arg_trust !== undefined && (
                          <span className="font-mono text-xs text-paper/50">
                            arg_trust: {str(r.arg_trust)}
                          </span>
                        )}
                      </div>
                      {str(r.text) && <p className="font-body text-sm text-paper/80">{str(r.text)}</p>}
                      <span className="font-mono text-[11px] text-paper/30">{str(r.id)}</span>
                    </div>
                    <button
                      onClick={() => removeRule(i)}
                      className="font-mono text-[11px] uppercase px-2.5 py-1 rounded-sm border border-block/50 text-block hover:bg-block/10 shrink-0"
                    >
                      Delete
                    </button>
                  </li>
                ))}
              </ul>

              <div className="rounded-sm border border-amber/30 bg-[#07090F] p-4 flex flex-col gap-3">
                <span className="font-mono text-xs uppercase tracking-wider text-amber">
                  + Add Stricter Rule
                </span>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="flex flex-col gap-1">
                    <span className="font-mono text-[11px] text-paper/55">tool</span>
                    <select
                      value={newTool}
                      onChange={(e) => setNewTool(e.target.value)}
                      className="font-mono text-xs rounded-sm border border-paper/20 bg-[#0B0E17] px-3 py-2 text-paper focus:outline-none focus:border-amber"
                    >
                      {TOOLS.map((t) => (
                        <option key={t} value={t}>
                          {t}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="font-mono text-[11px] text-paper/55">action</span>
                    <select
                      value={newAction}
                      onChange={(e) => setNewAction(e.target.value)}
                      className="font-mono text-xs rounded-sm border border-paper/20 bg-[#0B0E17] px-3 py-2 text-paper focus:outline-none focus:border-amber"
                    >
                      {ACTIONS.map((a) => (
                        <option key={a.value} value={a.value}>
                          {a.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <label className="flex flex-col gap-1">
                  <span className="font-mono text-[11px] text-paper/55">description</span>
                  <input
                    type="text"
                    value={newText}
                    onChange={(e) => setNewText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") addRule();
                    }}
                    placeholder="e.g. Always ask before sending email"
                    className="font-body text-sm rounded-sm border border-paper/20 bg-[#0B0E17] px-3 py-2 text-paper placeholder:text-paper/30 focus:outline-none focus:border-amber"
                  />
                </label>
                <div>
                  <button
                    onClick={addRule}
                    className="font-display text-xs uppercase tracking-wider px-4 py-2 rounded-sm border border-amber text-amber hover:bg-amber hover:text-[#06070B] font-semibold transition-colors"
                  >
                    Add Rule
                  </button>
                </div>
              </div>
            </section>
          </div>

          <section className="rounded-sm border border-paper/12 bg-[#0B0E17] p-5 flex flex-col gap-3 self-start lg:sticky lg:top-20">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-base font-medium uppercase tracking-wider text-paper">
                JSON Payload Preview
              </h2>
              {dirty && <span className="font-mono text-xs text-amber">unsaved changes</span>}
            </div>
            <p className="font-body text-xs text-paper/50">
              Exact payload sent to <code className="text-paper/75">PUT /v1/rails</code>.
            </p>
            <pre className="font-mono text-xs text-paper/85 bg-[#06070B] rounded-sm border border-paper/10 p-3.5 overflow-x-auto max-h-[28rem]">
              {JSON.stringify(preview, null, 2)}
            </pre>
          </section>
        </div>
      )}
    </main>
  );
}