import { z } from "zod";

export const changeDescriptionSchema = z.object({
  description: z
    .string()
    .trim()
    .min(3, "Describe the change in a few words.")
    .max(200, "Keep it under 200 characters."),
});
export type ChangeDescriptionValues = z.infer<typeof changeDescriptionSchema>;

export const secretSchema = z.object({
  secret: z
    .string()
    .min(8, "A secret has at least 8 characters.")
    .max(512, "That is longer than any secret we accept.")
    .refine((s) => s.trim() === s, "Remove the spaces at the start or end."),
});
export type SecretValues = z.infer<typeof secretSchema>;

export const requestLimitSchema = z.object({
  maxConcurrent: z
    .number({ invalid_type_error: "Enter a whole number." })
    .int("Enter a whole number.")
    .min(1, "Allow at least 1 request at once.")
    .max(20, "Allow at most 20 requests at once."),
});
export type RequestLimitValues = z.infer<typeof requestLimitSchema>;
