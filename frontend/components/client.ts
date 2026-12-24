export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export async function api<T = void>(path: string, method = "GET", body?: object): Promise<T> {
  const response = await fetch("/api/" + path, {
    method,
    headers: body ? {"Content-Type":"application/json"} : {},
    body: body ? JSON.stringify(body) : undefined,
  })
  if (response.status === 204) return undefined as T
  const value = await response.json().catch(() => ({}))
  if (!response.ok) {
    const message = typeof value.detail === "string" ? value.detail : "Check the fields and try again."
    throw new ApiError(response.status, message)
  }
  return value as T
}

export function safeLink(raw: string | null | undefined) {
  if (!raw) return undefined
  try {
    const url = new URL(raw)
    return ["https:", "http:"].includes(url.protocol) ? url.href : undefined
  } catch { return undefined }
}

export function download(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], {type}))
  const link = document.createElement("a")
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function encodeAttachment(file: File, limit = 5 * 1024 * 1024) {
  if (!file.size || file.size > limit) throw new Error("Choose a non-empty file up to 5 MB.")
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(",")[1])
    reader.onerror = () => reject(new Error("The file could not be read."))
    reader.readAsDataURL(file)
  })
}

export function fields(data: FormData, name: string) { return String(data.get(name) ?? "") }
