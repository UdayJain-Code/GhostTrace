import { useQueryClient } from "@tanstack/react-query";
import type { MouseEvent, ReactNode } from "react";
import { useNavigate } from "react-router";
import { api, type DocumentDetail } from "../api";

/** Opens a document once its data is here, so its page can grow from the thumbnail into the full view. */
export function DocLink({ id, children, ...rest }: { id: string; children: ReactNode; className?: string; "data-anchor"?: string }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const load = () => client.prefetchQuery({ queryKey: ["document", id], queryFn: () => api<DocumentDetail>(`/documents/${id}`) });
  const open = async (e: MouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    await load();
    navigate(`/documents/${id}`, { viewTransition: true });
  };
  return <a href={`/documents/${id}`} onClick={open} onPointerEnter={load} {...rest}>{children}</a>;
}
