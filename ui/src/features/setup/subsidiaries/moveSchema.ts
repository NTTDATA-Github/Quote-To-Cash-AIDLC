import { z } from "zod";
import { isIsoDate } from "./dates";

/** The Change where orders go form. `today` is an ISO date; the switch-over can't be earlier. */
export function moveSchema(today: string) {
  return z.object({
    toConnectionId: z.string().min(1, "Pick the connection to move to."),
    switchOverOn: z
      .string()
      .refine(isIsoDate, "Pick a date.")
      .refine((d) => d >= today, "Pick today or a later date."),
    note: z.string().trim().max(500, "Keep it under 500 characters."),
  });
}

export type MoveFormValues = z.infer<ReturnType<typeof moveSchema>>;
