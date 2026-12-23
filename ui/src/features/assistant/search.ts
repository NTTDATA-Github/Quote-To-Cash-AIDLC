/** URL state of the Assistant screen: the open conversation. */
export type AssistantSearch = Record<string, never>;

export function validateAssistantSearch(_search: Record<string, unknown>): AssistantSearch {
  return {};
}
