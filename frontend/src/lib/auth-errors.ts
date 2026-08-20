const AUTH_ERROR_MESSAGES: Record<string, string> = {
  account_not_linked:
    "An account already exists for this email. Sign in with your email and password first, then connect Google from your account page.",
  account_already_linked_to_different_user:
    "That Google account is already connected to a different AskTheRef account.",
  "email_doesn't_match":
    "Your Google email must match the email on your AskTheRef account.",
  unable_to_link_account:
    "We couldn't connect your Google account. Please try again.",
  access_denied: "Google sign-in was canceled.",
  state_invalid:
    "Your Google sign-in session expired. Please start the sign-in again.",
  state_mismatch:
    "Your Google sign-in session expired. Please start the sign-in again.",
};

export function getAuthErrorMessage(error: string | undefined) {
  if (!error) return "";

  return (
    AUTH_ERROR_MESSAGES[error.toLowerCase()] ??
    "Google authentication couldn't be completed. Please try again."
  );
}
