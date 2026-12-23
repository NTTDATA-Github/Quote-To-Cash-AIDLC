/** Choices for the Add subsidiary form, and how the detail view names them. */
export const COUNTRIES = [
  { value: "US", label: "United States" },
  { value: "CA", label: "Canada" },
  { value: "NL", label: "Netherlands" },
  { value: "DE", label: "Germany" },
  { value: "SE", label: "Sweden" },
] as const;

export const LANGUAGES = [
  { value: "en-US", label: "English (United States)", short: "English" },
  { value: "nl", label: "Dutch", short: "Dutch" },
  { value: "de", label: "German", short: "German" },
  { value: "sv", label: "Swedish", short: "Swedish" },
  { value: "fr-CA", label: "French (Canada)", short: "French" },
] as const;

export const TIME_ZONES = [
  "America/New_York",
  "America/Chicago",
  "America/Los_Angeles",
  "America/Toronto",
  "Europe/Amsterdam",
  "Europe/Berlin",
  "Europe/Stockholm",
] as const;

export function languageName(tag: string): string {
  return LANGUAGES.find((l) => l.value === tag)?.short ?? tag;
}
