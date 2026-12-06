import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { createBrowserRouter, RouterProvider, Navigate } from 'react-router-dom'
import App from './App'
import Prospectos from './views/Prospectos'
import Vigilancia from './views/Vigilancia'
import EmpresaView from './views/Empresa'
import './index.css'

const router = createBrowserRouter([
  {
    path: '/',
    element: <App />,
    children: [
      { index: true, element: <Navigate to="/prospectos" replace /> },
      { path: 'prospectos', element: <Prospectos /> },
      { path: 'vigilancia', element: <Vigilancia /> },
      { path: 'empresas/:nif', element: <EmpresaView /> },
    ],
  },
])

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: 30_000 } } })

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={qc}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </React.StrictMode>,
)
