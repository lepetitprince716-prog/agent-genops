declare namespace Served {
  /** One operation of the server by its name, with the arguments it takes. */
  type Ask = <N extends keyof Operations>(name: N, given?: Operations[N], ...more: any[]) => Promise<any>
  interface Repair { do: string, with: Record<string, any>, say: string }
  interface Trouble { code: string, say: string, facts: Record<string, any>, details?: string, repairs: Repair[], tried?: string, given?: Record<string, any> }
}

interface Window { LiteGraph: any, comfyAPI: any, [scene: `__${string}`]: any }
interface HTMLElement { leave?: () => void, [own: `_${string}`]: any }
/** What a selector finds is there: the page builds it itself, and the sweep in the browser sees it when it is not. */
interface ParentNode { querySelector(selectors: string): any, querySelectorAll(selectors: string): NodeListOf<any> }
interface Document { getElementById(id: string): any }
interface Element { closest(selectors: string): any }
