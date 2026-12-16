import { act, fireEvent, render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import ZoomPanView, { clampView, IDENTITY, MAX_ZOOM, zoomAbout } from "./ZoomPanView";

const W = 400;
const H = 200;

function mount() {
  render(<ZoomPanView label="OBSBOT"><img alt="frame" /></ZoomPanView>);
  const frame = screen.getByTestId("zoom-pan-view");
  frame.getBoundingClientRect = () => ({ left: 0, top: 0, width: W, height: H, right: W, bottom: H, x: 0, y: 0, toJSON: () => ({}) });
  return frame;
}

const inner = (frame: HTMLElement) => frame.firstElementChild as HTMLElement;

test("zooming keeps the point under the cursor fixed and never pans past the edges", () => {
  const view = zoomAbout(IDENTITY, 2, 100, 50, W, H);
  expect(view.zoom).toBe(2);
  // The content point under the cursor before zooming is still under it.
  expect((100 - view.x) / view.zoom).toBeCloseTo(100);
  expect((50 - view.y) / view.zoom).toBeCloseTo(50);
  expect(clampView({ zoom: 2, x: 1000, y: -1000 }, W, H)).toEqual({ zoom: 2, x: 200, y: -100 });
  expect(clampView({ zoom: 0.5, x: 30, y: 30 }, W, H)).toEqual(IDENTITY);
  expect(zoomAbout({ zoom: MAX_ZOOM, x: 0, y: 0 }, 2, 0, 0, W, H).zoom).toBe(MAX_ZOOM);
});

test("wheel zooms in and out and stops the page from scrolling", () => {
  const frame = mount();
  const zoomIn = new WheelEvent("wheel", { deltaY: -100, clientX: 200, clientY: 100, bubbles: true, cancelable: true });
  act(() => { frame.dispatchEvent(zoomIn); });
  expect(zoomIn.defaultPrevented).toBe(true);
  expect(Number(frame.dataset.zoom)).toBeGreaterThan(1);
  expect(inner(frame).style.transform).toContain("scale(");
  for (let step = 0; step < 5; step += 1) {
    act(() => { frame.dispatchEvent(new WheelEvent("wheel", { deltaY: 100, clientX: 200, clientY: 100, bubbles: true, cancelable: true })); });
  }
  expect(frame.dataset.zoom).toBe("1.00");
  expect(inner(frame).style.transform).toBe("");
});

test("drag pans only while zoomed, and Reset, double-click and 0 restore the full frame", () => {
  const frame = mount();
  fireEvent.pointerDown(frame, { pointerId: 1, button: 0, clientX: 200, clientY: 100 });
  fireEvent.pointerMove(frame, { pointerId: 1, clientX: 260, clientY: 120 });
  fireEvent.pointerUp(frame, { pointerId: 1 });
  expect(inner(frame).style.transform).toBe("");

  fireEvent.keyDown(frame, { key: "+" });
  fireEvent.keyDown(frame, { key: "+" });
  fireEvent.keyDown(frame, { key: "+" });
  expect(frame.dataset.zoom).toBe("1.95");
  fireEvent.pointerDown(frame, { pointerId: 2, button: 0, clientX: 200, clientY: 100 });
  fireEvent.pointerMove(frame, { pointerId: 2, clientX: 230, clientY: 90 });
  fireEvent.pointerUp(frame, { pointerId: 2 });
  expect(inner(frame).style.transform).toBe("translate(30px, -10px) scale(1.953125)");

  fireEvent.click(screen.getByRole("button", { name: /Reset/ }));
  expect(frame.dataset.zoom).toBe("1.00");
  fireEvent.keyDown(frame, { key: "+" });
  fireEvent.doubleClick(frame);
  expect(frame.dataset.zoom).toBe("1.00");
  fireEvent.keyDown(frame, { key: "+" });
  fireEvent.keyDown(frame, { key: "0" });
  expect(frame.dataset.zoom).toBe("1.00");
});

test("zoom keys leave safety shortcuts and modified keys alone", () => {
  const frame = mount();
  const halt = new KeyboardEvent("keydown", { key: "h", bubbles: true, cancelable: true });
  act(() => { frame.dispatchEvent(halt); });
  expect(halt.defaultPrevented).toBe(false);
  const browserZoom = new KeyboardEvent("keydown", { key: "+", ctrlKey: true, bubbles: true, cancelable: true });
  act(() => { frame.dispatchEvent(browserZoom); });
  expect(browserZoom.defaultPrevented).toBe(false);
  expect(frame.dataset.zoom).toBe("1.00");
});
