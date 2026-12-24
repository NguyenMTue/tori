import { expect, test, type Locator } from "@playwright/test";

/** The model is on the screen: the graphics library drew its triangles, and the page looks different without its canvas. */
export async function expectDrawn(model: Locator) {
  await expect.poll(async () => Number(await model.getAttribute("data-triangles"))).toBeGreaterThan(1000);
  const page = model.page();
  const shown = await page.screenshot({ animations: "disabled" });
  await test.info().attach("model", { body: shown, contentType: "image/png" });
  const hidden = await page.screenshot({ animations: "disabled", style: ".model-canvas canvas { visibility: hidden }" });
  const changed = await page.evaluate(async (images) => {
    const [a, b] = await Promise.all(images.map(async (image) => {
      const bitmap = await createImageBitmap(new Blob([Uint8Array.from(atob(image), (letter) => letter.charCodeAt(0))]));
      const context = new OffscreenCanvas(bitmap.width, bitmap.height).getContext("2d")!;
      context.drawImage(bitmap, 0, 0);
      return context.getImageData(0, 0, bitmap.width, bitmap.height).data;
    }));
    let count = 0;
    for (let i = 0; i < a.length; i += 4) if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 60) count++;
    return count / (a.length / 4);
  }, [shown, hidden].map((image) => image.toString("base64")));
  expect(changed, "part of the screen the model covers").toBeGreaterThan(.01);
}
