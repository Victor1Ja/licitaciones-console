import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { eur, fecha, get, qs, type Licitacion, type Page } from '../api'

const SIZE = 50

function Deadline({ dias }: { dias: number }) {
  const cls = dias <= 3 ? 'danger' : dias <= 10 ? 'warn' : 'ok'
  return <span className={`badge ${cls}`}>{dias === 0 ? 'hoy' : `${dias} d`}</span>
}

export default function Vigilancia() {
  const [search, setSearch] = useState('')
  const [solo1596, setSolo1596] = useState(true)
  const [incluirCerradas, setIncluirCerradas] = useState(false)
  const [page, setPage] = useState(1)

  const params = {
    page, size: SIZE,
    solo_159_6: solo1596,
    incluir_cerradas: incluirCerradas,
    search: search || undefined,
  }
  const { data, isLoading, error } = useQuery({
    queryKey: ['licitaciones', params],
    queryFn: () => get<Page<Licitacion>>(`/api/licitaciones?${qs(params)}`),
    placeholderData: keepPreviousData,
  })
  const pages = data ? Math.ceil(data.total / SIZE) : 0

  return (
    <>
      <div className="toolbar">
        <input
          placeholder="Buscar objeto, órgano o expediente…"
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(1) }}
          style={{ minWidth: 300 }}
        />
        <label className="muted">
          <input type="checkbox" checked={solo1596}
                 onChange={(e) => { setSolo1596(e.target.checked); setPage(1) }} /> solo posibles 159.6
        </label>
        <label className="muted">
          <input type="checkbox" checked={incluirCerradas}
                 onChange={(e) => { setIncluirCerradas(e.target.checked); setPage(1) }} /> incluir cerradas
        </label>
        {data && <span className="muted">{data.total} licitaciones</span>}
      </div>

      <div className="panel">
        {error && <div className="err">Error: {(error as Error).message}</div>}
        {isLoading && <div className="loading">Cargando…</div>}
        {data && data.items.length === 0 && (
          <div className="empty">
            Nada abierto con estos filtros. Vuelve a ejecutar
            <code> bidding/scripts/vigilancia_personal.py </code> para refrescar.
          </div>
        )}
        {data && data.items.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>Plazo</th>
                <th>Fecha límite</th>
                <th className="truncate">Objeto</th>
                <th className="truncate">Órgano</th>
                <th className="num">Presupuesto</th>
                <th>Procedimiento</th>
                <th>159.6</th>
                <th>PLACSP</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((l) => (
                <tr key={l.id}>
                  <td><Deadline dias={l.dias_restantes} /></td>
                  <td>{fecha(l.fecha_limite)}</td>
                  <td className="truncate" title={l.objeto ?? ''}>{l.objeto ?? '—'}</td>
                  <td className="truncate" title={l.organo ?? ''}>{l.organo ?? '—'}</td>
                  <td className="num">{eur(l.presupuesto)}</td>
                  <td className="muted">{l.procedimiento ?? '—'}</td>
                  <td>{l.posible_159_6 ? <span className="badge ok">sí</span> : <span className="badge muted">no</span>}</td>
                  <td><a href={l.link} target="_blank" rel="noreferrer">abrir ↗</a></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {data && pages > 1 && (
          <div className="pager">
            <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>← Anterior</button>
            <span>Página {page} de {pages}</span>
            <button disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>Siguiente →</button>
          </div>
        )}
      </div>
      <p className="muted" style={{ marginTop: 12 }}>
        El plazo de ejecución y la dedicación exigida se comprueban leyendo el pliego
        (ficha go/no-go §2) — esta lista solo filtra procedimiento e importe.
      </p>
    </>
  )
}
