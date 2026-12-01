
"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, getMe } from "@/lib/api-client";
import { useToast } from "@/components/toast";
import type { MeOut } from "@/lib/types";

const BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/v1";

function StatusRow({
  label,
  ok,
}: {
  label: string;
  ok: boolean;
}) {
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
  const [unauthenticated, setUnauthenticated] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    setUnauthenticated(false);

    try {
      const data = await getMe();
      setMe(data);
    } catch (err) {
      setMe(null);

      if (err instanceof ApiError && err.status === 401) {
        setUnauthenticated(true);
      } else {
        setLoadError(
          "Could not load connection status. Check the backend connection and try again."
        );
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  function connectGoogle() {
    window.location.href = `${BASE_URL}/auth/google/start`;
  }

  async function disconnect() {
    if (busy) return;

    if (
      !window.confirm(
        "Disconnect Google? Handrail will remove its stored Google access."
      )
    ) {
      return;
    }

    setBusy(true);
    setNotice(null);

    try {
      const res = await fetch(`${BASE_URL}/connections/disconnect`, {
        method: "POST",
        credentials: "include",
        cache: "no-store",
      });

      if (res.status === 401) {
        setNotice("Your session has expired. Please connect again.");
        await refresh();
        return;
      }

      if (res.status === 502) {
        const payload = await res.json().catch(() => null);

        if (payload?.error?.details?.local_disconnected === true) {
          const message =
            "Disconnected locally, but Google revocation could not be confirmed. Remove Handrail access in your Google Account settings.";

          setNotice(message);
          showToast(message, "error");
          await refresh();
          return;
        }
      }

      if (!res.ok) {
        throw new Error(`Disconnect failed (${res.status})`);
      }

      setNotice("Google disconnected. Stored access was removed.");
      showToast("Google disconnected.", "info");
      await refresh();
    } catch {
      showToast(
        "Could not confirm disconnection. Refresh the connection status before retrying.",
        "error"
      );

      await refresh();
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
        Handrail connects to a dedicated Google sandbox account.
        Protected actions are governed by the Handrail gateway.
      </p>

      <section className="mt-6 rounded-lg border border-paper/20 p-4">
        <h2 className="font-display text-lg">Requested permissions</h2>

        <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-paper/70">
          <li>Gmail readonly: read email messages.</li>
          <li>Gmail compose: create and delete drafts and send messages.</li>
          <li>Gmail insert: intended for sandbox mailbox insertion only.</li>
          <li>Calendar events: read and manage calendar events.</li>
        </ul>

        <p className="mt-4 text-sm text-paper/60">
          Arena email injection currently operates in mock mode.
          Real Google OAuth is unavailable while MOCK_MODE is enabled.
          Use only the dedicated sandbox account for real-mode testing.
        </p>
      </section>

      {loading && (
        <p role="status" className="mt-6 text-paper/70">
          Loading connection status...
        </p>
      )}

      {unauthenticated && (
        <p role="status" className="mt-6 text-sm text-paper/70">
          You are not signed in. Connect Google to begin.
        </p>
      )}

      {loadError && (
        <div className="mt-6 rounded-lg border border-block bg-block/10 p-3">
          <p role="alert" className="text-sm">{loadError}</p>

          <button
            type="button"
            onClick={() => void refresh()}
            className="mt-3 text-sm underline"
          >
            Retry
          </button>
        </div>
      )}

      {notice && (
        <p
          role="status"
          className="mt-6 rounded-lg border border-paper/20 p-3 text-sm"
        >
          {notice}
        </p>
      )}

      {me && (
        <section className="mt-6 flex flex-col gap-3">
          <p className="text-sm text-paper/70">
            Signed in as {me.email}
          </p>

          <StatusRow label="Gmail" ok={gmail} />
          <StatusRow label="Google Calendar" ok={calendar} />
        </section>
      )}

      {!loading && (
        <div className="mt-6 flex flex-col gap-3">
          {!(gmail && calendar) && (
            <button
              type="button"
              onClick={connectGoogle}
              disabled={busy}
              className="rounded-lg bg-rail px-4 py-3 text-base font-medium text-paper disabled:opacity-50"
            >
              Connect Google
            </button>
          )}

          {(gmail || calendar) && (
            <button
              type="button"
              onClick={() => void disconnect()}
              disabled={busy}
              className="rounded-lg border border-block px-4 py-3 text-base text-block disabled:opacity-50"
            >
              {busy ? "Disconnecting..." : "Disconnect Google"}
            </button>
          )}
        </div>
      )}
    </main>
  );
}
