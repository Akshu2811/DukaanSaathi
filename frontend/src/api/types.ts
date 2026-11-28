// Mirrors the response models in backend/app/api/system.py.

export type LanguageCode = 'te' | 'hi' | 'en'
export type LanguagePreference = LanguageCode | 'auto'

export interface DatabaseHealth {
  ok: boolean
  revision: string | null
  head_revision: string | null
  migrations_current: boolean
  error: string | null
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  app: string
  version: string
  database: DatabaseHealth
}

export interface LanguageInfo {
  code: LanguageCode
  bcp47: string
  english_name: string
  native_name: string
}

export interface ProviderInfo {
  kind: 'stt' | 'tts' | 'llm'
  requested: string
  active: string
  available: boolean
  reason: string | null
}

export interface CapabilitiesResponse {
  languages: LanguageInfo[]
  default_language: LanguageCode
  typed_input: boolean
  providers: ProviderInfo[]
}
