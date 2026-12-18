/** Result of every Server Action form submission (serialisable). */
export type ActionState = {
  ok?: boolean;
  error?: string;
  message?: string;
  /** Id of the record the action created or opened, when the caller needs to go to it. */
  id?: string;
  /** Timestamp so the client reacts once per submission. */
  at?: number;
};
