"use client";

import { useCallback, useEffect, useState } from "react";
import { getMe } from "@/lib/api-client";
import { useToast } from "@/components/toast";
import type { MeOut } from "@/lib/types";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/v1";

function StatusRow({ label, ok }: { label: string; ok: boolean }) {
  return (
    <div className="flex items-center justify-between rounded-lg border border-paper/20 px-4 py-3">
      <span>{label}</span>
      <span className={ok ? "font-medium text-approve" : "text-paper/60"}>
        {ok ? "Connected" : "Not connected"}
      </span>
    </div>
  );
}

export default function ConnectPage() {
  const { showToast } = useToast();
  const [me, setMe] = useState<MeOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    setLoadError(null);
    try {
      setMe(await getMe());
    } catch {
      setMe(null);
      setLoadError("Could not load your connection status. Is the backend running?");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  function connectGoogle() {
    window.location.href = `${BASE_URL}/auth/google/start`;
  }

  async function disconnect() {
    if (!window.confirm("Disconnect Google? Handrail will delete its stored access.")) return;
    setBusy(true);
    try {
      const res = await fetch(`${BASE_URL}/connections/disconnect`, { method: "POST" });
      if (!res.ok) throw new Error(`status ${res.status}`);
      showToast("Google disconnected. Stored access was deleted.", "info");
      await refresh();
    } catch {
      showToast("Could not disconnect. Please try again.", "error");
    } finally {
      setBusy(false);
    }
  }

  const gmail = me?.connected.gmail ?? false;
  const calendar = me?.connected.calendar ?? false;

  return (
    <main className="mx-auto max-w-md px-4 py-10">
      <h1 className="font-display text-3xl">Connect Google</h1>
      <p className="mt-2 text-paper/70">
        Handrail asks for the minimum access it needs: read your mail, create drafts, and manage
        calendar events. You can disconnect at any time.
      </p>

      {loading && <p className="mt-6 text-paper/70">Loading status...</p>}

      {loadError && (
        <p role="alert" className="mt-6 rounded-lg border border-block bg-block/10 px-3 py-2 text-sm">
          {loadError}
        </p>
      )}

      {me && (
        <section className="mt-6 flex flex-col gap-3">
          <p className="text-sm text-paper/70">Signed in as {me.email}</p>
          <StatusRow label="Gmail" ok={gmail} />
          <StatusRow label="Google Calendar" ok={calendar} />

          <div className="mt-3 flex flex-col gap-3">
            {!(gmail && calendar) && (
              <button type="button" onClick={connectGoogle}
                className="rounded-lg bg-rail px-4 py-3 text-base font-medium text-paper">
                Connect Google
              </button>
            )}
            {(gmail || calendar) && (
              <button type="button" onClick={disconnect} disabled={busy}
                className="rounded-lg border border-block px-4 py-3 text-base text-block disabled:opacity-50">
                {busy ? "Disconnecting..." : "Disconnect Google"}
              </button>
            )}
          </div>
        </section>
      )}
    </main>
  );
}