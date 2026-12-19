import { useCallback, useEffect, useState } from "react";
import { api, toFriendlyError } from "./api";
import type { FormSchema } from "./types";

export function useFetch<T>(url: string | null, params?: Record<string, unknown>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(!!url);
  const key = JSON.stringify([url, params]);
  const load = useCallback(() => {
    if (!url) return;
    setLoading(true); setError(null);
    api.get<T>(url, { params }).then((r) => setData(r.data)).catch((e) => setError(toFriendlyError(e).message)).finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  useEffect(load, [load]);
  return { data, error, loading, reload: load };
}

let schemaCache: FormSchema | null = null;
export function useFormSchema() {
  const [schema, setSchema] = useState<FormSchema | null>(schemaCache);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { if (schemaCache) return; api.get<FormSchema>("/model/schema").then((r) => { schemaCache = r.data; setSchema(r.data); }).catch((e) => setError(toFriendlyError(e).message)); }, []);
  return { schema, error };
}
