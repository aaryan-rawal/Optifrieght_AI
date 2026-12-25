export async function readJpegDataUrl(file: File): Promise<string> {
  if (file.type !== "image/jpeg" || file.size > 512 * 1024) {
    throw new Error("Choose a JPEG image no larger than 512 KB.");
  }
  const signature = new Uint8Array(await file.slice(0, 3).arrayBuffer());
  if (signature.length !== 3 || signature[0] !== 0xff || signature[1] !== 0xd8 || signature[2] !== 0xff) {
    throw new Error("The selected file is not a valid JPEG image.");
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string" && reader.result.startsWith("data:image/jpeg;base64,")) {
        resolve(reader.result);
      } else {
        reject(new Error("The JPEG image could not be read."));
      }
    };
    reader.onerror = () => reject(new Error("The JPEG image could not be read."));
    reader.readAsDataURL(file);
  });
}
