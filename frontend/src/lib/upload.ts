/** Uploading a letter. This uses XMLHttpRequest instead of fetch because fetch cannot report upload progress, and a
 *  progress bar is what makes a multi-photo upload on mobile data bearable. */

export class UploadError extends Error {
  constructor(
    public status: number,
    message: string,
    public duplicateOf?: string, // set when the server says these exact pages were already uploaded
  ) {
    super(message);
  }
}

export function uploadLetter(
  pages: Blob[],
  synthetic: boolean,
  onProgress: (fraction: number) => void,
  allowDuplicate = false,
): Promise<{ id: string }> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    pages.forEach((blob, index) => form.append("files", blob, `page-${index + 1}.jpg`)); // order = page order
    form.append("synthetic", String(synthetic));
    if (allowDuplicate) form.append("allow_duplicate", "true");

    const request = new XMLHttpRequest();
    request.open("POST", "/documents");
    request.withCredentials = true;
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    request.onerror = () => reject(new UploadError(0, "network"));
    request.onload = () => {
      let body: { id?: string; detail?: unknown } = {};
      type Duplicate = { code?: string; document_id?: string };
      try {
        body = JSON.parse(request.responseText);
      } catch {
        /* not JSON: fall through to the status handling */
      }
      if (request.status === 201 && body.id) resolve({ id: body.id });
      else if (request.status === 409 && typeof body.detail === "object" && body.detail !== null) {
        const detail = body.detail as Duplicate;
        reject(new UploadError(409, "", detail.code === "duplicate" ? detail.document_id : undefined));
      } else reject(new UploadError(request.status, typeof body.detail === "string" ? body.detail : ""));
    };
    request.send(form);
  });
}

/** What to tell the person. */
export function uploadErrorMessage(error: unknown): string {
  if (!(error instanceof UploadError)) return error instanceof Error ? error.message : "Something went wrong.";
  switch (error.status) {
    case 0:
      return "Could not reach the server. Check your connection and try again.";
    case 401:
      return "Your session has ended. Sign in again, then send the letter.";
    case 403:
      return "The server refused this request.";
    case 409:
      return "You already uploaded these exact pages.";
    case 413:
      return error.message || "That upload is too large. Try fewer pages.";
    case 415:
      return error.message || "One of the files is not a photo the server can read.";
    case 422:
      return error.message || "The server could not accept those pages.";
    default:
      return "The server had a problem. Please try again in a moment.";
  }
}
