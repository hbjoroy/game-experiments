// Android browsers vibrate. Safari on iPhone has no vibration API, so nothing may depend on it.
export const buzz = (pattern: number | number[]) => {
  try {
    navigator.vibrate?.(pattern);
  } catch {
    // Some embedded browsers throw instead of returning false.
  }
};
