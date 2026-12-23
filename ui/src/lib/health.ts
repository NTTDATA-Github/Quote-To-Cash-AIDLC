import type { Tone } from "@/components";
import type { ConnectionHealth } from "@/data/types";

/** Operator wording and badge role for a connection's health. */
export const HEALTH: Record<ConnectionHealth, { label: string; tone: Tone }> = {
  working: { label: "Working", tone: "success" },
  cant_sign_in: { label: "Can't sign in", tone: "danger" },
  unreachable: { label: "Unreachable", tone: "danger" },
  not_live: { label: "Not live", tone: "neutral" },
  paused: { label: "Paused", tone: "neutral" },
};
