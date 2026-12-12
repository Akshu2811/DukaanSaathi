import type { ExpenseCategory } from '../api/types.ts'
import type { UiStrings } from '../i18n/strings.ts'

/** The shopkeeper's word for an expense category, in the current language. */
export const categoryLabel = (t: UiStrings, category: ExpenseCategory): string => t[`expenseCategory_${category}` as const]
