import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Button, Caption, ErrorText, Panel } from "@/components";
import { mappingApi } from "@/data/mapping/api";
import type { ChatMessage } from "@/data/mapping/types";
import type { Id } from "@/data/types";
import { newId } from "@/lib/ids";
import styles from "./MappingChatPanel.module.css";

const MAX_LENGTH = 500;

interface MappingChatPanelProps {
  typeId: Id;
  version: number;
  erpShortName: string;
  readOnly: boolean;
  /** The field currently open in the detail pane, for context; null when none is selected. */
  fieldLabel: string | null;
}

/** A running conversation about this mapping draft, open beside the field list and detail. */
export function MappingChatPanel({
  typeId,
  version,
  erpShortName,
  readOnly,
  fieldLabel,
}: MappingChatPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const messagesRef = useRef<HTMLDivElement>(null);

  const send = useMutation({
    mutationFn: (message: string) =>
      mappingApi.chat({ typeId, version, history: messages, message, fieldLabel }),
    onSuccess: (reply) => {
      setMessages((prev) => [...prev, reply]);
    },
  });

  // Scroll just this panel's own message list, never the page around it.
  useEffect(() => {
    const el = messagesRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, send.isPending]);

  function submit() {
    const text = draft.trim();
    if (!text || readOnly || send.isPending) return;
    const mine: ChatMessage = { id: newId("chat"), role: "user", text };
    setMessages((prev) => [...prev, mine]);
    setDraft("");
    send.mutate(text);
  }

  return (
    <Panel title="Ask about this mapping" flush>
      <div className={styles.body}>
        <p className={styles.scope}>
          {fieldLabel ? `Talking about: ${fieldLabel}` : `Talking about the ${erpShortName} mapping`}
        </p>
        <div className={styles.messages} ref={messagesRef} role="log" aria-live="polite">
          {messages.length === 0 && (
            <p className={styles.empty}>
              Describe a change in your own words, e.g. "Use the price before discount instead."
            </p>
          )}
          {messages.map((m) => (
            <p key={m.id} className={m.role === "user" ? styles.fromUser : styles.fromAssistant}>
              {m.text}
            </p>
          ))}
          {send.isPending && <p className={styles.pending}>Thinking…</p>}
          {send.isError && (
            <p role="alert">
              <ErrorText>Couldn't send. {send.error.message}</ErrorText>
            </p>
          )}
        </div>
        <form
          className={styles.form}
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <textarea
            className={styles.input}
            aria-label="Describe a change"
            placeholder="e.g. Use the price before discount instead"
            value={draft}
            maxLength={MAX_LENGTH}
            disabled={readOnly}
            onChange={(e) => {
              setDraft(e.target.value);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
          />
          <Button type="submit" variant="primary" disabled={readOnly || !draft.trim() || send.isPending}>
            Send
          </Button>
        </form>
        {readOnly && (
          <div className={styles.readOnlyNote}>
            <Caption as="p">This version is live and read-only. Pick the draft to ask for a change.</Caption>
          </div>
        )}
      </div>
    </Panel>
  );
}
