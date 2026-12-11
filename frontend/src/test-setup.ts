import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Waits are for UI that updates asynchronously; the Raspberry Pi and CI runners can be slow, so be patient before failing.
configure({ asyncUtilTimeout: 4000 });

// jsdom has no object URLs; the add-letter screen makes one per photo for its preview.
URL.createObjectURL = vi.fn(() => "blob:preview");
URL.revokeObjectURL = vi.fn();

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
