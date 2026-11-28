/** True when every letter is Latin script (spaces, dots, apostrophes and hyphens allowed). */
export function isLatinName(text: string): boolean {
  const letters = text.replace(/[\s.'-]/g, '')
  return letters.length > 0 && /^\p{Script=Latin}+$/u.test(letters)
}
