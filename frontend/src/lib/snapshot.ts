/** 1-click Town Snapshot: the live map canvas as a downloadable PNG. */
export async function exportTownSnapshot(filename = "echoverse-snapshot.png"): Promise<void> {
  const src = document.querySelector<HTMLCanvasElement>("canvas[data-town-canvas]");
  if (!src || !src.width || !src.height) throw new Error("The town map isn't on screen yet.");
  // Flatten onto the theme background so transparent corners don't export as a checkerboard.
  const out = document.createElement("canvas");
  out.width = src.width;
  out.height = src.height;
  const g = out.getContext("2d");
  if (!g) throw new Error("Canvas export isn't supported in this browser.");
  g.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim() || "#070709";
  g.fillRect(0, 0, out.width, out.height);
  g.drawImage(src, 0, 0);
  const blob = await new Promise<Blob | null>((resolve) => out.toBlob(resolve, "image/png"));
  if (!blob) throw new Error("Couldn't encode the snapshot.");
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
