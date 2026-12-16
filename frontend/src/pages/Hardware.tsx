import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import Button from "../components/Button";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { PageHeader } from "../components/Workstation";
import {
  CONFIGURATIONS, GROUPS, HARDWARE_LIBRARY, NORMA_MANUAL, NORMA_STEPS,
  type Configuration, type HardwarePart,
} from "./hardware-guide";

const HardwareScene = lazy(() => import("../components/HardwareScene"));
const PRINTS = [
  ["Norma · seven-part plate", "N0_single_plate_READY.3mf"],
  ["Norma · replacement jaw", "N4_single_replacement_jaw.3mf"],
  ["D405 S1 · cradle and cap · X2D PETG", "D405_S1_X2D_PETG.3mf"],
  ["D405 S1 · fit-test plate", "D405_S1_Fit_Test.3mf"],
  ["D405 S2 · snug cradle and cap · X2D PETG", "D405_S2_Snug_Cradle_and_Cap_X2D_PETG.3mf"],
  ["D405 S2 · tighter cap only · X2D PETG", "D405_S2_Cap_Only_X2D_PETG.3mf"],
];
const FIT_PARTS = ["D405FitCradle", "D405Part1", "D405Part2", "D405Part3", "D405Part4", "D405USB"];
const WRIST_FOCUS = ["D405Part0", "D405Screw1", "D405Screw2"];
const S2_WRIST_FOCUS = ["D405S2Cradle", "D405Screw1", "D405Screw2"];

function inConfiguration(part: HardwarePart, configuration: Configuration, showScrews: boolean) {
  if (configuration === "d405-fit") return FIT_PARTS.includes(part.id);
  const mounted = configuration === "d405" || configuration === "d405-s2";
  if (part.group === "NormaTool") return configuration === "norma";
  if (part.group === "D405Fit") return false;
  if (part.group === "D405Connection") return mounted && !showScrews;
  if (part.group === "D405Fasteners") return mounted && showScrews;
  if (part.group === "D405S2") return configuration === "d405-s2" && (!showScrews || part.id === "D405S2Cradle");
  if (part.group === "D405Mount") {
    if (configuration === "d405") return !showScrews || part.id === "D405Part0";
    return configuration === "d405-s2" && !showScrews && part.id !== "D405Part0" && part.id !== "D405Part1";
  }
  if (part.group === "gripper" || part.group === "moving_jaw_so101_v1") return configuration !== "norma";
  return true;
}

