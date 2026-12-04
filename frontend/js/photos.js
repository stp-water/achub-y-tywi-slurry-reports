// Shrinks a photo on the phone before upload (weak signal). Drawing the photo
// onto a canvas also drops its metadata (including GPS): team decision T8.
// If the browser cannot read the format (e.g. HEIC on some phones), the original
// file is sent and the server converts it.

async function decode(file) {
  if ("createImageBitmap" in window) {
    try { return await createImageBitmap(file); } catch { /* fall back below */ }
  }
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return img;
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function shrinkPhoto(file, maxEdge = 1600, quality = 0.8) {
  let source;
  try { source = await decode(file); } catch { return file; }
  const w = source.width, h = source.height;
  const scale = Math.min(1, maxEdge / Math.max(w, h));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(w * scale);
  canvas.height = Math.round(h * scale);
  canvas.getContext("2d").drawImage(source, 0, 0, canvas.width, canvas.height);
  if (source.close) source.close();
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
  return blob || file;
}
