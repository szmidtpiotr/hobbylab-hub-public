/* A small preview of a photo the person just took, made without decoding the
 * 12-megapixel original on the main thread.
 *
 * `createImageBitmap(file, {resizeWidth})` decodes and scales off the main
 * thread (and in a JPEG decoder's reduced-size mode where the browser has
 * one); the result is drawn on a small canvas and kept as a tiny JPEG blob.
 * A browser without it, or a file it cannot read (HEIC), gets no preview:
 * the caller shows the file name instead. The original file is never touched.
 */

const EDGE = 112; // a thumbnail in the queue is 56-64 px; twice that for sharp screens

/** Resolves to an object URL of the small preview, or '' when none can be made.
 * The caller revokes the URL (`URL.revokeObjectURL`) when the row goes away. */
export async function smallPreview(file, edge = EDGE) {
  try {
    if (typeof createImageBitmap !== 'function') return '';
    const bitmap = await createImageBitmap(file, {resizeWidth: edge, resizeQuality: 'low'});
    const long = Math.max(bitmap.width, bitmap.height);
    // resizeWidth fixes the width only: a portrait photo is then taller than `edge`.
    const k = long > edge ? edge / long : 1;
    const w = Math.max(1, Math.round(bitmap.width * k));
    const h = Math.max(1, Math.round(bitmap.height * k));
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    canvas.getContext('2d').drawImage(bitmap, 0, 0, w, h);
    bitmap.close?.();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.7));
    return blob ? URL.createObjectURL(blob) : '';
  } catch {
    return '';
  }
}
