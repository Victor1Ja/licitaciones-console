import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { eur, fecha, get, type Empresa } from '../api'

export default function EmpresaView() {
  const { nif = '' } = useParams()
  const { data, isLoading, error } = useQuery({
    queryKey: ['empresa', nif],
    queryFn: () => get<Empresa>(`/api/empresas/${encodeURIComponent(nif)}`),
  })

  if (isLoading) return <div className="loading">Cargando…</div>
  if (error) return <div className="err">Error: {(error as Error).message}</div>
  if (!data) return null

  const last = data.adjudicaciones[0]

  return (
    <>
      <p><Link to="/prospectos">← Prospectos</Link></p>
      <h2 style={{ margin: '4px 0' }}>{data.empresa.nombre}</h2>
      <p className="muted">
        NIF {data.empresa.nif}
        {data.empresa.nifs_variantes.length > 0 &&
          ` · variantes en PLACSP: ${data.empresa.nifs_variantes.join(', ')}`}
      </p>

      <div className="cards">
        <div className="card"><div className="k">Adjudicaciones</div><div className="v">{data.resumen.n}</div></div>
        <div className="card"><div className="k">Importe total</div><div className="v">{eur(data.resumen.total)}</div></div>
        <div className="card"><div className="k">Órganos distintos</div><div className="v">{data.resumen.organos}</div></div>
      </div>

      {last && (
        <div className="hook">
          <strong>Gancho de outreach:</strong> «Vi que ganasteis
          {last.objeto ? ` “${last.objeto.slice(0, 90)}”` : ' un contrato'}
          {last.organo ? ` con ${last.organo}` : ''}
          {last.importe ? ` por ${eur(last.importe)}` : ''}
          {last.fecha ? ` en ${fecha(last.fecha)}` : ''}…»
          {last.link && <> · <a href={last.link} target="_blank" rel="noreferrer">ver en PLACSP ↗</a></>}
        </div>
      )}

      <div className="panel">
        <table>
          <thead>
            <tr>
              <th>Fecha</th>
              <th>Expediente</th>
              <th className="truncate">Objeto</th>
              <th className="truncate">Órgano</th>
              <th className="num">Importe</th>
              <th className="num">Licitadores</th>
              <th>CPV</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {data.adjudicaciones.map((a, i) => (
              <tr key={`${a.expediente}-${i}`}>
                <td>{fecha(a.fecha)}</td>
                <td className="muted">{a.expediente ?? '—'}</td>
                <td className="truncate" title={a.objeto ?? ''}>{a.objeto ?? '—'}</td>
                <td className="truncate" title={a.organo ?? ''}>{a.organo ?? '—'}</td>
                <td className="num">{eur(a.importe)}</td>
                <td className="num">{a.n_licitadores ?? '—'}</td>
                <td className="muted">{a.cpv.join(' ')}</td>
                <td>{a.link && <a href={a.link} target="_blank" rel="noreferrer">↗</a>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
