export type Prospecto = {
  nif: string
  adjudicatario: string
  n_adjudicaciones_24m: number
  importe_total_24m: string
  ultima_fecha: string | null
  ultimo_importe: string | null
  ultimo_organo: string | null
  ultimo_expediente: string | null
  ultimo_objeto: string | null
  ultimo_link: string | null
  organos_distintos: number
}

export type Licitacion = {
  id: number
  link: string
  expediente: string | null
  organo: string | null
  objeto: string | null
  presupuesto: string | null
  valor_estimado: string | null
  cpv: string[]
  procedimiento: string | null
  posible_159_6: boolean
  fecha_limite: string | null
  dias_restantes: number
}

export type Empresa = {
  empresa: { nif: string; nombre: string; nifs_variantes: string[] }
  resumen: { n: number; total: string | null; organos: number }
  adjudicaciones: Array<{
    expediente: string | null
    objeto: string | null
    importe: string | null
    n_licitadores: number | null
    cpv: string[]
    fecha: string | null
    link: string | null
    organo: string | null
  }>
}

export type Stats = {
  adjudicaciones: number
  empresas: number
  prospectos: number
  licitaciones_abiertas: number
  posibles_159_6: number
  rango_datos: { desde: string; hasta: string }
  ultima_carga: Array<{ fuente: string; finished: string; filas_in: number; ok: boolean }>
}

export type Page<T> = { total: number; page: number; size: number; items: T[] }

export function qs(params: Record<string, string | number | boolean | undefined>) {
  const s = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '' && v !== false) s.set(k, String(v))
  }
  return s.toString()
}

export async function get<T>(path: string): Promise<T> {
  const res = await fetch(path)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

export const eur = (v: string | number | null) =>
  v == null ? '—' : Number(v).toLocaleString('es-ES', { maximumFractionDigits: 0 }) + ' €'

export const fecha = (v: string | null) =>
  v ? new Date(v).toLocaleDateString('es-ES') : '—'
