import type { ExtensionAPI } from "@earendil-works/pi-coding-agent"
import { appendFileSync, readFileSync } from "node:fs"

// Ronda 5: un solo empujón por sesión cuando el turno acaba sin `save`. El texto está
// congelado en el protocolo (bench/ab_write_protocol.md, ronda 3) y es el mismo que
// usan los hooks de OpenCode y Claude Code.
const NUDGE = `Al cerrar: si esta conversación te dio una razón que no está en el código (por qué el usuario quiere el cambio, una restricción, quién consume el dato), guárdala ahora en la memoria del proyecto con \`cairn save\`, con ese porqué en \`--why\` y un \`--topic\` estable. Una sola memoria. Si no hay ninguna razón así, no hagas nada.`

function saves(directory: string): number {
  let text = ""
  try {
    text = readFileSync(directory + "/.cairn/events.jsonl", "utf8")
  } catch {
    return 0
  }
  let count = 0
  for (const line of text.split("\n")) {
    if (!line.trim()) continue
    try {
      if (JSON.parse(line).op === "save") count++
    } catch {
      // cola rota: el store la repara al abrir
    }
  }
  return count
}

export default function cairnStop(pi: ExtensionAPI) {
  // `pi -p` abre una sesión por proceso: el baseline se fija al arrancar y el empujón
  // añade un turno más antes de que el proceso cierre.
  let baseline: number | undefined
  let nudged = false

  pi.on("session_start", (_event, ctx) => {
    baseline = saves(ctx.cwd)
  })

  pi.on("agent_end", (event, ctx) => {
    if (nudged) return
    const last = event.messages[event.messages.length - 1]
    if (!last || last.role !== "assistant") return
    const before = baseline ?? saves(ctx.cwd)
    baseline = before
    if (saves(ctx.cwd) > before) return
    nudged = true
    // `deliverAs: followUp` encola el turno: `agent_end` corre con la ejecución
    // todavía activa y un prompt sin destino se rechaza.
    pi.sendUserMessage(NUDGE, { deliverAs: "followUp" })
    try {
      appendFileSync(ctx.cwd + "/.cairn-nudge.log", "pi\n")
    } catch {
      // el log es evidencia del banco, no una condición para empujar
    }
  })
}
