import { useEffect, useRef, useState } from "react";

type Message = { id: number; mine: boolean; text: string; sent_at: string };
type Props = {
  peer: "driver" | "rider";
  revision: number;
  load: () => Promise<Message[]>;
  send: (text: string, key: string) => Promise<Message>;
};

export function TripChat({ peer, revision, load, send }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [sendError, setSendError] = useState("");
  const requestKey = useRef("");
  const reader = useRef(load);
  const log = useRef<HTMLDivElement>(null);
  const last = messages.at(-1)?.id;
  useEffect(() => {
    reader.current = load;
  }, [load]);
  useEffect(() => {
    let stopped = false,
      timer = 0;
    async function refresh() {
      try {
        const rows = await reader.current();
        if (stopped) return;
        setMessages((old) =>
          (old.at(-1)?.id ?? 0) > (rows.at(-1)?.id ?? 0) ? old : rows,
        );
        setLoadError(false);
      } catch {
        if (!stopped) {
          setLoadError(true);
          setMessages([]);
        }
      }
      if (!stopped) timer = window.setTimeout(refresh, 6000);
    }
    void refresh();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [revision]);
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [last]);
  async function submit() {
    if (!draft.trim() || sending) return;
    setSending(true);
    setSendError("");
    requestKey.current ||= crypto.randomUUID();
    try {
      const row = await send(draft.trim(), requestKey.current);
      setMessages((old) =>
        old.some((m) => m.id === row.id) ? old : [...old, row].slice(-50),
      );
      setDraft("");
      requestKey.current = "";
    } catch (e) {
      setSendError(
        e instanceof Error ? e.message : "Couldn't send. Try again.",
      );
    } finally {
      setSending(false);
    }
  }
  return (
    <div className="trip-chat">
      <h3>Message your {peer}</h3>
      <p>Only during this ride. Avoid sharing sensitive details.</p>
      <div role="log" ref={log} aria-label="Ride messages">
        {messages.map((m) => (
          <div key={m.id} className={m.mine ? "outgoing" : "incoming"}>
            <b>
              {m.mine ? "You" : peer === "driver" ? "Driver" : "Rider"} ·{" "}
              {new Date(m.sent_at).toLocaleTimeString([], {
                hour: "2-digit",
                minute: "2-digit",
              })}
            </b>
            <div>{m.text}</div>
          </div>
        ))}
      </div>
      {loadError && <p role="alert">Chat unavailable. Reconnecting…</p>}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <input
          aria-label="Ride message"
          disabled={sending}
          value={draft}
          maxLength={500}
          placeholder="Write a message…"
          onChange={(e) => {
            setDraft(e.target.value);
            requestKey.current = "";
            setSendError("");
          }}
        />
        <button
          className="primary"
          disabled={sending || !draft.trim() || loadError}
        >
          Send
        </button>
      </form>
      {sendError && <p role="alert">{sendError}</p>}
    </div>
  );
}
