import { useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { eur, fecha, get, qs, type Page, type Prospecto } from '../api'

const SIZE = 50

export default function Prospectos() {
  const [search, setSearch] = useState('')
  const [cpv, setCpv] = useState('')
  const [minAwards, setMinAwards] = useState('')
  const [sort, setSort] = useState('ultima_fecha')
  const [page, setPage] = useState(1)

  const params = {
    page, size: SIZE, sort,
    search: search || undefined,
    cpv: cpv || undefined,
    min_awards: minAwards || undefined,
  }
  const { data, isLoading, error } = useQuery({
    queryKey: ['prospectos', params],
    queryFn: () => get<Page<Prospecto>>(`/api/prospectos?${qs(params)}`),
    placeholderData: keepPreviousData,
  })

  const reset = (fn: () => void) => { fn(); setPage(1) }
  const pages = data ? Math.ceil(data.total / SIZE) : 0

  return (
    <>
      <div className="toolbar">
        <input
          placeholder="Buscar empresa, objeto u órgano…"
          value={search}
          onChange={(e) => reset(() => setSearch(e.target.value))}
          style={{ minWidth: 280 }}
        />
        <select value={cpv} onChange={(e) => reset(() => setCpv(e.target.value))}>
          <option value="">CPV: todos</option>
          <option value="72">72 · servicios TI</option>
          <option value="48">48 · software</option>
        </select>
        <select value={minAwards} onChange={(e) => reset(() => setMinAwards(e.target.value))}>
          <option value="">Adjudicaciones: ≥2</option>
          <option value="3">≥3</option>
          <option value="5">≥5</option>
          <option value="10">≥10</option>
        </select>
        <select value={sort} onChange={(e) => reset(() => setSort(e.target.value))}>
          <option value="ultima_fecha">Orden: más reciente</option>
          <option value="importe_total">Importe total</option>
          <option value="n_adjudicaciones">Nº adjudicaciones</option>
          <option value="nombre">Nombre</option>
        </select>
        <a className="primary" href={`/api/prospectos.csv?${qs({ ...params, page: undefined, size: undefined, sort: undefined })}`}>
          <button className="primary">Exportar CSV</button>
        </a>
        {data && <span className="muted">{data.total.toLocaleString('es-ES')} empresas</span>}
      </div>

      <div className="panel">
        {error && <div className="err">Error: {(error as Error).message}</div>}
        {isLoading && <div className="loading">Cargando…</div>}
        {data && data.items.length === 0 && <div className="empty">Sin resultados con esos filtros.</div>}
        {data && data.items.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>Adjudicatario</th>
                <th>NIF</th>
                <th className="num">Adj. 24m</th>
                <th className="num">Importe 24m</th>
                <th>Última</th>
                <th className="num">Último importe</th>
                <th className="truncate">Último órgano</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((p) => (
                <tr key={p.nif}>
                  <td><Link to={`/empresas/${encodeURIComponent(p.nif)}`}>{p.adjudicatario}</Link></td>
                  <td className="muted">{p.nif}</td>
                  <td className="num">{p.n_adjudicaciones_24m}</td>
                  <td className="num">{eur(p.importe_total_24m)}</td>
                  <td>{fecha(p.ultima_fecha)}</td>
                  <td className="num">{eur(p.ultimo_importe)}</td>
                  <td className="truncate" title={p.ultimo_organo ?? ''}>{p.ultimo_organo ?? '—'}</td>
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
    </>
  )
}
