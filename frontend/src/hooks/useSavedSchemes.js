import { useCallback, useEffect, useState } from "react";

const STORAGE_KEY = "scheme_portal_saved_scheme_ids";

/**
 * NOTE: the architecture defines a SavedSchemes collection, but no backend
 * API for it was built in this project. Rather than fabricate a fake
 * endpoint, saved schemes are persisted client-side (localStorage) for now
 * — functionally complete for a single-browser user, but not synced across
 * devices. Swapping to a real backend later just means replacing this
 * hook's internals with API calls; every consumer (SchemeCard, SavedSchemes
 * page) already goes through this hook's interface.
 */
function readSavedIds() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

export function useSavedSchemes() {
  const [savedIds, setSavedIds] = useState(readSavedIds);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(savedIds));
  }, [savedIds]);

  const isSaved = useCallback((id) => savedIds.includes(id), [savedIds]);

  const toggleSaved = useCallback((id) => {
    setSavedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }, []);

  return { savedIds, isSaved, toggleSaved };
}
