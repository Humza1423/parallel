import { useEffect, useState } from "react";
import { active, api, runUrl, type Run } from "./model";

export function useRun(id: string, finished: () => void) {
  const [state, setState] = useState<{
    id: string;
    data?: Run;
    notice?: string;
  }>({ id: "" });
  useEffect(() => {
    if (!id) {
      setState({ id: "" });
      return;
    }
    let stopped = false,
      source: EventSource | undefined,
      retry: ReturnType<typeof setTimeout> | undefined;
    const controller = new AbortController();
    const deliver = (data: Run) => {
      if (stopped || data.id !== id) return false;
      setState({ id, data });
      if (!active(data.status)) {
        stopped = true;
        source?.close();
        finished();
        return false;
      }
      return true;
    };
    function reconnect() {
      source?.close();
      if (stopped || retry) return;
      setState((prev) => ({
        ...(prev.id === id ? prev : {}),
        id,
        notice: "Reconnecting…",
      }));
      retry = setTimeout(() => {
        retry = undefined;
        read();
      }, 1800);
    }
    async function read() {
      try {
        const initial = await api<Run>(
          runUrl(id),
          "GET",
          undefined,
          controller.signal,
        );
        if (!deliver(initial)) return;
        source = new EventSource(runUrl(id) + "/events");
        source.onmessage = (e) => {
          try {
            deliver(JSON.parse(e.data));
          } catch {
            reconnect();
          }
        };
        source.onerror = reconnect;
      } catch (err) {
        if (stopped) return;
        if (err instanceof TypeError) {
          reconnect();
          return;
        }
        setState({
          id,
          notice: err instanceof Error ? err.message : "Run unavailable.",
        });
      }
    }
    read();
    return () => {
      stopped = true;
      source?.close();
      controller.abort();
      clearTimeout(retry);
    };
  }, [id, finished]);
  return state.id === id ? state : { id };
}
