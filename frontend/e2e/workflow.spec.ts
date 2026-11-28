import { expect, test } from "@playwright/test";
import fs from "node:fs";

test("full campus bus workflow: register bus -> configure camera -> process sample video -> detect crossing -> view event -> export CSV", async ({
  page,
}) => {
  await page.goto("/");

  // 1. Login as Campus Administrator
  await expect(page.getByText("Bus Gate Monitoring")).toBeVisible();
  await page.locator("#username").fill("admin");
  await page.locator("#password").fill("Admin@12345");
  await page.getByRole("button", { name: /sign in to dashboard/i }).click();

  await expect(page.getByText("Campus Gate Overview")).toBeVisible();

  // 2. Register BUS-001 and BUS-002 in Bus Registry
  await page.getByRole("link", { name: "Bus Registry" }).click();
  await expect(page.getByRole("heading", { name: "Bus Registry" })).toBeVisible();

  await page.getByRole("button", { name: /register new bus/i }).click();
  await page.locator("#bus-code").fill("BUS-001");
  await page.locator("#reg-number").fill("MP04 AB 1234");
  await page.locator("#route-name").fill("Route 1 — MP Nagar");
  await page.getByRole("button", { name: /^register bus$/i }).click();
  await expect(page.getByText("BUS-001")).toBeVisible();

  await page.getByRole("button", { name: /register new bus/i }).click();
  await page.locator("#bus-code").fill("BUS-002");
  await page.locator("#reg-number").fill("MP04 CB 2468");
  await page.locator("#route-name").fill("Route 2 — Kolar Road");
  await page.getByRole("button", { name: /^register bus$/i }).click();
  await expect(page.getByText("BUS-002")).toBeVisible();

  // 3. Configure Camera & Save Virtual Line Calibration
  await page.getByRole("link", { name: "Cameras" }).click();
  await expect(page.getByRole("heading", { name: /cameras & virtual gate calibration/i })).toBeVisible();

  await page.getByRole("button", { name: /add camera/i }).click();
  await page.getByPlaceholder("CAM-GATE-03").fill("CAM-E2E-01");
  await page.getByPlaceholder("South Hostel Gate").fill("Main Gate E2E");
  await page.getByPlaceholder("South Gate Entry").fill("North Gate Barrier");
  await page.getByRole("button", { name: /create camera/i }).click();
  await expect(page.getByText("CAM-E2E-01")).toBeVisible();

  await page.getByRole("button", { name: /save calibration/i }).click();
  await expect(page.getByText(/saved virtual gate line calibration/i)).toBeVisible();

  // 4. Process Sample Video in Live Monitor
  await page.getByRole("link", { name: "Live Monitor" }).click();
  await expect(page.getByRole("heading", { name: "Live Gate Monitor" })).toBeVisible();

  await page.getByRole("button", { name: /generate synthetic gate demo mp4/i }).click();
  await expect(page.getByText(/generated deterministic synthetic gate mp4 clip/i)).toBeVisible();

  await page.getByRole("button", { name: /start detection/i }).click();

  // Wait for background CV job to complete and report detected crossings
  await expect(page.getByText("COMPLETED").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/MP04 AB 1234/).first()).toBeVisible();
  await expect(page.getByText(/MP04 CB 2468/).first()).toBeVisible();

  // 5. View Events, Inspect Audit Modal & Export Filtered CSV
  await page.getByRole("link", { name: "Event Logs" }).click();
  await expect(page.getByRole("heading", { name: "Movement Event Logs" })).toBeVisible();

  await expect(page.getByRole("cell", { name: /BUS-001/ })).toBeVisible();
  await expect(page.getByRole("cell", { name: /BUS-002/ })).toBeVisible();
  await expect(page.getByRole("cell", { name: /Unknown \/ Review/ })).toBeVisible();

  // Inspect first event modal
  await page.getByRole("button", { name: /^review$/i }).first().click();
  await expect(page.getByText("Original OCR (Immutable)")).toBeVisible();
  await page.getByRole("button", { name: /close modal/i }).click();

  // Export CSV and verify real downloaded content
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: /export filtered csv/i }).click();
  const download = await downloadPromise;
  const csvPath = await download.path();
  expect(csvPath).not.toBeNull();
  const csvText = fs.readFileSync(csvPath!, "utf-8");
  expect(csvText).toContain("BUS-001");
  expect(csvText).toContain("BUS-002");
  expect(csvText).toContain("ENTRY");
  expect(csvText).toContain("EXIT");

  // 6. Verify Overview KPIs reflect processed events
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page.getByRole("heading", { name: "Campus Gate Overview" })).toBeVisible();
  await expect(page.getByText("Today's Entries")).toBeVisible();
});
