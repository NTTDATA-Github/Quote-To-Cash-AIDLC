import { CircleHelp } from "lucide-react";
import styles from "./SignInHelp.module.css";

/**
 * FE-21: no real backend genuinely fits free-text sign-in Q&A — the only real chat
 * services (BE-02/BE-13) extract a structured field-mapping/override change from a list
 * of fields, which sign-in has none of; bending them to this shape would mean inventing a
 * backend, not reusing one. This is a plain, static reference instead — a small,
 * dismissible `<details>`, never claimed as a live assistant, grounded only in copy this
 * step already shows.
 */
const FAQ: { question: string; answer: (erp: string) => string }[] = [
  {
    question: "What do I need to sign in?",
    answer: (erp) =>
      `A dedicated integration user's username and password for ${erp} — never a personal account. Nothing else is needed to test sign-in.`,
  },
  {
    question: "Where does the password go?",
    answer: () =>
      "Straight into a secure vault. Once saved, nobody — including our support team — can view it again; you can only replace it.",
  },
  {
    question: "\u201cSave and test sign-in\u201d failed. What now?",
    answer: (erp) =>
      `The text under the button names the reason ${erp} gave. Double-check the username and password, then try again — nothing is saved until the test succeeds.`,
  },
  {
    question: "The password isn't mine to give. What now?",
    answer: () =>
      "Use \u201cInvite a colleague\u201d below. They get a one-time link that opens only this step and expires after 72 hours; nobody else sees what they type.",
  },
  {
    question: "Does the password expire?",
    answer: () =>
      "Only if you set an expiry date below. We remind you 14 days before it lapses, so orders never stop.",
  },
];

export function SignInHelp({ erpShortName }: { erpShortName: string }) {
  return (
    <details className={styles.help}>
      <summary className={styles.summary}>
        <CircleHelp size={16} aria-hidden="true" />
        Sign-in questions?
      </summary>
      <div className={styles.body}>
        <p className={styles.note}>Fixed reference answers below, not a live assistant.</p>
        <dl className={styles.list}>
          {FAQ.map(({ question, answer }) => (
            <div key={question} className={styles.item}>
              <dt className={styles.question}>{question}</dt>
              <dd className={styles.answer}>{answer(erpShortName)}</dd>
            </div>
          ))}
        </dl>
      </div>
    </details>
  );
}
