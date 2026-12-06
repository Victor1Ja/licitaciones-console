import { NavLink, Outlet } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { get, type Stats } from './api'

export default function App() {
  const { data } = useQuery({ queryKey: ['stats'], queryFn: () => get<Stats>('/api/stats') })

  return (
    <div className="app">
      <header className="top">
        <h1>Licitaciones · consola</h1>
        <nav>
          <NavLink to="/prospectos" className={({ isActive }) => (isActive ? 'active' : '')}>
            Prospectos
          </NavLink>
          <NavLink to="/vigilancia" className={({ isActive }) => (isActive ? 'active' : '')}>
            Vigilancia
          </NavLink>
        </nav>
        {data && (
          <div className="stats">
            <span>
              <b>{data.prospectos.toLocaleString('es-ES')}</b> prospectos ICP-A
            </span>
            <span>
              <b>{data.adjudicaciones.toLocaleString('es-ES')}</b> adjudicaciones
            </span>
            <span>
              <b>{data.posibles_159_6}</b> posibles 159.6 abiertas
            </span>
            <span className="muted">
              datos {data.rango_datos.desde} → {data.rango_datos.hasta}
            </span>
          </div>
        )}
      </header>
      <Outlet />
    </div>
  )
}
