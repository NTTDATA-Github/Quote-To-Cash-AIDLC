import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Button, Caption, Cluster, Code, ErrorText, Panel, SparkleIcon } from "@/components";
import { describeRule, mappingApi } from "@/data/mapping/api";
import type { ChatMessage, ProposedFieldChange } from "@/data/mapping/types";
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
  /** That field's real id (BE-29), sent as a structured GraphQL variable instead of relying
   * only on `fieldLabel`'s text prefix and the model re-inferring scope each turn. */
  fieldId: Id | null;
  /** Lets a type-level caller (Overview, BE-02) reuse this panel with its own wording;
   * Field Mapping's own field-level defaults are unchanged when these are omitted. */
  title?: string;
  placeholder?: string;
  emptyHint?: string;
}

/** A running conversation about this mapping draft, open beside the field list and detail.
 * Real extraction (BE-13): every message goes to the operator GraphQL API's Field Mapping
 * chat extraction, which resolves it to a structured, reviewable proposed change — shown
 * below, never applied until "Add to the draft" is clicked — or an honest clarifying
 * question when it can't. */
export function MappingChatPanel({
  typeId,
  version,
  erpShortName,
  readOnly,
  fieldLabel,
  fieldId,
  title = "Ask about this mapping",
  placeholder = "e.g. Use the price before discount instead",
  emptyHint = 'Describe a change in your own words, e.g. "Use the price before discount instead."',
}: MappingChatPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [proposal, setProposal] = useState<ProposedFieldChange | null>(null);
  const [appliedNote, setAppliedNote] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const messagesRef = useRef<HTMLDivElement>(null);

  const send = useMutation({
    mutationFn: (message: string) =>
      mappingApi.chat({ typeId, version, history: messages, message, fieldLabel, fieldId }),
    onSuccess: (reply) => {
      setMessages((prev) => [...prev, reply.message]);
      setProposal(reply.proposal);
      setAppliedNote(null);
    },
  });

  const accept = useMutation({
    mutationFn: (change: ProposedFieldChange) => mappingApi.applyChatChange({ typeId, change }),
    onSuccess: (_result, change) => {
      setAppliedNote(
        `Saved "${change.target}" to the draft. It waits for approval before connections use it.`,
      );
      setProposal(null);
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
    setProposal(null);
    setAppliedNote(null);
    accept.reset();
    send.mutate(text);
  }

  return (
    <Panel
      title={
        <span className={styles.title}>
          <SparkleIcon />
          {title}
        </span>
      }
      flush
      accent
    >
      <div className={styles.body}>
        <p className={styles.scope}>
          {fieldLabel ? `Talking about: ${fieldLabel}.` : `Talking about the ${erpShortName} mapping.`} A
          change here applies to every {erpShortName} connection, never just one.
        </p>
        <div className={styles.messages} ref={messagesRef} role="log" aria-live="polite">
          {messages.length === 0 && <p className={styles.empty}>{emptyHint}</p>}
          {messages.map((m) => (
            <p key={m.id} className={m.role === "user" ? styles.fromUser : styles.fromAssistant}>
              {m.text}
            </p>
          ))}
          {send.isPending && <p className={styles.pending}>Thinking…</p>}
          {send.isError && (
            <p role="alert">
              <ErrorText>Couldn't reach the assistant. {send.error.message}</ErrorText>
            </p>
          )}
        </div>
        {proposal && (
          <section className={styles.proposal} aria-label="Proposed change">
            <p className={styles.proposalText}>
              Change <Code>{proposal.target}</Code> for <strong>all {erpShortName} connections</strong>: from{" "}
              <Code>{describeRule(proposal.oldTransform, proposal.oldRule)}</Code> to{" "}
              <Code>{describeRule(proposal.newTransform, proposal.newRule)}</Code>.
            </p>
            <Caption as="p">
              {proposal.why} (confidence {proposal.confidence}%)
            </Caption>
            {accept.isError && (
              <p role="alert">
                <ErrorText>Couldn't save it. {accept.error.message}</ErrorText>
              </p>
            )}
            <Cluster gap="xs">
              <Button
                variant="primary"
                disabled={accept.isPending}
                onClick={() => {
                  accept.mutate(proposal);
                }}
              >
                {accept.isPending ? "Saving…" : "Add to the draft"}
              </Button>
              <Button
                disabled={accept.isPending}
                onClick={() => {
                  setProposal(null);
                }}
              >
                Discard
              </Button>
            </Cluster>
          </section>
        )}
        {appliedNote && (
          <p role="status" className={styles.appliedNote}>
            {appliedNote}
          </p>
        )}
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
            placeholder={placeholder}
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
