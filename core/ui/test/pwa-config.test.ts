import { describe, expect, it } from "vitest";

import { withSanePwa } from "../src/pwa/config.js";
import { saneManifest } from "../src/pwa/manifest.js";

describe("withSanePwa", () => {
  it("is off by default and returns the config untouched", () => {
    const config = { output: "standalone" as const };
    expect(withSanePwa()(config)).toBe(config);
    expect(withSanePwa({ enabled: false })(config)).toBe(config);
  });

  it("when enabled, hooks the service worker build into webpack", () => {
    const config = { output: "standalone" as const };
    const wrapped = withSanePwa({ enabled: true })(config);
    expect(wrapped).not.toBe(config);
    expect(wrapped.output).toBe("standalone");
    expect(typeof wrapped.webpack).toBe("function");
  });
});

describe("saneManifest", () => {
  it("fills Sane's defaults", () => {
    const m = saneManifest({ name: "Bugout" });
    expect(m).toMatchObject({
      name: "Bugout",
      short_name: "Bugout",
      start_url: "/",
      scope: "/",
      display: "standalone",
    });
    expect(m.icons?.length).toBeGreaterThan(0);
  });

  it("takes the app's own values", () => {
    const m = saneManifest({
      name: "Bugout wildfire map",
      shortName: "Bugout",
      themeColor: "#0a0a0a",
      icons: [{ src: "/icon-512.png", sizes: "512x512", type: "image/png" }],
    });
    expect(m.short_name).toBe("Bugout");
    expect(m.theme_color).toBe("#0a0a0a");
    expect(m.icons).toEqual([{ src: "/icon-512.png", sizes: "512x512", type: "image/png" }]);
  });
});
