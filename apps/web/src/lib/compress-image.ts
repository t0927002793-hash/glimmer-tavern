const MAX_SIDE = 1080;
const TARGET_BYTES = 200 * 1024;

function loadImage(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const image = new window.Image();
    image.onload = () => {
      URL.revokeObjectURL(url);
      resolve(image);
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("decode failed"));
    };
    image.src = url;
  });
}

function toJpeg(canvas: HTMLCanvasElement, quality: number): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
}

function draw(image: HTMLImageElement, maxSide: number): HTMLCanvasElement | null {
  const scale = Math.min(1, maxSide / Math.max(image.naturalWidth, image.naturalHeight));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas;
}

/** 上傳前把截圖長邊壓到 1080px、JPEG 0.75（仍超過 200KB 再降一次），失敗時原檔送出不卡住。 */
export async function compressImage(file: File): Promise<File> {
  try {
    if (typeof document === "undefined") return file;
    const image = await loadImage(file);
    if (!image.naturalWidth || !image.naturalHeight) return file;
    let canvas = draw(image, MAX_SIDE);
    if (!canvas) return file;
    let blob = await toJpeg(canvas, 0.75);
    if (blob && blob.size > TARGET_BYTES) {
      blob = (await toJpeg(canvas, 0.62)) ?? blob;
    }
    if (blob && blob.size > TARGET_BYTES) {
      canvas = draw(image, 900) ?? canvas;
      blob = (await toJpeg(canvas, 0.62)) ?? blob;
    }
    if (!blob || (blob.size >= file.size && file.type === "image/jpeg")) return file;
    const name = file.name.replace(/\.[^.]+$/, "") + ".jpg";
    return new File([blob], name, { type: "image/jpeg", lastModified: Date.now() });
  } catch {
    return file;
  }
}
