/** Our largest real request body is well under 1 KB. */
export const MAX_BODY_BYTES = 64 * 1024;

/**
 * Buffers a request body so it is safe to parse, or returns null if it is too large.
 *
 * Next.js route handlers and Better Auth set no limit of their own. Bytes are counted
 * as they arrive because chunked requests have no Content-Length.
 */
export async function limitBody(request: Request): Promise<Request | null> {
  if (Number(request.headers.get("content-length")) > MAX_BODY_BYTES) return null;
  if (!request.body) return request;

  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  for (let read = await reader.read(); !read.done; read = await reader.read()) {
    size += read.value.byteLength;
    if (size > MAX_BODY_BYTES) {
      await reader.cancel();
      return null;
    }
    chunks.push(read.value);
  }

  // Next.js passes a Proxy, which `new Request(request, ...)` rejects.
  return new Request(request.url, {
    method: request.method,
    headers: request.headers,
    body: Buffer.concat(chunks),
  });
}
