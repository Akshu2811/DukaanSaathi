import { useEffect, useState } from 'react'
import { getCustomer } from '../api/client.ts'
import type { Customer } from '../api/types.ts'

/** Selected customer state, optionally preloaded by id (for example #/sale?customer=12). */
export function usePreselectedCustomer(customerId: number | null) {
  const [customer, setCustomer] = useState<Customer | null>(null)

  useEffect(() => {
    if (customerId === null) return
    const controller = new AbortController()
    getCustomer(customerId, controller.signal)
      .then((found) => {
        if (!controller.signal.aborted) setCustomer(found)
      })
      .catch(() => {
        // Unknown or other-shop id: leave the finder empty so the user can search.
      })
    return () => controller.abort()
  }, [customerId])

  return [customer, setCustomer] as const
}
