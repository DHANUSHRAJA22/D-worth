import { ApiError } from "@/lib/api";

/** Produce a safe, readable message from an API or network error. */
export function errorMessage(error: unknown, fallback = "Request failed. Please try again."): string {
  if (error instanceof ApiError) {
    if (error.details.length > 0) {
      const details = error.details
        .map((detail) => `${detail.field}: ${detail.message}`)
        .join("; ");
      return `${error.message} (${details})`;
    }
    return error.message;
  }
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}
