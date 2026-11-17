export type UserInfo = {
  user_id: string
  full_name: string
  email: string
  company: string
  role: string
}

export type AuthState = {
  user: UserInfo
  csrf_token: string
}

export type BrandInfo = {
  brand_id: string
  brand_name: string
  supplier: string
}

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function hasStrings(value: unknown, fields: string[]): value is Record<string, string> {
  return isRecord(value) && fields.every((field) => typeof value[field] === 'string')
}

function parseAuth(value: unknown): AuthState {
  if (
    !isRecord(value) ||
    !hasStrings(value.user, ['user_id', 'full_name', 'email', 'company', 'role']) ||
    typeof value.csrf_token !== 'string'
  ) {
    throw new Error('The API returned an unexpected account response.')
  }
  const user = value.user
  return {
    user: {
      user_id: user.user_id,
      full_name: user.full_name,
      email: user.email,
      company: user.company,
      role: user.role,
    },
    csrf_token: value.csrf_token,
  }
}

function parseBrands(value: unknown): BrandInfo[] {
  if (
    !Array.isArray(value) ||
    !value.every((brand) => hasStrings(brand, ['brand_id', 'brand_name', 'supplier']))
  ) {
    throw new Error('The API returned an unexpected brand response.')
  }
  return value.map((brand) => ({
    brand_id: brand.brand_id,
    brand_name: brand.brand_name,
    supplier: brand.supplier,
  }))
}

async function apiRequest(path: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(path, {
    credentials: 'same-origin',
    cache: 'no-store',
    ...init,
  })
  if (!response.ok) {
    let detail: unknown
    try {
      const body: unknown = await response.json()
      detail = isRecord(body) ? body.detail : undefined
    } catch {
      // Keep the HTTP status when the response has no JSON body.
    }
    throw new ApiError(
      typeof detail === 'string' ? detail : `Request failed (${response.status}).`,
      response.status,
    )
  }
  return response.status === 204 ? null : response.json()
}

export async function getAuth(signal?: AbortSignal): Promise<AuthState | null> {
  try {
    return parseAuth(await apiRequest('/api/auth/me', { signal }))
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

export async function login(email: string, password: string): Promise<AuthState> {
  return parseAuth(
    await apiRequest('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    }),
  )
}

export async function logout(csrfToken: string): Promise<void> {
  await apiRequest('/api/auth/logout', {
    method: 'POST',
    headers: { 'X-CSRF-Token': csrfToken },
  })
}

export async function getBrands(signal?: AbortSignal): Promise<BrandInfo[]> {
  return parseBrands(await apiRequest('/api/brands', { signal }))
}
