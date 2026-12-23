import { useState } from "react";
import { Button } from "../Button/Button";
import styles from "./AssistantPrompt.module.css";

interface AssistantPromptProps {
  label: string;
  placeholder: string;
  submitLabel: string;
  pending?: boolean;
  disabled?: boolean;
  onSubmit: (request: string) => void;
}

const MAX_LENGTH = 500;

/** A one-line request to the assistant. It only proposes; nothing is applied from here. */
export function AssistantPrompt({
  label,
  placeholder,
  submitLabel,
  pending,
  disabled,
  onSubmit,
}: AssistantPromptProps) {
  const [request, setRequest] = useState("");
  const trimmed = request.trim();

  return (
    <form
      className={styles.box}
      onSubmit={(e) => {
        e.preventDefault();
        if (trimmed) onSubmit(trimmed);
      }}
    >
      <span className={styles.tag}>Assistant</span>
      <input
        className={styles.input}
        aria-label={label}
        placeholder={placeholder}
        value={request}
        maxLength={MAX_LENGTH}
        disabled={disabled}
        onChange={(e) => {
          setRequest(e.target.value);
        }}
      />
      <Button type="submit" disabled={disabled === true || !trimmed || pending === true}>
        {pending ? "Drafting…" : submitLabel}
      </Button>
    </form>
  );
}