export default function Hardware() {
  const [params] = useSearchParams();
  const initialView = params.get("model");
  const [library, setLibrary] = useState<HardwarePart[] | null>(null);
  const [failed, setFailed] = useState(false);
  const initialScrews = initialView === "d405-screws" || initialView === "d405-s2-screws";
  const [configuration, setConfiguration] = useState<Configuration>(initialView === "d405-s2" || initialView === "d405-s2-screws" ? "d405-s2" :
    initialView === "d405-screws" ? "d405" : initialView === "d405-fit" ? "d405-fit" : "stock");
  const [showScrews, setShowScrews] = useState(initialScrews);
  const [stepIndex, setStepIndex] = useState<number | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [focus, setFocus] = useState<string[]>(initialView === "d405-s2-screws" ? S2_WRIST_FOCUS : initialScrews ? WRIST_FOCUS : []);
  const [isolated, setIsolated] = useState(false);
  const [pan, setPan] = useState(false);
  const step = stepIndex === null ? null : NORMA_STEPS[stepIndex];
  const parts = useMemo(() => (library ?? []).filter((part) =>
    inConfiguration(part, configuration, showScrews) &&
    (part.group !== "NormaTool" || !step?.visibleNorma || step.visibleNorma.includes(part.id)),
  ), [library, configuration, showScrews, step]);
  const highlighted = selected ? [selected] : step?.parts ?? (showScrews ? ["D405Screw1", "D405Screw2"] : []);

  useEffect(() => {
    const request = new AbortController();
    void fetch(`${HARDWARE_LIBRARY}/parts.json`, { signal: request.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Could not open the parts index");
        return response.json() as Promise<HardwarePart[]>;
      })
      .then(setLibrary)
      .catch(() => { if (!request.signal.aborted) setFailed(true); });
    return () => request.abort();
  }, []);

  function show(configuration: Configuration, stepIndex: number | null, focus: string[]) {
    setConfiguration(configuration);
    setShowScrews(false);
    setStepIndex(stepIndex);
    setSelected(null);
    setIsolated(false);
    setFocus(focus);
  }

  function showWristScrews() {
    if (configuration === "d405-s2") show("d405-s2", null, S2_WRIST_FOCUS);
    else show("d405", null, WRIST_FOCUS);
    setShowScrews(true);
  }

  function showStep(index: number) {
    const next = NORMA_STEPS[index];
    show(next.configuration, index, next.parts);
  }

  function selectPart(id: string) {
    setSelected(id);
    if (isolated) setFocus([id]);
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Hardware 3D" description="Inspect the follower, walk through the Norma gripper swap, and open the matching print files." />
      <div className="flex flex-wrap gap-2" role="group" aria-label="Assembly configuration">
        {(Object.keys(CONFIGURATIONS) as Configuration[]).map((id) => (
          <Button key={id} variant="secondary" aria-pressed={configuration === id} onClick={() => show(id, null, [])}
            className={configuration === id ? "border-cyan-400 text-cyan-200" : ""}>{CONFIGURATIONS[id]}</Button>
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(18rem,25rem)]">
        <section aria-label="Follower model" className="overflow-hidden rounded-xl border border-slate-700 bg-slate-900">
          <div className="flex flex-wrap items-center gap-2 border-b border-slate-700 p-3">
            <Button size="sm" variant="secondary" onClick={() => { setIsolated(false); setFocus([]); }}>
              {configuration === "d405-fit" ? "Fit camera" : "Fit arm"}
            </Button>
            <Button size="sm" variant="secondary" disabled={!highlighted.length} onClick={() => setFocus([...highlighted])}>Focus selection</Button>
            <Button size="sm" variant="secondary" aria-pressed={isolated} disabled={!highlighted.length}
              onClick={() => { setIsolated(!isolated); setFocus(isolated ? [] : [...highlighted]); }}>
              {isolated ? "Show all parts" : "Isolate selection"}
            </Button>
            <span className="text-xs text-slate-400">Static CAD · nominal fit</span>
          </div>
          <div className="grid min-h-0 sm:grid-cols-[12rem_minmax(0,1fr)]">
            <section aria-label="Parts outline" className="max-h-44 overflow-auto border-b border-slate-700 p-3 sm:max-h-[30rem] sm:border-r sm:border-b-0">
              <h2 className="mb-2 text-sm font-semibold">Parts</h2>
              {Object.entries(GROUPS).map(([group, label]) => {
                const groupParts = parts.filter((part) => part.group === group);
                if (!groupParts.length) return null;
                return <details key={group} className="mb-2 text-sm" open={groupParts.some((part) => highlighted.includes(part.id)) || undefined}>
                  <summary className="cursor-pointer text-slate-300">{label}</summary>
                  {groupParts.map((part) => (
                    <button key={part.id} type="button" aria-pressed={highlighted.includes(part.id)}
                      className="block w-full wrap-anywhere rounded px-2 py-1 text-left text-xs text-slate-300 hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-cyan-400 aria-pressed:bg-cyan-400/15 aria-pressed:text-cyan-100"
                      onClick={() => selectPart(part.id)}>{part.label}</button>
                  ))}
                </details>;
              })}
            </section>
            <div className="h-80 min-w-0 focus-visible:outline-2 focus-visible:outline-cyan-400 sm:h-[30rem]" role="region" tabIndex={0}
              aria-label="3D viewport. Focus here for Space and drag to pan."
              onPointerDown={(event) => event.currentTarget.focus()}
              onKeyDown={(event) => { if (event.code === "Space") { event.preventDefault(); setPan(true); } }}
              onKeyUp={(event) => { if (event.code === "Space") setPan(false); }}
              onBlur={() => setPan(false)}>
              {failed ? <p role="alert" className="p-5 text-slate-300">The hardware library could not be loaded.</p> : (
                <ErrorBoundary resetKey={configuration}>
                  <Suspense fallback={<p role="status" className="p-5 text-slate-300">Loading 3D viewer…</p>}>
                    {library ? <HardwareScene parts={parts} highlighted={highlighted} focus={focus} pan={pan}
                      hidden={isolated ? parts.filter((part) => !highlighted.includes(part.id)).map((part) => part.id) : []}
                      view={showScrews ? "d405-screws" : configuration === "d405-fit" ? "d405-fit" : undefined}
                      onSelect={selectPart} /> : <p role="status" className="p-5 text-slate-300">Loading parts…</p>}
                  </Suspense>
                </ErrorBoundary>
              )}
            </div>
          </div>
          <p className="border-t border-slate-700 px-3 py-2 text-xs text-slate-300">Drag to orbit · Scroll to zoom · Space + drag or right drag to pan · Click a part to select</p>
        </section>
        {configuration === "d405-fit" || configuration === "d405" || configuration === "d405-s2" ? (
          <section aria-labelledby="d405-instructions" className="space-y-3 rounded-xl border border-slate-700 bg-slate-900 p-4">
            <h2 id="d405-instructions" className="text-lg font-semibold">{configuration === "d405-fit" ? "Bench-fit the D405" : "Mount the D405 on the stock wrist"}</h2>
            {configuration === "d405-fit" ? <>
              <p className="text-sm text-slate-300">Teal is the printed cradle. Orange is the rear cap. The gold cable shows the side exit and an example bend.</p>
              <ol className="list-decimal space-y-3 pl-5 text-sm leading-relaxed text-slate-200">
                <li><strong>Seat the camera.</strong> Put the cradle flat on the bench. Lower the D405 in from above, tripod-hole face down and lenses above the low front lip. It should sit flat without force or rocking.</li>
                <li><strong>Snap on the cap.</strong> Put the cap’s rear lip over the back of the camera. Press both sides down gently until both hooks catch. Support the camera and give it a light lift to check retention. Flex the tabs outward to release.</li>
                <li><strong>Check your USB plug.</strong> With both hooks latched, plug the actual cable into the side of the D405. The plug should seat fully, and the cable should leave in a gentle bend without rubbing or pushing on either tab.</li>
              </ol>
              <p className="text-sm text-slate-300">This plate checks camera fit, latch retention, and plug clearance. The wrist screws, lens aim, and clearance during motion are checks for the full mount.</p>
              <Button variant="secondary" onClick={showWristScrews}>Show wrist screw installation</Button>
            </> : <>
              <p className="text-sm text-slate-300">Support the arm with motor power disconnected. Keep the camera and cap off while fitting the cradle.</p>
              {configuration === "d405-s2" && <p className="text-sm text-slate-300">S2 tightens the camera seat and brings both cap hooks inward 0.5 mm per arm. The original M3 screws go through 3.3 mm holes with 6.2 mm head and driver access above them.</p>}
              <ol className="list-decimal space-y-3 pl-5 text-sm leading-relaxed text-slate-200">
                <li><strong>Seat the full cradle.</strong> Line up the two printed locating pins with their holes and check that the plate sits flush against the stock gripper’s wrist face.</li>
                <li><strong>Install the original screws.</strong> The two gold screws float above their mounting holes to show the insertion direction. Start both by hand through the driver openings into the original wrist holes. Tighten gently after the plate seats flush.</li>
                <li><strong>Seat and connect the D405.</strong> Fit the cap and route the cable back along the forearm with slack at the wrist. With the arm supported and unpowered, check jaw, cable, and wrist clearance before verifying the live frame at pickup height.</li>
              </ol>
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" onClick={showWristScrews}>Show wrist screws</Button>
                <Button variant="secondary" onClick={() => show(configuration, null, ["D405Part2", "D405USB"])}>Show camera and cable</Button>
                <Button variant="secondary" onClick={() => show("d405-fit", null, [])}>Back to fit test</Button>
              </div>
            </>}
          </section>
        ) : <section aria-label="Norma assembly walkthrough" className="space-y-3 rounded-xl border border-slate-700 bg-slate-900 p-4">
          <h2 className="text-lg font-semibold">Norma assembly walkthrough</h2>
          {step && stepIndex !== null ? <>
            <label className="block text-xs text-slate-300" htmlFor="norma-step">Step {stepIndex + 1} of {NORMA_STEPS.length}</label>
            <select id="norma-step" value={stepIndex} onChange={(event) => showStep(Number(event.target.value))}
              className="w-full rounded border border-slate-600 bg-slate-950 px-2 py-2 text-sm text-slate-100">
              {NORMA_STEPS.map((item, index) => <option key={item.title} value={index}>{item.title}</option>)}
            </select>
            <div className="space-y-2 text-sm leading-relaxed text-slate-200" aria-live="polite">
              <p>{step.action}</p>
              <p className="rounded-lg border border-teal-400/30 bg-teal-950/40 p-2"><strong className="text-teal-200">Check</strong> {step.check}</p>
            </div>
            {step.diagram && <a href={`${HARDWARE_LIBRARY}/guides/${step.diagram[0]}`} target="_blank" rel="noreferrer" aria-label="Open full-size assembly diagram">
              <img src={`${HARDWARE_LIBRARY}/guides/${step.diagram[0]}`} alt={step.diagram[1]} className="mt-2 max-h-56 w-full rounded-lg bg-white object-contain" />
            </a>}
            <div className="flex justify-between gap-2">
              <Button variant="secondary" disabled={stepIndex === 0} onClick={() => showStep(stepIndex - 1)}>Back</Button>
              <Button disabled={stepIndex === NORMA_STEPS.length - 1} onClick={() => showStep(stepIndex + 1)}>Next</Button>
            </div>
          </> : <>
            <p className="text-sm text-slate-300">Follow the stock gripper removal, Norma assembly, and final unpowered fit checks. Each step highlights the relevant parts on the arm.</p>
            <Button onClick={() => showStep(0)}>Start walkthrough</Button>
          </>}
          <a className="inline-block text-sm text-cyan-300 underline" href={NORMA_MANUAL} target="_blank" rel="noreferrer">Norma assembly manual</a>
        </section>}
      </div>
      <section aria-label="Print library" className="rounded-xl border border-slate-700 bg-slate-900 p-4">
        <h2 className="text-lg font-semibold">Print library</h2>
        <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-2">
          {PRINTS.map(([label, filename]) => (
            <li key={filename}><a download href={`${HARDWARE_LIBRARY}/prints/${filename}`} className="text-sm text-cyan-300 underline">{label}</a></li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-slate-400">The D405 S1 and S2 cradles are for the stock wrist. Physical fit and framing require a bench check.</p>
      </section>
    </div>
  );
}
