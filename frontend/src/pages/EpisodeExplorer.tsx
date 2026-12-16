import { useSearchParams } from "react-router-dom";
import { Activity } from "lucide-react";
import { LiveInspection, RecordedInspection } from "../components/InspectionWorkspace";
import { PageHeader } from "../components/Workstation";
import { Tabs } from "../components/ui/Tabs";

export default function EpisodeExplorer() {
  const [params, setParams] = useSearchParams();
  const episode = params.get("episode") ?? "";
  function update(key: "episode" | "view", value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { preventScrollReset: true });
  }
  return (
    <div className="space-y-5">
      <PageHeader icon={Activity} title="SoBrain"
        description="Scrub recorded camera feeds, follower motion and MCAP messages on one timeline, or inspect the workstation’s live telemetry." />
      <Tabs label="Explorer source"
        selected={params.get("view") === "live" ? "live" : "recordings"}
        onSelect={(value) => update("view", value === "live" ? value : "")}
        tabs={[
          { id: "recordings", label: "Episode playback", panel: <RecordedInspection episodeId={episode} onEpisodeChange={(id) => update("episode", id)} /> },
          { id: "live", label: "Live streams", panel: <LiveInspection showStreams /> },
        ]} />
    </div>
  );
}
