import { useEffect, useState } from 'react'

// Minimal hash routing: no dependency, and works with vite preview without server rewrites.
// Routes: /  /assistant  /sale  /repayment  /customers  /customers/new  /customers/:id  /history  /purchases  /expenses  /products  /products/new  /products/:id  /products/:id/edit  /more

export interface Route {
  path: string
  params: URLSearchParams
}

function currentRoute(): Route {
  const raw = window.location.hash.replace(/^#/, '') || '/'
  const [path, query = ''] = raw.split('?')
  return { path: path || '/', params: new URLSearchParams(query) }
}

export function useRoute(): Route {
  const [route, setRoute] = useState(currentRoute)
  useEffect(() => {
    const onChange = () => {
      setRoute(currentRoute())
      window.scrollTo({ top: 0 })
    }
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}

export function navigate(to: string): void {
  window.location.hash = to
}

export const href = (to: string): string => `#${to}`
