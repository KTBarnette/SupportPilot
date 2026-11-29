import { Icon } from "./icons";

export type Citation = { kind: "policy" | "agreement"; id: string; title: string; revision: string; section: string };

export function Sources({ citations, label = "Sources" }: { citations: Citation[]; label?: string }) {
  if (!citations.length) return null;
  return (
    <ul className="citations" aria-label={label}>
      {citations.map((citation, index) => (
        <li key={`${citation.id}-${index}`}>
          <Icon name={citation.kind === "agreement" ? "shield" : "file"} size={15} />
          <span><strong>{citation.title}</strong><small>{" · "}{citation.revision} · {citation.section}</small></span>
        </li>
      ))}
    </ul>
  );
}
