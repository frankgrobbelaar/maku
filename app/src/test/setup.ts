import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";
import { forgetPlaces } from "@/lib/kept";

afterEach(() => {
  cleanup();
  // Each test starts as Maku does on a PC new to it: nothing kept of where the owner was.
  forgetPlaces();
  localStorage.clear();
});
