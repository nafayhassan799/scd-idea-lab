export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function responseFor(path, { token, method = 'GET', body, signal, lastEventId } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (lastEventId) headers['Last-Event-ID'] = String(lastEventId);
  const response = await fetch(`/api${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal,
  });
  if (response.ok) return response;
  const data = await response.json().catch(() => null);
  const detail = data?.detail;
  const message = typeof detail === 'string' ? detail : detail?.[0]?.msg;
  throw new ApiError(message || 'The request could not be completed. Try again.', response.status);
}

export async function request(path, options) {
  const response = await responseFor(path, options);
  return response.status === 204 ? null : response.json();
}

export async function readProgress(runId, token, signal, onEvent, lastEventId = 0) {
  const response = await responseFor(`/runs/${runId}/events`, { token, signal, lastEventId });
  if (!response.body || !response.headers.get('content-type')?.startsWith('text/event-stream')) {
    throw new Error('The progress stream is unavailable.');
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      let boundary = buffer.indexOf('\n\n');
      while (boundary >= 0) {
        const event = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const data = event.split('\n').find((line) => line.startsWith('data: '));
        if (data) onEvent(JSON.parse(data.slice(6)));
        boundary = buffer.indexOf('\n\n');
      }
    }
  } finally {
    reader.releaseLock();
  }
}
