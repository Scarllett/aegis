import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";

const PARAM = "olay";

/** Olay detay paneli URLde ?olay=<id> olarak tutulur: her sayfadan açılır ve paylaşılabilir. */
export function useAlertDrawer() {
  const [params, setParams] = useSearchParams();
  const openId = params.get(PARAM);

  const open = useCallback(
    (id) =>
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        next.set(PARAM, id);
        return next;
      }),
    [setParams],
  );

  const close = useCallback(
    () =>
      setParams((prev) => {
        const next = new URLSearchParams(prev);
        next.delete(PARAM);
        return next;
      }),
    [setParams],
  );

  return { openId, open, close };
}
