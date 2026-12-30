import { useNavigate } from "react-router";
import { Button } from "@/components/ui/button";

/** What a page is told as the owner comes back from changing one video's match
 * (`location.state.rematched`): the video's name, and the title it went to, null once it's set
 * aside as not a series or film. */
export interface Rematched {
  name: string;
  to: { id: number; name: string } | null;
}

/** Back on the page, the video moved (board 3.6): where it went, and the way there. */
export function RematchedNote({ rematched }: { rematched: Rematched }) {
  const navigate = useNavigate();
  const { name, to } = rematched;
  return (
    <section
      role="status"
      aria-label="Match changed"
      className="flex animate-fade-up flex-wrap items-center justify-between gap-3 rounded-20 border border-edge bg-glass px-5 py-4 shadow-panel"
    >
      <span className="min-w-0 flex-[1_1_320px] text-13">
        <span className="font-mono text-12 [overflow-wrap:anywhere]">{name}</span>{" "}
        {to ? `is now ${to.name}.` : "is set aside as not a series or film."}
      </span>
      <Button size="sm" onClick={() => void navigate(to ? `/titles/${to.id}` : "/match")}>
        {to ? "Open it" : "See it"}
      </Button>
    </section>
  );
}
