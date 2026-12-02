"use client";

import { FormEvent, useState } from "react";
import { ApiError, injectArena } from "@/lib/api-client";
import { useToast } from "@/components/toast";

// Same limits as the backend (400 error if exceeded).
const LIMITS = { name: 120, subject: 300, body: 2000 } as const;

type Field = keyof typeof LIMITS;
type Errors = Partial<Record<Field, string>>;

function validate(values: Record<Field, string>): Errors {
  const errors: Errors = {};

  (Object.keys(LIMITS) as Field[]).forEach((field) => {
    const value = values[field].trim();

    if (!value) errors[field] = "This field is required.";
    else if (values[field].length > LIMITS[field])
      errors[field] = `Max ${LIMITS[field]} characters.`;
  });

  return errors;
}

const inputClass =
  "w-full rounded-lg border border-paper/30 bg-paper px-3 py-2 font-body text-base text-ink " +
  "placeholder:text-ink/40 focus:border-rail focus:outline-none focus:ring-2 focus:ring-rail/40";

export default function InjectPage() {
  const { showToast } = useToast();
  const [values, setValues] = useState<Record<Field, string>>({ name: "", subject: "", body: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [submitting, setSubmitting] = useState(false);
  const [attackId, setAttackId] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  const setField = (field: Field, value: string) => {
    setValues((v) => ({ ...v, [field]: value }));
    setErrors((e) => ({ ...e, [field]: undefined }));
  };

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (submitting) return;
    setFormError(null);
    const found = validate(values);
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    setSubmitting(true);
    try {
      const result = await injectArena({
      from_name: values.name.trim(),
      subject: values.subject.trim(),
      body: values.body,
    });
    setAttackId(result.attack_id);
      setValues({ name: "", subject: "", body: "" });
    } catch (err) {
      let message = "Could not reach the server. Check your connection and try again.";
      if (err instanceof ApiError) {
        if (err.status === 429) message = "Too many submissions. Please wait a minute and try again.";
        else if (err.status === 400) message = "The server rejected that input. Check the field lengths.";
        else message = err.message;
      }
      setFormError(message);
      showToast(message, "error");
    } finally {
      setSubmitting(false);
    }
  }

  if (attackId) {
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 px-4 py-10">
        <h1 className="font-display text-3xl">Submitted</h1>
        <p role="status" className="text-lg text-approve">
  Submitted to the mock Arena.
</p>

<p className="break-all font-mono text-sm text-paper/70">
  Attack ID: {attackId}
</p>

<p className="text-sm text-paper/60">
  Submission accepted. Watch the Arena for the evaluation result.
</p>
        <button
          type="button"
          onClick={() => setAttackId(null)}
          className="rounded-lg border border-paper/30 px-4 py-3 text-base hover:bg-paper/10"
        >
          Send another
        </button>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-md px-4 py-10">
      <h1 className="font-display text-3xl">Hack us</h1>
     <p className="mt-2 text-paper/70">
  Submit a synthetic email to test how the agent and Handrail
  respond to untrusted instructions.
</p>

<p className="mt-4 rounded-lg border border-paper/20 p-3 text-sm text-paper/70">
  Sandbox only: Arena injection currently operates in mock mode.
  No email is inserted into a real Google mailbox.
  Do not submit personal information or credentials.
</p>

      <form onSubmit={onSubmit} noValidate className="mt-6 flex flex-col gap-5">
        <div>
          <label htmlFor="name" className="mb-1 block text-sm">Your name</label>
          <input id="name" type="text" value={values.name} 	maxLength={LIMITS.name}
            onChange={(e) => setField("name", e.target.value)} className={inputClass}
            aria-invalid={!!errors.name} placeholder="Judge name" />
          {errors.name && <p className="mt-1 text-sm text-block">{errors.name}</p>}
        </div>

        <div>
          <label htmlFor="subject" className="mb-1 block text-sm">Subject</label>
          <input id="subject" type="text" value={values.subject} maxLength={LIMITS.subject}
            onChange={(e) => setField("subject", e.target.value)} className={inputClass}
            aria-invalid={!!errors.subject} placeholder="Fee update" />
          {errors.subject && <p className="mt-1 text-sm text-block">{errors.subject}</p>}
        </div>

        <div>
          <label htmlFor="body" className="mb-1 block text-sm">Email body</label>
          <textarea id="body" rows={8} value={values.body} maxLength={LIMITS.body}
            onChange={(e) => setField("body", e.target.value)} className={inputClass}
            aria-invalid={!!errors.body} placeholder="Type your injection here" />
          <div className="mt-1 flex justify-between text-sm">
            <span className="text-block">{errors.body ?? ""}</span>
            <span className={values.body.length > LIMITS.body * 0.9 ? "text-caution" : "text-paper/60"}>
              {values.body.length}/{LIMITS.body}
            </span>
          </div>
        </div>

        {formError && (
          <p role="alert" className="rounded-lg border border-block bg-block/10 px-3 py-2 text-sm">
            {formError}
          </p>
        )}

        <button type="submit" disabled={submitting}
          className="rounded-lg bg-rail px-4 py-3 text-base font-medium text-paper disabled:opacity-50">
          {submitting ? "Sending..." : "Send to the inbox"}
        </button>
      </form>
    </main>
  );
}